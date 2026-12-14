"""M3 acceptance §12.15/§12.18/§12.19: manifest version integrity with
character versions, persistence/recovery across connections, and the
M1/M2 regression guards (single authority, paid lane still blocked)."""
from __future__ import annotations

import pytest

from avp import errors
from avp.creative.characters import CharacterRegistry
from avp.creative.generation import GenerationService
from avp.content.manifest import ManifestBuilder, ManifestValidator
from avp.db import connect
from avp.storage import StorageBackend


VISUAL_V1 = {"appearance": "courier, black undercut",
             "clothing_and_accessories": "charcoal hoodie"}
VISUAL_V2 = {"appearance": "courier, black undercut",
             "clothing_and_accessories": "grey winter jacket"}


@pytest.fixture
def provisioned(conn, settings, pipeline_job):
    """Pipeline job + approved/associated character v1 + approved reference."""
    storage = StorageBackend(settings.storage_root)
    characters = CharacterRegistry(conn)
    refs = __import__("avp.creative.references",
                      fromlist=["ReferenceManager"]).ReferenceManager(
                          conn, storage)
    c = characters.create(name="Kira Vale",
                          description="recurring courier protagonist")
    v1 = characters.create_version(c["character_id"],
                                   visual_identity=VISUAL_V1,
                                   change_note="initial design")
    characters.set_version_status(v1["character_version_id"], "APPROVED")
    bd = pipeline_job["breakdown"]
    characters.associate(v1["character_version_id"],
                         job_id=pipeline_job["job_id"],
                         scene_id=bd["scenes"][0]["scene_id"],
                         shot_id=bd["scenes"][0]["shots"][0]["shot_id"])
    ref = refs.register(data=b"face-sheet", file_name="face.png",
                        reference_category="CHARACTER_REFERENCE",
                        character_id=c["character_id"],
                        source_type="system_generated")
    refs.set_approval(ref["reference_id"], "VALIDATED")
    return {"pipeline": pipeline_job, "character": c, "v1": v1, "ref": ref,
            "characters": characters, "refs": refs}


def test_manifest_pins_exact_character_version(provisioned, conn, settings):
    """M2 manifests now resolve registry-backed character versions; the pin
    is the EXACT version (directive §8: no silent inheritance)."""
    storage = StorageBackend(settings.storage_root)
    job_id = provisioned["pipeline"]["job_id"]
    builder = ManifestBuilder(conn, storage)
    built = builder.build(job_id)
    content = built["content"]
    cv_refs = [r for r in content["character_version_references"]
               if r.get("character_version_id")]
    assert cv_refs and cv_refs[0]["resolved"]["character_version"] == 1
    assert cv_refs[0]["resolved"]["visual_identity"]["appearance"] == \
        VISUAL_V1["appearance"]
    # the pinned version froze at build time (DATA_MODEL §3.7)
    assert provisioned["characters"].get_version(
        provisioned["v1"]["character_version_id"])["status"] == "FROZEN"

    # revise -> v2. The v1 manifest content STILL pins v1 (byte-for-byte);
    # v2 enters production only via an explicit association -> manifest v2
    v2 = provisioned["characters"].revise(
        provisioned["character"]["character_id"],
        visual_identity=VISUAL_V2, change_note="winter costume")
    old_content = ManifestValidator(conn, storage).manifests_for_job(
        job_id, built["manifest"]["manifest_id"])
    raw = storage.read_bytes(old_content["content_uri"]).decode()
    assert VISUAL_V1["clothing_and_accessories"] in raw
    assert VISUAL_V2["clothing_and_accessories"] not in raw

    # explicit re-association of v2 to the job's scenes
    provisioned["characters"].associate(
        v2["character_version_id"], job_id=job_id,
        scene_id=provisioned["pipeline"]["breakdown"]["scenes"][0]["scene_id"],
        shot_id=provisioned["pipeline"]["breakdown"]["scenes"][0]["shots"][0][
            "shot_id"])
    # rebuild -> NEW manifest version; v2 now appears because the owner
    # EXPLICITLY associated it (never inherited silently), and v1 stays
    # pinned exactly as production recorded it
    built2 = builder.build(job_id)
    assert built2["manifest"]["version"] == built["manifest"]["version"] + 1
    cv2 = [r for r in built2["content"]["character_version_references"]
           if r.get("character_version_id")]
    versions_in_manifest = {r["resolved"]["character_version"] for r in cv2}
    assert versions_in_manifest == {1, 2}
    # the v1 block inside manifest v2 is unchanged (historical record)
    v1_block = next(r for r in cv2
                    if r["resolved"]["character_version"] == 1)
    assert v1_block["resolved"]["visual_identity"]["appearance"] == \
        VISUAL_V1["appearance"]


def test_manifest_reproducible_with_character_refs(provisioned, conn,
                                                   settings):
    storage = StorageBackend(settings.storage_root)
    builder = ManifestBuilder(conn, storage)
    b1 = builder.build(provisioned["pipeline"]["job_id"])
    b2 = builder.build(provisioned["pipeline"]["job_id"])
    assert b1["content"]["reproducibility"]["inputs_hash"] == \
        b2["content"]["reproducibility"]["inputs_hash"]
    assert b1["content"]["character_version_references"] == \
        b2["content"]["character_version_references"]


