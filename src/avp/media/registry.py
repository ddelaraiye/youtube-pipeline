"""Render + timeline + preview persistence (M4 §8/§10) over the SOLE SQLite
production DB and the M1 StorageBackend.

Identity + versioning rules (§8):
  render_identity = sha256(timeline_hash | per-asset checksums | settings_hash
  | ffmpeg_version). A changed asset, timeline or setting yields a NEW
  identity and therefore a NEW render row - completed renders are never
  overwritten.
  Same identity + COMPLETED render => idempotent reuse (no re-render).
  FAILED identity may be re-executed under the same key (attempt++), which
  is safe-retry: nothing partial is ever registered as complete.

Render outputs are registered through the M1 asset registry (asset_type
VIDEO, source_type system_generated, provenance pointing at the render) - no
second media store. Timeline documents live in storage under
jobs/{job}/timelines/ like scripts and manifests.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
from pathlib import Path

from avp import errors
from avp.config import Settings
from avp.db import utc_now_iso
from avp.events import record_event
from avp.ids import new_id
from avp.logging_setup import get_logger, log
from avp.media.audio import AudioPlan, AudioTrack, check_audio_safeguards, \
    analyze_output_audio
from avp.media.inspection import FFMPEG, MediaTools
from avp.media.render import build_ffmpeg_argv, run_ffmpeg, validate_render_output
from avp.media.timeline import TimelineBuilder, canonical_hash
from avp.operations import Operations, build_key
from avp.qa.approvals import invalidate_for_new_render
from avp.repos import AssetsRepo, JobsRepo
from avp.storage import StorageBackend

log_ = get_logger("avp.media.registry")

RENDER_STATUSES = {"PENDING", "RENDERING", "COMPLETED", "FAILED", "CANCELLED"}
PREVIEW_KINDS = {"PREVIEW_VIDEO", "FRAME"}
RENDER_JOB_STATES = {"PLANNING", "ASSET_PRODUCTION"}


def _dumps(value) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


class TimelineRegistry:
    def __init__(self, conn: sqlite3.Connection, storage: StorageBackend):
        self.conn = conn
        self.storage = storage
        self.builder = TimelineBuilder(conn, storage)
        self.jobs = JobsRepo(conn)

    def create(self, job_id: str, *, audio_plan: AudioPlan | None = None,
               subtitle_track: dict | None = None,
               output_overrides: dict | None = None) -> dict:
        """Build a timeline from the job's latest validated manifest and
        persist it as the next immutable version."""
        if self.jobs.get(job_id)["current_state"] not in RENDER_JOB_STATES:
            raise errors.ContentStateError(
                f"timelines are built in {sorted(RENDER_JOB_STATES)};"
                f" job is in {self.jobs.get(job_id)['current_state']}")
        doc = self.builder.build(
            job_id, audio_plan=audio_plan, subtitle_track=subtitle_track,
            output_overrides=output_overrides)
        content_hash = canonical_hash(doc)
        row = self.conn.execute(
            "SELECT COALESCE(MAX(version),0)+1 AS v FROM render_timelines"
            " WHERE job_id=?", (job_id,)).fetchone()
        version = row["v"]
        timeline_id = new_id("tl")
        text = _dumps(doc)
        info = self.storage.put_text(
            self.storage.job_dir(job_id, "timelines")
            / f"timeline_v{version}_{timeline_id}.json", text)
        self.conn.execute(
            "INSERT INTO render_timelines (timeline_id, job_id, manifest_id,"
            " manifest_version, version, content_uri, content_hash, validated,"
            " created_at) VALUES (?,?,?,?,?,?,?,1,?)",
            (timeline_id, job_id, doc["manifest"]["manifest_id"],
             doc["manifest"]["version"], version, info["storage_uri"],
             content_hash, utc_now_iso()))
        record_event(self.conn, operation="timeline_create", outcome="SUCCEEDED",
                     job_id=job_id,
                     detail={"timeline_id": timeline_id, "version": version,
                             "manifest_version": doc["manifest"]["version"],
                             "content_hash": content_hash})
        return self.get(timeline_id)

    def get(self, timeline_id: str) -> dict:
        row = self.conn.execute(
            "SELECT * FROM render_timelines WHERE timeline_id=?",
            (timeline_id,)).fetchone()
        if row is None:
            raise errors.NotFoundError(f"timeline {timeline_id!r} not found")
        return dict(row)

    def content(self, timeline_id: str) -> dict:
        row = self.get(timeline_id)
        return json.loads(self.storage.read_bytes(row["content_uri"]).decode())

    def latest(self, job_id: str) -> dict | None:
        row = self.conn.execute(
            "SELECT * FROM render_timelines WHERE job_id=? ORDER BY version"
            " DESC LIMIT 1", (job_id,)).fetchone()
        return dict(row) if row else None

    def list(self, job_id: str) -> list[dict]:
        return [dict(r) for r in self.conn.execute(
            "SELECT * FROM render_timelines WHERE job_id=? ORDER BY version",
            (job_id,))]


class RenderRegistry:
    def __init__(self, conn: sqlite3.Connection, storage: StorageBackend,
                 settings: Settings):
        self.conn = conn
        self.storage = storage
        self.settings = settings
        self.assets = AssetsRepo(conn, storage)
        self.jobs = JobsRepo(conn)
        self.timelines = TimelineRegistry(conn, storage)
        self.ops = Operations(conn)
        self.ffmpeg_version = (MediaTools.versions().get("ffmpeg_version")
                               or "ffmpeg")

    # -- identity ------------------------------------------------------------
    def _settings(self, overrides: dict | None) -> dict:
        base = {"preview": False, "preview_scale": 320}
        if overrides:
            unknown = set(overrides) - set(base)
            if unknown:
                raise errors.InvalidStateValueError(
                    f"unknown render settings: {sorted(unknown)}")
            base.update(overrides)
        return base

    def _inputs_hash(self, doc: dict) -> str:
        refs = sorted(
            (r["asset_id"], r["sha256"]) for r in doc["provenance"]["source_assets"])
        return _sha(_dumps({"assets": refs}))

    def _identity(self, row: dict, doc: dict, settings: dict) -> str:
        return _sha(_dumps({
            "timeline_hash": row["content_hash"],
            "inputs": self._inputs_hash(doc),
            "settings": settings,
            "ffmpeg": self.ffmpeg_version,
        }))

    # -- prepare -------------------------------------------------------------
    def prepare(self, job_id: str, *, timeline_id: str | None = None,
                settings_overrides: dict | None = None) -> dict:
        """Resolve timeline + settings, compute the identity; return either
        the existing COMPLETED render (reused=true) or a fresh PENDING row."""
        self.jobs.get(job_id)
        row = (self.timelines.get(timeline_id) if timeline_id
               else self.timelines.latest(job_id))
        if row is None or row["job_id"] != job_id:
            raise errors.NotFoundError(
                f"no timeline for job {job_id}"
                + (f" matching {timeline_id}" if timeline_id else ""))
        if not row["validated"]:
            raise errors.TimelineInvalidError(
                f"timeline {row['timeline_id']} is not validated",
                errors=[{"object_type": "timeline",
                         "object_id": row["timeline_id"],
                         "field": "validated"}])
        doc = self.timelines.content(row["timeline_id"])
        settings = self._settings(settings_overrides)
        identity = self._identity(row, doc, settings)
        existing = self.conn.execute(
            "SELECT * FROM renders WHERE render_identity=?", (identity,)).fetchone()
        if existing and existing["status"] == "COMPLETED":
            return {"reused": True, "render": self.get(existing["render_id"])}
        if existing and existing["status"] in ("PENDING", "FAILED", "RENDERING"):
            return {"reused": False, "render": self.get(existing["render_id"])}
        render_id = new_id("rnd")
        key = build_key(job_id, "RENDERING", row["timeline_id"],
                        "render_video", identity[:16])
        self.conn.execute(
            "INSERT INTO renders (render_id, job_id, manifest_id,"
            " manifest_version, timeline_id, timeline_version, settings_json,"
            " settings_hash, inputs_hash, render_identity, ffmpeg_version,"
            " status, attempt, operation_key, created_at)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?, 'PENDING', 0, ?, ?)",
            (render_id, job_id, row["manifest_id"], row["manifest_version"],
             row["timeline_id"], row["version"], _dumps(settings),
             _sha(_dumps(settings)), self._inputs_hash(doc), identity,
             self.ffmpeg_version, key, utc_now_iso()))
        record_event(self.conn, operation="render_prepare", outcome="STARTED",
                     job_id=job_id, detail={"render_id": render_id,
                                            "render_identity": identity})
        return {"reused": False, "render": self.get(render_id)}

    # -- execute -------------------------------------------------------------
    def execute(self, render_id: str) -> dict:
        """Idempotent render execution (§13): COMPLETED -> reuse (SKIPPED);
        FAILED -> safe retry under the same key; RUNNING (crashed process) ->
        deterministic reconciliation by re-rendering. The output must pass
        validation before the row becomes COMPLETED - a failed render never
        registers anything."""
        row = self.get(render_id)
        if row["status"] == "COMPLETED":
            return {"reused": True, "render": row}
        job_id = row["job_id"]

        def _work() -> dict:
            self._set_status(render_id, "RENDERING", row["attempt"] + 1)
            return self._render_and_register(render_id, row, row["attempt"] + 1)

        try:
            outcome = self.ops.run_idempotent(
                key=row["operation_key"], job_id=job_id, stage="RENDERING",
                operation="render_video", target_id=row["timeline_id"],
                execute=_work,
                reconcile=lambda rec: self._render_and_register(
                    render_id, row, row["attempt"] + 1))
        except errors.AVPError as exc:
            self._fail(render_id, exc)
            raise
        except Exception as exc:  # unexpected - recorded honestly, never silent
            self._fail(render_id, exc)
            raise errors.RenderFailedError(
                f"render {render_id} failed unexpectedly: {exc}") from exc
        if outcome["status"] == "SKIPPED":
            return {"reused": True, "render": self.get(render_id)}
        return {"reused": outcome["status"] == "RECONCILED",
                "warnings": (outcome["result"] or {}).get("warnings", []),
                "render": self.get(render_id)}

    def _set_status(self, render_id: str, status: str, attempt: int) -> None:
        if status == "RENDERING":
            self.conn.execute(
                "UPDATE renders SET status=?, attempt=?,"
                " started_at=COALESCE(started_at, ?),"
                " error_class=NULL, error_detail=NULL WHERE render_id=?",
                (status, attempt, utc_now_iso(), render_id))
        else:
            self.conn.execute(
                "UPDATE renders SET status=?, attempt=? WHERE render_id=?",
                (status, attempt, render_id))

    def _render_and_register(self, render_id: str, row: dict, attempt: int) -> dict:
        try:
            job_id = row["job_id"]
            doc = self.timelines.content(row["timeline_id"])
            settings = row["settings"] if isinstance(row.get("settings"), dict) \
                else json.loads(row["settings_json"])
            output_rel = f"tmp/render_{render_id}.mp4"
            argv, expected = build_ffmpeg_argv(
                doc, output_rel, storage_root=self.storage.root,
                preview_scale=settings.get("preview_scale")
                if settings.get("preview") else None)
            proc = run_ffmpeg(argv, cwd=self.storage.root)
            if proc.returncode != 0:
                raise errors.RenderFailedError(
                    f"ffmpeg exited {proc.returncode}: "
                    + (proc.stderr or "").strip()[-800:])
            out_path = self.storage.root / output_rel
            inspection = validate_render_output(
                out_path, expected, render_id=render_id)
            audio_problems: list[str] = []
            if expected["has_audio"]:
                measured = analyze_output_audio(str(out_path))
                audio_problems = check_audio_safeguards(
                    measured, has_audio_tracks=True)
            sha = hashlib.sha256(out_path.read_bytes()).hexdigest()
            asset = self._register_output(
                job_id, render_id, out_path, inspection, sha, row)
            self.conn.execute(
                "UPDATE renders SET status='COMPLETED', finished_at=?,"
                " output_asset_id=?, output_sha256=?, output_file_size=?,"
                " output_duration_seconds=?, output_width=?, output_height=?,"
                " output_frame_rate=?, command_json=? WHERE render_id=?",
                (utc_now_iso(), asset["asset_id"], sha,
                 out_path.stat().st_size,
                 inspection["duration_seconds"], inspection["width"],
                 inspection["height"], inspection["frame_rate"],
                 _dumps(argv), render_id))
            record_event(self.conn, operation="render_execute",
                         outcome="SUCCEEDED", job_id=job_id,
                         asset_id=asset["asset_id"],
                         detail={"render_id": render_id, "attempt": attempt,
                                 "identity": row["render_identity"],
                                 "warnings": audio_problems})
            # Central success boundary (recovery notice §5): only now - after
            # a DISTINCT render completed and registered - do prior ACTIVE
            # approvals of this job become invalid. A reused render identity
            # returns earlier and never reaches this point.
            invalidate_for_new_render(
                self.conn, job_id, render_id,
                reason=f"new completed render {render_id} (identity"
                       f" {row['render_identity'][:16]}...) superseded the"
                       " previously approved render")
            return {"render_id": render_id, "output_asset_id": asset["asset_id"],
                    "warnings": audio_problems,
                    "duration_seconds": inspection["duration_seconds"]}
        finally:
            tmp = self.storage.root / f"tmp/render_{render_id}.mp4"
            if tmp.exists():
                tmp.unlink()  # temp-file cleanup (§13.17)

    def _fail(self, render_id: str, exc: Exception) -> None:
        detail = getattr(exc, "detail", str(exc))
        self.conn.execute(
            "UPDATE renders SET status='FAILED', finished_at=?, error_class=?,"
            " error_detail=? WHERE render_id=?",
            (utc_now_iso(), getattr(exc, "code", "RENDER_FAILED"),
             str(detail)[:2000], render_id))
        try:
            row = self.get(render_id)
            record_event(self.conn, operation="render_execute",
                         outcome="FAILED", job_id=row["job_id"],
                         detail={"render_id": render_id,
                                 "error": str(detail)[:500]})
        except errors.AVPError:
            pass

    def _register_output(self, job_id: str, render_id: str, out_path: Path,
                         inspection: dict, sha: str, row: dict) -> dict:
        data = out_path.read_bytes()
        return self.assets.register(
            asset_type="VIDEO", job_id=job_id,
            file_name=f"render_{render_id}.mp4", data=data,
            mime_type="video/mp4", source_type="system_generated",
            duration_seconds=inspection["duration_seconds"],
            width=inspection["width"], height=inspection["height"],
            frame_rate=inspection["frame_rate"],
            license_metadata={
                "derived_from_render": render_id,
                "derived_from_manifest": f"{row['manifest_id']}@{row['manifest_version']}",
                "derived_from_timeline": f"{row['timeline_id']}@{row['timeline_version']}",
                "render_sha256": sha,
                "note": "locally rendered by FFmpeg from registered job assets"},
        )

    # -- queries -------------------------------------------------------------
    def get(self, render_id: str) -> dict:
        row = self.conn.execute(
            "SELECT * FROM renders WHERE render_id=?", (render_id,)).fetchone()
        if row is None:
            raise errors.NotFoundError(f"render {render_id!r} not found")
        d = dict(row)
        d["settings"] = json.loads(d.pop("settings_json"))
        d["command"] = (json.loads(d["command_json"])
                        if d.get("command_json") else None)
        d.pop("command_json", None)
        return d

    def list(self, job_id: str, status: str | None = None) -> list[dict]:
        if status and status not in RENDER_STATUSES:
            raise errors.InvalidStateValueError(
                f"status must be one of {sorted(RENDER_STATUSES)}")
        sql = "SELECT * FROM renders WHERE job_id=?"
        params: list = [job_id]
        if status:
            sql += " AND status=?"
            params.append(status)
        sql += " ORDER BY created_at, render_id"
        return [dict(r) for r in self.conn.execute(sql, params)]

    def output_path(self, render_id: str) -> Path:
        row = self.get(render_id)
        asset = self.assets.get(row["output_asset_id"])
        return self.storage.local_path(asset["storage_uri"])

    # -- previews (§10) ------------------------------------------------------
    def preview(self, render_id: str, *, kind: str = "PREVIEW_VIDEO",
                scale: int = 320) -> dict:
        """Low-resolution preview render or representative frame. Previews
        record the exact source render id (render_previews.render_id)."""
        if kind not in PREVIEW_KINDS:
            raise errors.InvalidStateValueError(
                f"preview kind must be one of {sorted(PREVIEW_KINDS)}")
        row = self.get(render_id)
        if row["status"] != "COMPLETED":
            raise errors.RenderStateError(
                "previews can only be generated from COMPLETED renders")
        job_id = row["job_id"]
        if kind == "FRAME":
            src = self.output_path(render_id)
            frame_rel = f"tmp/frame_{render_id}_{new_id('p')[:8]}.png"
            proc = run_ffmpeg(
                [FFMPEG, "-y", "-hide_banner", "-loglevel", "error",
                 "-nostdin", "-ss", str(row["output_duration_seconds"] / 2.0),
                 "-i", str(src), "-frames:v", "1", frame_rel],
                cwd=self.storage.root)
            if proc.returncode != 0:
                raise errors.RenderFailedError(
                    "frame extraction failed: " + (proc.stderr or "")[-400:])
            frame_path = self.storage.root / frame_rel
            data = frame_path.read_bytes()
            frame_path.unlink()  # temp cleanup
            asset = self.assets.register(
                asset_type="IMAGE", job_id=job_id,
                file_name=f"frame_{render_id}.png", data=data,
                mime_type="image/png", source_type="system_generated",
                license_metadata={"preview_of_render": render_id})
        else:
            result = self.prepare(
                job_id, timeline_id=row["timeline_id"],
                settings_overrides={"preview": True, "preview_scale": scale})
            preview_render = result["render"]
            if preview_render["status"] != "COMPLETED":
                preview_render = self.execute(preview_render["render_id"])["render"]
            asset = self.assets.get(preview_render["output_asset_id"])
        preview_id = new_id("prev")
        self.conn.execute(
            "INSERT INTO render_previews (preview_id, render_id, kind,"
            " asset_id, settings_json, created_at) VALUES (?,?,?,?,?,?)",
            (preview_id, render_id, kind, asset["asset_id"],
             _dumps({"scale": scale}) if kind == "PREVIEW_VIDEO" else None,
             utc_now_iso()))
        record_event(self.conn, operation="preview_generate",
                     outcome="SUCCEEDED", job_id=job_id,
                     asset_id=asset["asset_id"],
                     detail={"preview_id": preview_id, "kind": kind,
                             "source_render": render_id})
        return self.get_preview(preview_id)

    def get_preview(self, preview_id: str) -> dict:
        row = self.conn.execute(
            "SELECT * FROM render_previews WHERE preview_id=?",
            (preview_id,)).fetchone()
        if row is None:
            raise errors.NotFoundError(f"preview {preview_id!r} not found")
        return dict(row)

    def list_previews(self, render_id: str) -> list[dict]:
        return [dict(r) for r in self.conn.execute(
            "SELECT * FROM render_previews WHERE render_id=? ORDER BY"
            " created_at", (render_id,))]
