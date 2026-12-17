"""QA service: immutable render-bound reports + forward-only findings.

Recovery-notice contract (§5/§6): a report binds the EXACT render (render_id
+ render_identity + output_sha256 + policy version); report rows are
append-only evidence (trigger-enforced); findings carry their measurements
and move forward only (OPEN -> ACKNOWLEDGED -> RESOLVED, or WAIVED with a
recorded justification for non-blocking severities - a BLOCKER can never be
waived). Re-running QA appends a NEW report; it never edits an old one.

M0 v2.2 additions required by the recovery notice are implemented here:
- per-scene AI-content disclosure assessment (content-conditional rule),
- provenance / watermark evidence recorded independently of any disclosure
  setting,
- an allowance report built from the M1 allowance ledger / usage_records.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3

from avp import errors
from avp.db import utc_now_iso
from avp.events import record_event
from avp.ids import new_id
from avp.logging_setup import get_logger, log
from avp.repos import JobsRepo
from avp.storage import StorageBackend
from avp.qa.checks import QAContext, run_technical_checks

log_ = get_logger("avp.qa.engine")

QA_RUN_STATES = {"PLANNING", "ASSET_PRODUCTION", "RENDERING", "QA",
                 "REVIEW_REQUIRED", "REVISION_REQUIRED"}
# Approved STATE_MACHINE §3 path from a work state into the QA stage; every
# hop is individually validated by JobsRepo.transition (no direct writes).
QA_ADVANCE_PATH = {
    "PLANNING": ["ASSET_PRODUCTION", "RENDERING", "QA"],
    "ASSET_PRODUCTION": ["RENDERING", "QA"],
    "RENDERING": ["QA"],
    "QA": [],
    "REVIEW_REQUIRED": [],
    "REVISION_REQUIRED": [],
}
DISCLOSURE_CLASSES = {
    "REALISTIC_SYNTHETIC",
    "CLEARLY_UNREALISTIC_OR_STYLISED",
    "AI_MUSIC_MAIN_FOCUS",
    "NO_AI_CONTENT",
    "UNASSESSED",
}
FINDING_STATUSES = ("OPEN", "ACKNOWLEDGED", "RESOLVED", "WAIVED")
BLOCKING_STATUSES = {"OPEN", "ACKNOWLEDGED"}


def _dumps(value) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def _policy(conn: sqlite3.Connection, policy_id: str | None,
            policy_version: int | None) -> dict:
    if policy_version is None:
        row = conn.execute(
            "SELECT * FROM qa_policies WHERE policy_id=? ORDER BY version DESC"
            " LIMIT 1", (policy_id or "policy_default",)).fetchone()
    else:
        row = conn.execute(
            "SELECT * FROM qa_policies WHERE policy_id=? AND version=?",
            (policy_id or "policy_default", policy_version)).fetchone()
    if row is None:
        raise errors.NotFoundError(
            f"qa policy {policy_id or 'policy_default'}@"
            f"{policy_version or 'latest'} does not exist")
    return dict(row)


def disclosure_assessment(timeline_doc: dict, declarations: list[dict] | None) -> dict:
    """M0 v2.2: per-scene AI-content disclosure assessment applying the
    content-conditional rule. The engine cannot detect AI content - the
    operator declares the content class per scene and the rule derives what
    disclosure the class requires. Un-declared scenes stay honestly
    UNASSESSED."""
    scenes = [s.get("scene_id") for s in (timeline_doc.get("scenes") or [])]
    declared = {d.get("scene_id"): d for d in (declarations or []) if d.get("scene_id")}
    assessed = []
    for scene_id in scenes:
        d = declared.get(scene_id)
        if not d:
            assessed.append({"scene_id": scene_id, "content_class": "UNASSESSED",
                             "disclosure_required": None,
                             "disclosure_intended": None,
                             "rule_outcome": "no declaration recorded"})
            continue
        cls = d.get("content_class") or "UNASSESSED"
        if cls not in DISCLOSURE_CLASSES:
            raise errors.InvalidStateValueError(
                f"content_class {cls!r} not in {sorted(DISCLOSURE_CLASSES)}")
        if cls == "REALISTIC_SYNTHETIC":
            required = True
            outcome = ("realistic synthetic content discloses"
                       if d.get("disclosure_intended")
                       else "realistic synthetic content disclosed as false -"
                            " contradicts the disclosure rule")
        elif cls == "AI_MUSIC_MAIN_FOCUS":
            required = True
            outcome = ("AI-generated music in main focus discloses"
                       if d.get("disclosure_intended")
                       else "AI music main focus without disclosure intent -"
                            " contradicts the disclosure rule")
        elif cls == "CLEARLY_UNREALISTIC_OR_STYLISED":
            required = False
            outcome = "clearly unrealistic/stylised content generally does not disclose"
        else:  # NO_AI_CONTENT
            required = False
            outcome = "no AI-generated content declared for this scene"
        assessed.append({"scene_id": scene_id, "content_class": cls,
                         "disclosure_required": required,
                         "disclosure_intended": bool(d.get("disclosure_intended"))
                         if d.get("disclosure_intended") is not None else None,
                         "note": d.get("note"), "rule_outcome": outcome})
    return {"rule": "content-conditional (M0 v2.2): realistic synthetic content"
                    " discloses; clearly unrealistic/stylised content generally"
                    " does not; AI music in main focus is assessed separately",
            "scenes": assessed,
            "recorded_independently_of_distribution": True}


def provenance_evidence(conn: sqlite3.Connection, storage: StorageBackend,
                        render: dict, timeline_doc: dict) -> dict:
    """M0 v2.2: provenance evidence bundle, recorded independently of the
    disclosure setting. Watermarking: no SynthID-style watermark provider
    exists in this local environment - that fact is RECORDED, never faked;
    provenance is established by registry lineage instead."""
    sources = (timeline_doc.get("provenance") or {}).get("source_assets") or []
    assets = []
    gaps = []
    for ref in sources:
        row = conn.execute(
            "SELECT asset_id, source_type, provider_id, model_id,"
            " generation_prompt, input_fingerprint, license_metadata"
            " FROM assets WHERE asset_id=?", (ref.get("asset_id"),)).fetchone()
        if row is None:
            gaps.append(f"source asset {ref.get('asset_id')} missing from registry")
            continue
        lic = None
        if row["license_metadata"]:
            try:
                lic = json.loads(row["license_metadata"])
            except json.JSONDecodeError:
                lic = None
        has_lineage = bool(row["provider_id"] or row["model_id"]) or \
            row["source_type"] in ("external_import", "flow_manual") or bool(lic)
        if not has_lineage:
            gaps.append(f"source asset {row['asset_id']} carries neither provider"
                        " provenance, an imported-source record nor license"
                        " metadata")
        assets.append({"asset_id": row["asset_id"], "source_type": row["source_type"],
                       "provider_id": row["provider_id"], "model_id": row["model_id"],
                       "generation_prompt": row["generation_prompt"],
                       "input_fingerprint": row["input_fingerprint"],
                       "license_metadata": lic})
    return {
        "watermark": {
            "synthid_applied": False,
            "status": "NOT_APPLIED",
            "note": "no watermarking provider is configured in this local,"
                    " zero-cost environment; recorded honestly, independent of"
                    " any disclosure setting"},
        "lineage": {
            "render_id": render["render_id"],
            "render_identity": render["render_identity"],
            "output_sha256": render["output_sha256"],
            "manifest": f"{render['manifest_id']}@{render['manifest_version']}",
            "timeline": f"{render['timeline_id']}@{render['timeline_version']}",
            "ffmpeg_version": render.get("ffmpeg_version"),
            "source_assets": assets},
        "gaps": gaps,
    }


def allowance_report(conn: sqlite3.Connection, job: dict) -> dict:
    """M0 v2.2: allowance/usage report built from the M1 ledger tables."""
    usage = [dict(r) for r in conn.execute(
        "SELECT usage_id, provider_id, model_id, operation, unit_type, units,"
        " estimated_cost_minor, is_paid, created_at FROM usage_records"
        " WHERE job_id=? ORDER BY created_at", (job["job_id"],))]
    providers = sorted({u["provider_id"] for u in usage if u.get("provider_id")})
    windows = []
    for provider_id in providers:
        row = conn.execute(
            "SELECT provider_id, allowance_class, window_type, window_start,"
            " window_end, units_granted, units_used, units_type"
            " FROM allowance_ledger WHERE provider_id=? ORDER BY recorded_at"
            " DESC LIMIT 1", (provider_id,)).fetchone()
        if row:
            windows.append(dict(row))
    spent = sum(int(u.get("estimated_cost_minor") or 0) for u in usage)
    cap = job.get("budget_cap_minor")
    return {
        "usage_records": usage,
        "allowance_windows": windows,
        "spent_estimate_minor": spent,
        "budget_cap_minor": cap,
        "over_budget": bool(cap is not None and spent > int(cap)),
    }


class QAService:
    def __init__(self, conn: sqlite3.Connection, storage: StorageBackend):
        self.conn = conn
        self.storage = storage
        self.jobs = JobsRepo(conn)

    # -- run -----------------------------------------------------------------
    def run(self, job_id: str, render_id: str, *, actor: str = "studio-operator",
            policy_id: str | None = None, policy_version: int | None = None,
            disclosure_declarations: list[dict] | None = None) -> dict:
        job = self.jobs.get(job_id)
        if job["current_state"] not in QA_RUN_STATES:
            raise errors.ContentStateError(
                f"QA runs against renders of productions in {sorted(QA_RUN_STATES)};"
                f" job is in {job['current_state']}")
        render = self._render(render_id)
        if render["job_id"] != job_id:
            raise errors.NotFoundError(
                f"render {render_id} does not belong to job {job_id}")
        if render["status"] != "COMPLETED":
            raise errors.RenderStateError(
                "QA evaluates COMPLETED renders only - there is nothing to"
                f" assess on a render in status {render['status']}")
        policy = _policy(self.conn, policy_id, policy_version)

        timeline_row = self._timeline(render["timeline_id"])
        timeline_doc = self._timeline_content(timeline_row["content_uri"])
        manifest_row = self._manifest(render["manifest_id"])
        output_path = self._output_path(render)

        ctx = QAContext(conn=self.conn, storage=self.storage, render=render,
                        timeline_doc=timeline_doc, timeline_row=timeline_row,
                        manifest_row=manifest_row, output_path=output_path,
                        policy=policy)
        checks = run_technical_checks(ctx)

        disclosure = disclosure_assessment(timeline_doc, disclosure_declarations)
        provenance = provenance_evidence(self.conn, self.storage, render, timeline_doc)
        allowance = allowance_report(self.conn, job)

        extra_findings: list[dict] = []  # findings with no FAIL/WARN check row
        disclosure_checks = [s for s in disclosure["scenes"]
                             if s["content_class"] != "UNASSESSED"]
        if not disclosure_checks:
            checks.append({
                "check_id": "ai_disclosure_assessment", "category": "DISCLOSURE",
                "title": "Per-scene AI-content disclosure assessment",
                "status": "UNASSESSED",
                "message": "no per-scene disclosure declarations were recorded;"
                           " assess each scene before distribution decisions",
                "evidence": {"scenes_in_timeline": len(disclosure["scenes"])}})
            extra_findings.append({
                "check_id": "ai_disclosure_assessment", "category": "DISCLOSURE",
                "severity": "INFO",
                "title": "Disclosure assessment not yet recorded",
                "message": "Per-scene AI-content disclosure assessment has not"
                           " been recorded for this render.",
                "evidence": {"scenes_in_timeline": len(disclosure["scenes"])}})
        else:
            problems = [s for s in disclosure["scenes"]
                        if s.get("disclosure_required")
                        and s.get("disclosure_intended") is False]
            missing = [s for s in disclosure["scenes"]
                       if s["content_class"] == "UNASSESSED"]
            if problems:
                checks.append({
                    "check_id": "ai_disclosure_assessment", "category": "DISCLOSURE",
                    "title": "Per-scene AI-content disclosure assessment",
                    "status": "FAIL",
                    "message": f"{len(problems)} scene(s) require disclosure per the"
                               " content-conditional rule but declare none",
                    "evidence": {"scenes": problems}})
            elif missing:
                checks.append({
                    "check_id": "ai_disclosure_assessment", "category": "DISCLOSURE",
                    "title": "Per-scene AI-content disclosure assessment",
                    "status": "WARN",
                    "message": f"{len(missing)} scene(s) have no disclosure"
                               " declaration; assessment incomplete",
                    "evidence": {"scenes": missing}})
            else:
                checks.append({
                    "check_id": "ai_disclosure_assessment", "category": "DISCLOSURE",
                    "title": "Per-scene AI-content disclosure assessment",
                    "status": "PASS",
                    "message": "every scene carries a disclosure declaration"
                               " consistent with the content-conditional rule",
                    "evidence": {"scenes": disclosure["scenes"]}})
        if provenance["gaps"]:
            checks.append({
                "check_id": "provenance_evidence_recorded", "category": "PROVENANCE",
                "title": "Provenance evidence recorded",
                "status": "WARN",
                "message": "; ".join(provenance["gaps"]),
                "evidence": {"gaps": provenance["gaps"]}})
        else:
            checks.append({
                "check_id": "provenance_evidence_recorded", "category": "PROVENANCE",
                "title": "Provenance evidence recorded", "status": "PASS",
                "message": "every source asset carries provider provenance, an"
                           " imported-source license record or recorded license"
                           " metadata; watermark status recorded independently",
                "evidence": {"source_assets": len(provenance["lineage"]["source_assets"]),
                             "watermark": provenance["watermark"]}})
        if allowance["over_budget"]:
            checks.append({
                "check_id": "allowance_report", "category": "ALLOWANCE",
                "title": "Allowance report", "status": "WARN",
                "message": f"job spent estimate {allowance['spent_estimate_minor']}"
                           f" exceeds budget cap {allowance['budget_cap_minor']}",
                "evidence": {"spent": allowance["spent_estimate_minor"],
                             "cap": allowance["budget_cap_minor"]}})
        else:
            usage_count = len(allowance["usage_records"])
            if allowance["budget_cap_minor"] is not None:
                allowance_message = (f"{usage_count} usage records; spent"
                                     f" estimate"
                                     f" {allowance['spent_estimate_minor']}"
                                     " within budget cap")
            else:
                allowance_message = f"{usage_count} usage records recorded"
            checks.append({
                "check_id": "allowance_report", "category": "ALLOWANCE",
                "title": "Allowance report", "status": "PASS",
                "message": allowance_message,
                "evidence": {"spent_estimate_minor": allowance["spent_estimate_minor"],
                             "budget_cap_minor": allowance["budget_cap_minor"],
                             "windows": len(allowance["allowance_windows"])}})

        passed = sum(1 for c in checks if c["status"] == "PASS")
        warned = sum(1 for c in checks if c["status"] == "WARN")
        failed = sum(1 for c in checks if c["status"] == "FAIL")
        unassessed = sum(1 for c in checks if c["status"] == "UNASSESSED")
        overall = "FAILED" if failed else ("PASSED_WITH_WARNINGS" if warned
                                           else "PASSED")

        document = {
            # hash covers the evidence content; the report_id is assigned after
            # hashing and is not part of the hashed document
            "job_id": job_id,
            "render_id": render_id,
            "render_identity": render["render_identity"],
            "output_sha256": render["output_sha256"],
            "policy": f"{policy['policy_id']}@{policy['version']}",
            "overall_status": overall,
            "checks": checks,
            "disclosure": disclosure,
            "provenance": provenance,
            "allowance": allowance,
        }
        report_sha = _sha(_dumps(document))
        report_id = new_id("qar")
        now = utc_now_iso()
        self.conn.execute(
            "INSERT INTO qa_reports (report_id, job_id, render_id, render_identity,"
            " output_sha256, policy_id, policy_version, overall_status, checks_json,"
            " disclosure_json, provenance_json, allowance_json, report_sha256,"
            " passed_count, warning_count, failed_count, unassessed_count,"
            " created_by, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (report_id, job_id, render_id, render["render_identity"],
             render["output_sha256"], policy["policy_id"], policy["version"],
             overall, _dumps(checks), _dumps(disclosure), _dumps(provenance),
             _dumps(allowance), report_sha, passed, warned, failed, unassessed,
             actor, now))
        findings = []
        for check in checks:
            if check["status"] == "FAIL":
                findings.append(self._add_finding(
                    report_id, job_id, render, check, "BLOCKER", now))
            elif check["status"] == "WARN":
                findings.append(self._add_finding(
                    report_id, job_id, render, check, "WARNING", now))
        for extra in extra_findings:
            findings.append(self._add_finding(
                report_id, job_id, render, extra, extra["severity"], now))

        # advance the job into the QA stage through the approved transition
        # path (PLANNING -> ASSET_PRODUCTION -> RENDERING -> QA); each hop is
        # validated and recorded by JobsRepo.transition
        for target in QA_ADVANCE_PATH.get(job["current_state"], []):
            self.jobs.transition(job_id, target, actor="qa-engine",
                                 reason=f"QA report {report_id}: production"
                                        f" advanced to {target} for quality"
                                        " assessment")
        record_event(self.conn, operation="qa_report_create", outcome="SUCCEEDED",
                     job_id=job_id, render_id=render_id,
                     detail={"report_id": report_id, "overall_status": overall,
                             "policy": f"{policy['policy_id']}@{policy['version']}",
                             "failed": failed, "warnings": warned,
                             "unassessed": unassessed,
                             "report_sha256": report_sha})
        log(log_, 20, "qa report recorded", job_id=job_id, render_id=render_id,
            overall=overall)
        return {"report": self.get(report_id), "findings": findings}

    def _add_finding(self, report_id: str, job_id: str, render: dict,
                     check: dict, severity: str, now: str) -> dict:
        finding_id = new_id("fnd")
        self.conn.execute(
            "INSERT INTO qa_findings (finding_id, report_id, job_id, render_id,"
            " render_identity, output_sha256, check_id, category, severity,"
            " status, title, message, evidence_json, created_at)"
            " VALUES (?,?,?,?,?,?,?,?,?, 'OPEN', ?,?,?,?)",
            (finding_id, report_id, job_id, render["render_id"],
             render["render_identity"], render["output_sha256"],
             check.get("check_id"), check.get("category"), severity,
             check.get("title") or check.get("check_id"),
             check.get("message"), _dumps(check.get("evidence") or {}), now))
        return self.get_finding(finding_id)

    # -- findings --------------------------------------------------------------
    def resolve_finding(self, finding_id: str, to_status: str, *,
                        note: str | None = None, actor: str = "studio-operator") -> dict:
        finding = self.get_finding(finding_id)
        current = finding["status"]
        if to_status not in FINDING_STATUSES:
            raise errors.InvalidStateValueError(
                f"finding status must be one of {FINDING_STATUSES}")
        allowed = {("OPEN", "ACKNOWLEDGED"), ("OPEN", "RESOLVED"),
                   ("OPEN", "WAIVED"), ("ACKNOWLEDGED", "RESOLVED"),
                   ("ACKNOWLEDGED", "WAIVED")}
        if (current, to_status) not in allowed:
            raise errors.InvalidTransitionError(
                f"finding {current} -> {to_status} is not a forward-only"
                " resolution step",
                finding_id=finding_id, from_status=current, to_status=to_status)
        if to_status in ("RESOLVED", "WAIVED") and not (note or "").strip():
            raise errors.InvalidStateValueError(
                f"moving a finding to {to_status} requires a recorded"
                " justification")
        if to_status == "WAIVED" and finding["severity"] == "BLOCKER":
            raise errors.InvalidStateValueError(
                "a BLOCKER finding cannot be waived; fix the render or request"
                " a revision")
        now = utc_now_iso()
        self.conn.execute(
            "UPDATE qa_findings SET status=?, resolution_note=?, resolved_by=?,"
            " resolved_at=? WHERE finding_id=?",
            (to_status, note, actor, now, finding_id))
        record_event(self.conn, operation="qa_finding_resolve", outcome="SUCCEEDED",
                     job_id=finding["job_id"], render_id=finding["render_id"],
                     detail={"finding_id": finding_id, "from_status": current,
                             "to_status": to_status, "actor": actor,
                             "severity": finding["severity"]})
        return self.get_finding(finding_id)

    # -- queries ---------------------------------------------------------------
    def get(self, report_id: str) -> dict:
        return self._report(report_id)

    def get_finding(self, finding_id: str) -> dict:
        row = self.conn.execute("SELECT * FROM qa_findings WHERE finding_id=?",
                                (finding_id,)).fetchone()
        if row is None:
            raise errors.NotFoundError(f"qa finding {finding_id!r} not found")
        return self._finding(row)

    def list(self, job_id: str) -> list[dict]:
        self.jobs.get(job_id)
        rows = self.conn.execute(
            "SELECT * FROM qa_reports WHERE job_id=? ORDER BY created_at, rowid",
            (job_id,)).fetchall()
        return [self._report(r) for r in rows]

    def list_for_render(self, render_id: str) -> list[dict]:
        rows = self.conn.execute(
            "SELECT * FROM qa_reports WHERE render_id=? ORDER BY created_at,"
            " rowid", (render_id,)).fetchall()
        return [self._report(r) for r in rows]

    def latest_for_render(self, render_id: str) -> dict | None:
        row = self.conn.execute(
            "SELECT * FROM qa_reports WHERE render_id=? ORDER BY created_at DESC,"
            " rowid DESC LIMIT 1", (render_id,)).fetchone()
        return self._report(row) if row else None

    def findings(self, report_id: str | None = None,
                 render_id: str | None = None,
                 job_id: str | None = None,
                 status: str | None = None) -> list[dict]:
        q = "SELECT * FROM qa_findings WHERE 1=1"
        params: list = []
        if report_id:
            q += " AND report_id=?"
            params.append(report_id)
        if render_id:
            q += " AND render_id=?"
            params.append(render_id)
        if job_id:
            q += " AND job_id=?"
            params.append(job_id)
        if status:
            q += " AND status=?"
            params.append(status)
        q += " ORDER BY created_at, rowid"
        return [self._finding(r) for r in self.conn.execute(q, params).fetchall()]

    def blocking_findings(self, render_id: str) -> list[dict]:
        marks = ",".join("?" for _ in BLOCKING_STATUSES)
        rows = self.conn.execute(
            "SELECT * FROM qa_findings WHERE render_id=? AND severity='BLOCKER'"
            f" AND status IN ({marks}) ORDER BY created_at",
            (render_id, *sorted(BLOCKING_STATUSES))).fetchall()
        return [self._finding(r) for r in rows]

    # -- internal ---------------------------------------------------------------
    def _report(self, row) -> dict:
        if not isinstance(row, sqlite3.Row):
            row = self.conn.execute("SELECT * FROM qa_reports WHERE report_id=?",
                                    (row if isinstance(row, str) else row["report_id"],)
                                    ).fetchone()
        if row is None:
            raise errors.NotFoundError("qa report not found")
        d = dict(row)
        d["checks"] = json.loads(d.pop("checks_json"))
        for key in ("disclosure", "provenance", "allowance"):
            raw = d.pop(f"{key}_json", None)
            d[key] = json.loads(raw) if raw else None
        return d

    def _finding(self, row) -> dict:
        d = dict(row)
        if d.get("evidence_json"):
            d["evidence"] = json.loads(d.pop("evidence_json"))
        else:
            d.pop("evidence_json", None)
        return d

    def _render(self, render_id: str) -> dict:
        row = self.conn.execute("SELECT * FROM renders WHERE render_id=?",
                                (render_id,)).fetchone()
        if row is None:
            raise errors.NotFoundError(f"render {render_id!r} not found")
        return dict(row)

    def _timeline(self, timeline_id: str) -> dict:
        row = self.conn.execute("SELECT * FROM render_timelines WHERE timeline_id=?",
                                (timeline_id,)).fetchone()
        if row is None:
            raise errors.NotFoundError(f"timeline {timeline_id!r} not found")
        return dict(row)

    def _timeline_content(self, content_uri: str) -> dict:
        return json.loads(self.storage.read_bytes(content_uri).decode())

    def _manifest(self, manifest_id: str) -> dict:
        row = self.conn.execute("SELECT * FROM manifests WHERE manifest_id=?",
                                (manifest_id,)).fetchone()
        return dict(row) if row else {}

    def _output_path(self, render: dict):
        asset = self.conn.execute("SELECT storage_uri FROM assets WHERE asset_id=?",
                                  (render["output_asset_id"],)).fetchone()
        if asset is None:
            return None
        try:
            return self.storage.local_path(asset["storage_uri"])
        except errors.AVPError:
            return None
