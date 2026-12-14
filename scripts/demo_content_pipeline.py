#!/usr/bin/env python3
"""M2 acceptance demonstration: idea -> validated production manifest,
including the P3 route-reassignment semantics.

Runs against a throwaway workspace (temp dir, paid_ops_enabled=False, MOCK
providers only - no network):
1. initialize a fresh production DB (migrations 0001-0004) + checkpoint DB
2. idea intake with the required capture fields; create the production job
   from the idea (job <-> idea relationship persisted)
3. run the embedded LangGraph content pipeline up to its designed interrupt
   (before build_manifest), SIMULATE A CRASH, and resume from the checkpoint
4. manifest v1 built, validated, production-ready -> job advances to PLANNING
5. P3: re-assign one shot's route -> manifest v2; manifest v1 remains
   immutable, unaffected assets untouched byte-for-byte
6. gating proof: defer another shot -> manifest v3 is schema-valid but NOT
   production-ready and can never be marked validated
"""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from avp.bootstrap import initialize
from avp.config import Settings
from avp.content.breakdown import SceneBreakdownRepo
from avp.content.ideas import IdeasRepo
from avp.content.manifest import ManifestBuilder, ManifestValidator
from avp.db import connect
from avp.orchestration.content_graph import run_content_pipeline
from avp.repos import AssetsRepo, JobsRepo
from avp.storage import StorageBackend


def main() -> int:
    report = {}
    with tempfile.TemporaryDirectory(prefix="avp_m2_demo_") as tmp:
        tmp_path = Path(tmp)
        settings = Settings(
            env_name="demo",
            db_path=tmp_path / "data" / "production.sqlite3",
            checkpoint_db_path=tmp_path / "data" / "checkpoints.sqlite3",
            storage_root=tmp_path / "media",
            log_file=None,
            paid_ops_enabled=False,
        )
        report["step_1_initialize"] = initialize(settings)

        conn = connect(settings.db_path)
        storage = StorageBackend(settings.storage_root)

        # --- idea intake ----------------------------------------------------
        ideas = IdeasRepo(conn)
        idea = ideas.create(
            title="Rooftop chase at dawn",
            description="A courier is chased across city rooftops by a drone "
                        "after stealing the wrong package.",
            intended_audience="action short-film fans, 18-34",
            format_profile_id="prof_action_cinematic",
            language="en",
            target_duration_seconds=60,
            creative_direction="High contrast, dawn light, kinetic camera.")
        job = ideas.create_job(idea["idea_id"], jobs_repo=JobsRepo(conn))
        job_id = job["job_id"]
        report["step_2_idea_and_job"] = {
            "idea_id": idea["idea_id"],
            "job_id": job_id,
            "job_state": job["current_state"],
            "idea_linked": job["idea"]["idea_id"] == idea["idea_id"],
        }

        # --- pipeline phase 1 (interrupt before build_manifest) -------------
        first = run_content_pipeline(settings, job_id)
        steps = [n.split(":")[0] for n in first["result"]["notes"]]
        report["step_3_pipeline_phase_1"] = {
            "steps": steps, "state_after": JobsRepo(conn).get(job_id)["current_state"]}

        # --- simulated crash + resume from the LangGraph checkpoint ---------
        second = run_content_pipeline(settings, job_id, resume=True)
        last_note = second["result"]["notes"][-1]
        report["step_3_pipeline_resumed"] = {
            "final_node_note": last_note,
            "state_after": JobsRepo(conn).get(job_id)["current_state"]}

        # --- P3: route re-assignment -> manifest v2 --------------------------
        builder = ManifestBuilder(conn, storage)
        validator = ManifestValidator(conn, storage)
        manifests = sorted(conn.execute(
            "SELECT manifest_id, version, content_hash FROM manifests"
            " WHERE job_id=? ORDER BY version", (job_id,)).fetchall())
        v1 = manifests[0]
        bd = SceneBreakdownRepo(conn, storage).get_latest(job_id)
        shot = bd["scenes"][1]["shots"][0]
        SceneBreakdownRepo(conn, storage).assign_route(
            shot["shot_id"], "procedural",
            {"procedural_spec": "Kinetic title card built in Blender"})
        built2 = builder.build(job_id)
        val2 = validator.validate_manifest(job_id, built2["manifest"]["manifest_id"])
        v1_after = conn.execute(
            "SELECT content_hash FROM manifests WHERE manifest_id=?",
            (v1["manifest_id"],)).fetchone()
        report["step_4_route_reassignment_P3"] = {
            "manifest_v1": {"id": v1["manifest_id"], "hash": v1["content_hash"]},
            "manifest_v2": {"id": built2["manifest"]["manifest_id"],
                            "version": built2["manifest"]["version"],
                            "validated": val2["validated"]},
            "v1_immutable": v1_after["content_hash"] == v1["content_hash"],
            "reassigned_shot": shot["shot_id"]}

        # --- an unaffected asset stays untouched -----------------------------
        asset = AssetsRepo(conn, storage).register(
            asset_type="REFERENCE_IMAGE", file_name="rooftop_ref.jpg",
            data=b"reference-image-bytes", job_id=job_id,
            source_type="external_import",
            license_metadata={"license": "CC0", "source": "self-shot"})
        SceneBreakdownRepo(conn, storage).add_reference(
            job_id, reference_kind="SCENE_IMAGE",
            scene_id=bd["scenes"][0]["scene_id"], asset_id=asset["asset_id"])
        built3 = builder.build(job_id)
        validator.validate_manifest(job_id, built3["manifest"]["manifest_id"])
        asset_after = AssetsRepo(conn, storage).get(asset["asset_id"])
        report["step_5_asset_untouched"] = {
            "asset_id": asset["asset_id"],
            "sha256_stable": asset_after["sha256"] == asset["sha256"],
            "created_at_stable": asset_after["created_at"] == asset["created_at"]}

        # --- gating: a deferred shot can never become production-ready ------
        bd_now = SceneBreakdownRepo(conn, storage).get_latest(job_id)
        deferred_shot = bd_now["scenes"][2]["shots"][0]["shot_id"]
        SceneBreakdownRepo(conn, storage).assign_route(deferred_shot, "deferred")
        built4 = builder.build(job_id)
        val4 = validator.validate_manifest(job_id, built4["manifest"]["manifest_id"])
        report["step_6_gating_deferred"] = {
            "manifest_version": built4["manifest"]["version"],
            "passed": val4["passed"],
            "production_ready": val4["production_ready"],
            "blockers": [b["code"] for b in val4["blockers"]],
            "validated": val4["validated"]}

        report["final_job_state"] = JobsRepo(conn).get(job_id)["current_state"]
        report["state_transitions"] = [
            {"from": t["from_state"], "to": t["to_state"], "actor": t["actor"]}
            for t in JobsRepo(conn).transitions(job_id)]
        conn.close()

    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
