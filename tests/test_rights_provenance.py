"""M3 acceptance §12.11/§12.12: asset registration + provenance chains and
the rights metadata taxonomy."""
from __future__ import annotations

import pytest

from avp import errors
from avp.creative.generation import GenerationService
from avp.creative.references import ReferenceManager
from avp.creative.rights import RIGHTS_STATUSES, RightsRepo
from avp.storage import StorageBackend


@pytest.fixture
def service(conn, settings):
    return GenerationService(conn, StorageBackend(settings.storage_root),
                             settings)


def test_rights_taxonomy_exact_and_evidence_rule(conn):
    rights = RightsRepo(conn)
    assert RIGHTS_STATUSES == {"CLEARED", "CONDITIONALLY_CLEARED",
                               "UNVERIFIED", "PROHIBITED"}
    sid = "asset_someid"
    # CLEARED without evidence refused (directive §7)
    with pytest.raises(errors.RightsEvidenceRequired):
        rights.assert_status(subject_type="ASSET", subject_id=sid,
                             rights_status="CLEARED")
    ok = rights.assert_status(
        subject_type="ASSET", subject_id=sid, rights_status="CLEARED",
        evidence={"source_attribution": "owner-generated",
                  "license_ref": "none-required (original work)"},
        evaluator="owner")
    assert ok["rights_status"] == "CLEARED"
    assert ok["evidence_json"]["license_ref"]
    # CONDITIONALLY_CLEARED requires conditions; PROHIBITED requires a note
    with pytest.raises(errors.InvalidStateValueError):
        rights.assert_status(subject_type="ASSET", subject_id="a2",
                             rights_status="CONDITIONALLY_CLEARED")
    cond = rights.assert_status(subject_type="ASSET", subject_id="a2",
                                rights_status="CONDITIONALLY_CLEARED",
                                conditions="credit the source in description")
    assert "credit" in cond["conditions"]
    with pytest.raises(errors.InvalidStateValueError):
        rights.assert_status(subject_type="ASSET", subject_id="a3",
                             rights_status="PROHIBITED")
    rights.assert_status(subject_type="ASSET", subject_id="a3",
                         rights_status="PROHIBITED",
                         notes="uses a trademarked character without license")
    # newest record wins; history preserved
    rights.assert_status(subject_type="ASSET", subject_id=sid,
                         rights_status="CONDITIONALLY_CLEARED",
                         conditions="pending final review")
    assert rights.status_for("ASSET", sid)["rights_status"] == \
        "CONDITIONALLY_CLEARED"
    assert len(rights.list(subject_type="ASSET", subject_id=sid)) == 2
    # unknown enums refused
    with pytest.raises(errors.InvalidStateValueError):
        rights.assert_status(subject_type="ASSET", subject_id="a4",
                             rights_status="MAYBE")


def test_aggregation_rules(conn):
    rights = RightsRepo(conn)
    assert rights.aggregate([])["rights_status"] == "CLEARED"
    assert rights.aggregate([("ASSET", "missing")])["rights_status"] == \
        "UNVERIFIED"
    rights.assert_status(subject_type="ASSET", subject_id="b1",
                         rights_status="PROHIBITED", notes="unlicensed")
    rights.assert_status(subject_type="ASSET", subject_id="b2",
                         rights_status="CLEARED",
                         evidence={"license_ref": "CC0"})
    assert rights.aggregate([("ASSET", "b1"), ("ASSET", "b2")])[
        "rights_status"] == "PROHIBITED"
    assert rights.aggregate([("ASSET", "b2")])["rights_status"] == "CLEARED"


def test_generation_output_provenance_chain(service, pipeline_job):
    """Generated output carries: input_fingerprint, asset_dependencies rows
    (ASSET + CHARACTER_VERSION kinds), license note, UNVERIFIED rights."""
    refs = ReferenceManager(service.conn, service.storage)
    characters = __import__("avp.creative.characters",
                            fromlist=["CharacterRegistry"]).CharacterRegistry(
                                service.conn)
    c = characters.create(name="Kira Vale", description="courier")
    v1 = characters.create_version(
        c["character_id"],
        visual_identity={"appearance": "courier, black undercut"},
        change_note="v1")
    characters.set_version_status(v1["character_version_id"], "APPROVED")
    bd = pipeline_job["breakdown"]
    characters.associate(v1["character_version_id"],
                         job_id=pipeline_job["job_id"],
                         scene_id=bd["scenes"][0]["scene_id"],
                         shot_id=bd["scenes"][0]["shots"][0]["shot_id"])
    ref = refs.register(data=b"ref-bytes", file_name="ref.png",
                        reference_category="CHARACTER_REFERENCE",
                        character_id=c["character_id"],
                        source_type="system_generated")
    repos = service.repos
    req = repos.create(
        pipeline_job["job_id"], provider_id="mock_visual",
        operation="generate_image", prompt="rooftop vault",
        scene_id=bd["scenes"][0]["scene_id"],
        shot_id=bd["scenes"][0]["shots"][0]["shot_id"],
        character_version_ids=[v1["character_version_id"]],
        reference_asset_ids=[ref["reference_id"]])
    service.validate(req["request_id"])
    executed = service.execute(req["request_id"])
    asset_id = executed["output_asset_ids"][0]
    deps = service.conn.execute(
        "SELECT * FROM asset_dependencies WHERE asset_id=?",
        (asset_id,)).fetchall()
    kinds = {d["depends_on_kind"]: d for d in deps}
    assert "CHARACTER_VERSION" in kinds
    assert kinds["CHARACTER_VERSION"]["depends_on_ref"] == \
        v1["character_version_id"]
    assert "ASSET" in kinds
    assert kinds["ASSET"]["depends_on_asset_id"] == ref["asset_id"]
    # the used character version froze (DATA_MODEL §3.7) and the output
    # asset is UNVERIFIED - never CLEARED without evidence
    assert characters.get_version(
        v1["character_version_id"])["status"] == "FROZEN"
    out_asset = service.assets.get(asset_id)
    assert out_asset["license_metadata"]["note"].startswith(
        "generated via MOCK lane")
    assert service.rights.status_for("ASSET", asset_id)["rights_status"] == \
        "UNVERIFIED"


def test_imported_media_provenance_and_rights(service, pipeline_job):
    repos = service.repos
    req = repos.create(pipeline_job["job_id"], provider_id="flow",
                       operation="generate_image", prompt="alley b-roll")
    service.validate(req["request_id"])
    done = service.complete_import(
        req["request_id"], data=b"imported", file_name="alley.png",
        license_metadata={"license_ref": "stock license #12345",
                          "source_attribution": "purchased stock clip"})
    asset = service.assets.get(done["output_asset_ids"][0])
    assert asset["license_metadata"]["license_ref"] == "stock license #12345"
    assert service.rights.status_for("ASSET", asset["asset_id"])[
        "rights_status"] == "UNVERIFIED"  # pending human evaluation
    # an owner evaluation with evidence can clear it afterwards
    rights = RightsRepo(service.conn)
    rights.assert_status(subject_type="ASSET", subject_id=asset["asset_id"],
                         rights_status="CONDITIONALLY_CLEARED",
                         conditions="attribution required in description")
    assert service.rights.status_for("ASSET", asset["asset_id"])[
        "rights_status"] == "CONDITIONALLY_CLEARED"
