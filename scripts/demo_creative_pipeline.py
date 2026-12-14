"""VS-1 demonstration: the M3 creative production workflow on the initial
cinematic action short (ACTION_CINEMATIC profile), end to end on MOCK lanes.

Demonstrated (M3 directive §9):
  1.  Character creation (fictional recurring character, persistent identity)
  2.  Reference image registration (asset-backed, checksummed)
  3.  Character version creation (v1 approved -> frozen on use)
  4.  Voice profile creation (narration voice, provider-independent)
  5.  Assignment to M2 scenes and shots (exact-version associations)
  6.  Provider capability validation (declarations + request validation)
  7.  Generation request creation (bound to manifest version)
  8.  Mock generation execution (mock_visual lane)
  9.  Output asset registration (same M1 registry, full provenance)
  10. Rights and provenance tracking (evidence rule, UNVERIFIED default)
  11. Retry and recovery behaviour (failure -> retry; lost success reconciled)
  12. Preservation of historical character versions (v1 immutable in
      manifests; v2 enters only via explicit association)

Plus: imported media (human-assisted Flow lane -> complete_import with
license metadata) and a second, environment reference.

Run:  python scripts/demo_creative_pipeline.py
"""
from __future__ import annotations

import json
import shutil
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))
sys.path.insert(0, str(REPO_ROOT))

from avp.config import Settings  # noqa: E402
from avp.bootstrap import initialize  # noqa: E402
from avp.db import connect  # noqa: E402
from avp.storage import StorageBackend  # noqa: E402
from tests.conftest import build_pipeline_job  # noqa: E402

from avp.creative.characters import CharacterRegistry  # noqa: E402
from avp.creative.generation import GenerationService  # noqa: E402
from avp.creative.references import ReferenceManager  # noqa: E402
from avp.creative.rights import RightsRepo  # noqa: E402
from avp.creative.voice import VoiceProfileRegistry  # noqa: E402
from avp.ledger import AllowanceLedger  # noqa: E402
from avp.providers.registry import list_declarations  # noqa: E402
from avp.repos import JobsRepo  # noqa: E402

STEP = "\n\033[36m== {} ==\033[0m"


def show(title: str, payload=None) -> None:
    print(STEP.format(title))
    if isinstance(payload, dict):
        print(json.dumps(payload, indent=2, ensure_ascii=False, default=str))
    elif payload is not None:
        print(payload)