def test_manifest_validator_rejects_dangling_character_version(
        provisioned, conn, settings):
    storage = StorageBackend(settings.storage_root)
    validator = ManifestValidator(conn, storage)
    b1 = ManifestBuilder(conn, storage).build(
        provisioned["pipeline"]["job_id"])
    import json as _json
    doc = _json.loads(_json.dumps(b1["content"]))
    # forge a dangling character-version reference
    doc["character_version_references"].append({
        "reference_id": "ref_forged", "reference_kind": "CHARACTER_VERSION",
        "ref_mode": "logical", "character_version_id": "charver_ghost"})
    result = validator.validate_document(doc)
    assert not result["passed"]
    codes = {e["code"] for e in result["errors"]}
    assert "CHARACTER_VERSION_NOT_FOUND" in codes


def test_persistence_and_recovery_across_connections(settings, provisioned):
    """§12.18: close the connection, reopen - characters, requests and
    history persist; a lost-success request reconciles on the new
    connection."""
    conn1_path = settings.db_path
    from avp.db import connect
    # first connection already closed by fixture teardown? Use a fresh one
    conn = connect(conn1_path)
    storage = StorageBackend(settings.storage_root)
    service = GenerationService(conn, storage, settings)
    characters = CharacterRegistry(conn)
    refs = __import__("avp.creative.references",
                      fromlist=["ReferenceManager"]).ReferenceManager(
                          conn, storage)
    c = characters.create(name="Persista", description="d")
    v1 = characters.create_version(c["character_id"],
                                   visual_identity={"appearance": "x"},
                                   change_note="v1")
    characters.set_version_status(v1["character_version_id"], "APPROVED")
    job_id = provisioned["pipeline"]["job_id"]
    bd = provisioned["pipeline"]["breakdown"]
    characters.associate(v1["character_version_id"], job_id=job_id,
                         scene_id=bd["scenes"][0]["scene_id"])
    ref = refs.register(data=b"p", file_name="p.png",
                        reference_category="CHARACTER_REFERENCE",
                        character_id=c["character_id"],
                        source_type="system_generated")
    req = service.repos.create(
        job_id, provider_id="mock_visual", operation="generate_image",
        prompt="persist test", scene_id=bd["scenes"][0]["scene_id"],
        character_version_ids=[v1["character_version_id"]],
        reference_asset_ids=[ref["reference_id"]])
    service.validate(req["request_id"])
    executed = service.execute(req["request_id"])
    asset_id = executed["output_asset_ids"][0]
    # simulate a crash before the COMPLETED write
    conn.execute("UPDATE generation_requests SET status='PROCESSING'"
                 " WHERE request_id=?", (req["request_id"],))
    conn.close()

    # ---- new connection: everything persisted, recovery works ----
    conn2 = connect(conn1_path)
    service2 = GenerationService(conn2, storage, settings)
    assert CharacterRegistry(conn2).get_version(
        v1["character_version_id"])["status"] == "FROZEN"
    assert service2.assets.get(asset_id)["asset_id"] == asset_id
    recovered = service2.execute(req["request_id"])
    assert recovered["status"] == "COMPLETED" and recovered["reused"] is True
    assert recovered["output_asset_ids"] == [asset_id]
    n_assets = conn2.execute("SELECT COUNT(*) AS c FROM assets WHERE"
                             " job_id=?", (job_id,)).fetchone()["c"]
    recovered_again = service2.execute(req["request_id"])
    assert recovered_again["reused"] is True
    n_after = conn2.execute("SELECT COUNT(*) AS c FROM assets WHERE"
                            " job_id=?", (job_id,)).fetchone()["c"]
    assert n_assets == n_after  # still exactly one registration
    conn2.close()


def test_single_authority_and_no_second_registry(settings, conn):
    """M3 adds NO second production store: every creative table lives in the
    SAME SQLite production DB; the checkpoint DB remains LangGraph-only."""
    tables = {r["name"] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
    for t in ("characters", "character_versions", "voice_profiles",
              "reference_assets", "generation_requests", "rights_records",
              "character_scene_associations", "assets", "production_jobs",
              "manifests", "content_references"):
        assert t in tables, t
    ckpt = connect(settings.checkpoint_db_path)
    ckpt_tables = {r["name"] for r in ckpt.execute(
        "SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
    ckpt.close()
    for t in ("characters", "reference_assets", "generation_requests",
              "rights_records", "assets", "production_jobs"):
        assert t not in ckpt_tables, f"{t} leaked into the checkpoint DB"


def test_paid_lane_still_structurally_blocked_under_m3(settings, conn):
    """M1 safeguard intact through M3: a paid adapter with
    paid_ops_enabled=false refuses BEFORE any I/O."""
    from avp.providers.mock import MockPaidProvider
    adapter = MockPaidProvider(conn, settings)
    with pytest.raises(errors.PaidOperationsDisabled):
        adapter.execute("generate_image", {"prompt": "x"})
    # and the hosted-voice paid lane cannot even be constructed
    with pytest.raises(errors.ProviderNotConnected):
        __import__("avp.providers.registry",
                   fromlist=["ProviderRegistry"]).ProviderRegistry() \
            .create_adapter("hosted_voice", conn, settings)