def main() -> int:
    workdir = Path(tempfile.mkdtemp(prefix="m3_demo_"))
    settings = Settings(
        env_name="demo", db_path=workdir / "data" / "production.sqlite3",
        checkpoint_db_path=workdir / "data" / "checkpoints.sqlite3",
        storage_root=workdir / "media", log_file=None)
    summary = initialize(settings)
    conn = connect(settings.db_path)
    storage = StorageBackend(settings.storage_root)
    print(json.dumps({"bootstrap": summary["schema_migrations"],
                      "workdir": str(workdir)}, indent=2))

    # ---- M2 prerequisite: idea -> validated production-ready manifest ----
    show("STEP 0 | M2 pipeline: idea -> script -> breakdown -> manifest v1")
    pipeline = build_pipeline_job(conn, storage)
    job_id = pipeline["job_id"]
    manifest = pipeline["manifest"]
    print(json.dumps({"job_id": job_id, "state": "PLANNING",
                      "manifest_id": manifest["manifest_id"],
                      "manifest_version": manifest["version"],
                      "production_ready":
                          pipeline["validation"]["production_ready"],
                      "scenes": len(pipeline["breakdown"]["scenes"])},
                     indent=2))
    bd = pipeline["breakdown"]
    scene_ids = [s["scene_id"] for s in bd["scenes"]]
    shot_ids = [sh["shot_id"] for s in bd["scenes"] for sh in s["shots"]]

    characters = CharacterRegistry(conn)
    refs = ReferenceManager(conn, storage)
    voices = VoiceProfileRegistry(conn)
    rights = RightsRepo(conn)
    service = GenerationService(conn, storage, settings)
    repos = service.repos

    # ---- 1. character creation -------------------------------------------
    show("STEP 1 | Character creation: Kira Vale (fictional recurring)")
    kira = characters.create(
        name="Kira Vale",
        description="Recurring rooftop courier and protagonist of the"
                    " VS-1 action-short series.",
        narrative_role="PROTAGONIST",
        personality="resourceful, guarded, quietly stubborn",
        backstory="Ex-messenger who knows every roof in the district",
        ownership={"origin": "fictional original character",
                   "likeness": "no real-person likeness",
                   "consent": "n/a (fully fictional)"})
    print(json.dumps({k: kira[k] for k in
                      ("character_id", "name", "narrative_role", "status")},
                     indent=2))

    # ---- 2. reference image registration ----------------------------------
    show("STEP 2 | Reference registration (asset-backed, checksummed)")
    face_ref = refs.register(
        data=b"PNG-mock: Kira neutral face turnaround v1",
        file_name="kira_face_turnaround_v1.png",
        reference_category="CHARACTER_TURNAROUND",
        character_id=kira["character_id"], source_type="system_generated")
    expr_ref = refs.register(
        data=b"PNG-mock: Kira expression sheet - alert, wind, impact",
        file_name="kira_expressions_v1.png",
        reference_category="EXPRESSION_REFERENCE",
        character_id=kira["character_id"], source_type="system_generated")
    for r in (face_ref, expr_ref):
        refs.set_approval(r["reference_id"], "VALIDATED")
    print(json.dumps([{k: r[k] for k in ("reference_id", "reference_category",
                                         "version", "sha256",
                                         "asset_approval_status")}
                      for r in (face_ref, expr_ref)], indent=2))
    # second, environment reference (directive §9: imported media / second ref)
    env_ref = refs.register(
        data=b"PNG-mock: dawn skyline plates, rooftop A",
        file_name="env_dawn_rooftop.png",
        reference_category="ENVIRONMENT_REFERENCE",
        environment_label="Dawn rooftop district",
        source_type="system_generated")
    refs.set_approval(env_ref["reference_id"], "VALIDATED")
    show("2b | Environment reference", {
        "reference_id": env_ref["reference_id"],
        "environment_label": env_ref["environment_label"],
        "version": env_ref["version"]})

    # ---- 3. character version v1 (approved, frozen on use) ----------------
    show("STEP 3 | Character version v1 (visual identity + approved refs)")
    v1 = characters.create_version(
        kira["character_id"],
        visual_identity={
            "appearance": "late-20s courier, athletic build, short black"
                          " hair, small scar over the left eyebrow",
            "body_proportions": "lean, 178cm, long limbs",
            "facial_characteristics": "sharp jaw, dark eyes, wind-chapped"
                                      " cheeks",
            "hair_and_features": "black undercut, silver stud in left ear",
            "clothing_and_accessories": "charcoal hoodie, orange courier"
                                        " bag, fingerless gloves",
            "color_palette": {"primary": "#1c1c1e", "accent": "#ff6b35"},
            "visual_style": "cinematic live action, high-contrast grade"},
        voice_identity={"voice_description": "low, clipped, breathless after"
                         " sprints", "accent_language": "en, neutral",
                        "speaking_style": "terse action lines"},
        continuity_rules=["scar over left eyebrow in every shot",
                          "orange courier bag never disappears mid-scene",
                          "hair stays an undercut; no regrowth between cuts"],
        approved_reference_ids=[face_ref["reference_id"],
                                expr_ref["reference_id"]],
        change_note="initial series design")
    characters.set_version_status(v1["character_version_id"], "APPROVED")
    print(json.dumps({"character_version_id": v1["character_version_id"],
                      "version": v1["version"], "status": "APPROVED",
                      "approved_reference_ids":
                          v1["approved_reference_ids"]}, indent=2))

    # ---- 4. voice profile ---------------------------------------------------
    show("STEP 4 | Voice profile (narration voice, provider-independent)")
    narrator = voices.create(
        name="Storyteller A", intended_role="NARRATION", language="en",
        accent_description="neutral American, lightly gravelled",
        voice_characteristics="warm mid-register, controlled breath",
        delivery_instructions="measured pace; land the action verbs; hush on"
                              " the reveal",
        speaking_pace="150 wpm", emotional_range="tension-calm spectrum",
        provider_preference="kokoro_local",
        provider_config={"note": "kokoro runtime not yet owner-validated;"
                                 " preference is data only"})
    print(json.dumps({k: narrator[k] for k in
                      ("voice_profile_id", "name", "intended_role",
                       "provider_preference")}, indent=2))

    # ---- 5. assignment to M2 scenes/shots (exact versions) ------------------
    show("STEP 5 | Character version -> scene/shot associations (freeze)")
    assoc1 = characters.associate(v1["character_version_id"], job_id=job_id,
                                  scene_id=scene_ids[0], shot_id=shot_ids[0],
                                  role_in_scene="protagonist - opening chase")
    assoc2 = characters.associate(v1["character_version_id"], job_id=job_id,
                                  scene_id=scene_ids[1],
                                  role_in_scene="protagonist - escalation")
    print(json.dumps([{k: a[k] for k in ("association_id", "scene_id",
                                         "shot_id", "role_in_scene")}
                      for a in (assoc1, assoc2)], indent=2))
    frozen = characters.get_version(v1["character_version_id"])
    print(json.dumps({"version_status_after_association": frozen["status"]},
                     indent=2))

    # ---- 6. provider capability validation ----------------------------------
    show("STEP 6 | Provider capability declarations + validation")
    decls = {d["provider_id"]: d for d in list_declarations()}
    print(json.dumps({pid: {"connected": d["connected"],
                            "lane": d["lane"],
                            "operations": d["operations"],
                            "reference_images":
                                d["supports_reference_images"],
                            "character_refs":
                                d["supports_character_references"],
                            "licensing": d["licensing_status"]}
                      for pid, d in decls.items()
                      if pid in ("mock_visual", "mock_voice", "flow",
                                 "kokoro_local", "hosted_voice",
                                 "asset_import")}, indent=2))

    # ---- 7. generation request creation -------------------------------------
    show("STEP 7 | Generation request (manifest-bound, character + refs)")
    req = repos.create(
        job_id, provider_id="mock_visual", operation="generate_image",
        prompt="Kira vaults the rooftop gap at dawn, 9:16, high contrast",
        parameters={"resolution": "720p", "width": 720, "height": 1280},
        scene_id=scene_ids[0], shot_id=shot_ids[0],
        character_version_ids=[v1["character_version_id"]],
        reference_asset_ids=[face_ref["reference_id"],
                             expr_ref["reference_id"]],
        manifest_id=manifest["manifest_id"],
        manifest_version=manifest["version"], route_id="provider_api")
    print(json.dumps({"request_id": req["request_id"],
                      "provider_id": req["provider_id"],
                      "operation": req["operation"],
                      "scene_id": req["scene_id"], "shot_id": req["shot_id"],
                      "character_version_ids": req["character_version_ids"],
                      "reference_asset_ids": req["reference_asset_ids"],
                      "manifest_version": req["manifest_version"]},
                     indent=2))

    # ---- 8. mock generation execution ----------------------------------------
    show("STEP 8 | Mock execution (validate -> execute on mock_visual)")
    val = service.validate(req["request_id"])
    print(json.dumps({"validate": val["status"]}, indent=2))
    executed = service.execute(req["request_id"])
    asset = service.assets.get(executed["output_asset_ids"][0])
    print(json.dumps({"status": executed["status"],
                      "output_asset_id": asset["asset_id"],
                      "asset_type": asset["asset_type"],
                      "sha256": asset["sha256"][:24] + "...",
                      "input_fingerprint": asset["input_fingerprint"][:24]
                      + "...",
                      "source_type": asset["source_type"],
                      "provider_id": asset["provider_id"]}, indent=2))

    # ---- 9/10. provenance + rights -------------------------------------------
    show("STEP 9 | Provenance chain (asset_dependencies)")
    deps = conn.execute("SELECT depends_on_kind, depends_on_ref,"
                        " input_fingerprint_component FROM"
                        " asset_dependencies WHERE asset_id=?",
                        (asset["asset_id"],)).fetchall()
    print(json.dumps([dict(d) for d in deps], indent=2))
    show("STEP 10 | Rights: UNVERIFIED by default, evidence-gated CLEARED")
    print(json.dumps(rights.status_for("ASSET", asset["asset_id"]), indent=2,
                     default=str))
    cleared = rights.assert_status(
        subject_type="ASSET", subject_id=asset["asset_id"],
        rights_status="CONDITIONALLY_CLEARED", evaluator="owner",
        conditions="mock-lane proof output; commercial use requires a"
                   " licensed lane + owner rights review",
        notes="evidence: this is a mock artifact, not real generated media")
    print(json.dumps({"rights_id": cleared["rights_id"],
                      "rights_status": cleared["rights_status"],
                      "conditions": cleared["conditions"]}, indent=2))

    # ---- 11. retry + recovery -------------------------------------------------
    show("STEP 11a | Retry after failure (no duplicate registrations)")
    req2 = repos.create(
        job_id, provider_id="mock_visual", operation="generate_image",
        prompt="Drone POV diving past Kira on the skyline",
        parameters={"resolution": "720p", "width": 720, "height": 1280},
        scene_id=scene_ids[0], shot_id=shot_ids[1],
        manifest_id=manifest["manifest_id"],
        manifest_version=manifest["version"])
    service.validate(req2["request_id"])
    AllowanceLedger(conn).ensure_window("mock_visual", "RECURRING_ALLOWANCE",
                                        "DAY", 50, "flow_credits")
    conn.execute("UPDATE allowance_ledger SET units_used=units_granted"
                 " WHERE provider_id='mock_visual'")
    try:
        service.execute(req2["request_id"])
    except Exception as exc:
        print(json.dumps({"attempt_1": "FAILED (allowance drained)",
                          "error": exc.code}, indent=2))
    conn.execute("UPDATE allowance_ledger SET units_used=0"
                 " WHERE provider_id='mock_visual'")
    done2 = service.retry(req2["request_id"])
    assets_for_job = conn.execute(
        "SELECT COUNT(*) AS c FROM assets WHERE job_id=? AND"
        " asset_type='IMAGE'", (job_id,)).fetchone()["c"]
    print(json.dumps({"retry_status": done2["status"],
                      "image_assets_in_job": assets_for_job,
                      "note": "exactly one registration across two attempts"},
                     indent=2))
    show("STEP 11b | Lost-success recovery (reconcile, never blind retry)")
    conn.execute("UPDATE generation_requests SET status='PROCESSING'"
                 " WHERE request_id=?", (req2["request_id"],))
    recovered = service.execute(req2["request_id"])
    print(json.dumps({"status": recovered["status"],
                      "reused": recovered["reused"],
                      "output_asset_ids": recovered["output_asset_ids"],
                      "reconciled_from": recovered.get(
                          "reconciled_from", "")[-40:]}, indent=2))

    # ---- 12. historical version preservation ----------------------------------
    show("STEP 12 | Revision v2 (v1 history preserved, no silent switch)")
    v2 = characters.revise(kira["character_id"],
                           visual_identity={
                               "clothing_and_accessories":
                                   "grey winter jacket, same orange bag"},
                           change_note="winter variant for episode 2")
    print(json.dumps({"v2_id": v2["character_version_id"],
                      "v2_version": v2["version"], "v2_status": v2["status"],
                      "v1_status": characters.get_version(
                          v1["character_version_id"])["status"],
                      "v1_clothing_still": characters.get_version(
                          v1["character_version_id"])
                          ["visual_identity"]["clothing_and_accessories"]},
                     indent=2))

    # ---- imported media (human-assisted Flow lane) -----------------------------
    show("STEP 13 | Imported media via the human-assisted Flow lane")
    req3 = repos.create(job_id, provider_id="flow",
                        operation="generate_video",
                        prompt="drone chase clip (human-produced in the Flow"
                               " UI outside this system)",
                        parameters={"duration_seconds": 6.0},
                        scene_id=scene_ids[2],
                        manifest_id=manifest["manifest_id"],
                        manifest_version=manifest["version"])
    val3 = service.validate(req3["request_id"])
    imported = service.complete_import(
        req3["request_id"], data=b"MP4-mock: human-produced drone chase clip",
        file_name="drone_chase_flow.mp4",
        license_metadata={"license_ref": "owner-produced in Flow UI",
                          "source_attribution":
                              "human-assisted Flow lane, owner account"},
        notes="imported under Route A; license metadata recorded")
    imported_asset = service.assets.get(imported["output_asset_ids"][0])
    print(json.dumps({"validated_to": val3["status"],
                      "import_status": imported["status"],
                      "asset_id": imported_asset["asset_id"],
                      "asset_type": imported_asset["asset_type"],
                      "source_type": imported_asset["source_type"],
                      "license_ref": imported_asset["license_metadata"][
                          "license_ref"]}, indent=2))

    # ---- final state ------------------------------------------------------------
    show("FINAL | Job, character, request summary")
    print(json.dumps({
        "job": JobsRepo(conn).get(job_id)["current_state"],
        "characters": len(characters.list()),
        "character_versions": len(characters.list_versions(
            kira["character_id"])),
        "references": len(refs.list(character_id=kira["character_id"],
                                    include_superseded=True)),
        "generation_requests": [r["status"] for r in repos.list(job_id)],
        "voice_profiles": len(voices.list()),
        "rights_records": len(rights.list()),
    }, indent=2))

    conn.close()
    shutil.rmtree(workdir, ignore_errors=True)
    print("\nDemo complete: 13 steps, all lanes MOCK, no network, no paid"
          " operations.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
