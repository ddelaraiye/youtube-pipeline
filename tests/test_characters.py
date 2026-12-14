"""M3 acceptance §12.1/§12.2/§12.6/§12.16: character creation/retrieval,
versioning, freeze rule, scene/shot associations and historical-version
preservation."""
from __future__ import annotations

import pytest

from avp import errors
from avp.creative.characters import CharacterRegistry
from avp.creative.references import ReferenceManager
from avp.storage import StorageBackend


VISUAL = {
    "appearance": "late-20s courier, athletic build, short black hair,"
                  " small scar over the left eyebrow",
    "body_proportions": "lean, 178cm, long limbs",
    "facial_characteristics": "sharp jaw, dark eyes, wind-chapped cheeks",
    "hair_and_features": "black undercut, silver stud in left ear",
    "clothing_and_accessories": "charcoal hoodie, orange courier bag,"
                                " fingerless gloves",
    "color_palette": {"primary": "#1c1c1e", "accent": "#ff6b35"},
    "visual_style": "cinematic live action, high-contrast grade",
}


@pytest.fixture
def registry(conn):
    return CharacterRegistry(conn)


@pytest.fixture
def references(conn, settings):
    return ReferenceManager(conn, StorageBackend(settings.storage_root))


def _reference(references, character_id, name="kira_face_v1"):
    return references.register(
        data=b"ref-bytes:" + name.encode(), file_name=f"{name}.png",
        reference_category="CHARACTER_REFERENCE", character_id=character_id,
        source_type="system_generated")


def test_character_creation_and_retrieval(registry):
    c = registry.create(
        name="Kira Vale", description="Recurring rooftop courier and the"
        " protagonist of the action-short series.",
        narrative_role="PROTAGONIST", personality="resourceful, guarded,"
        " quietly stubborn", backstory="Ex-messenger who knows every roof"
        " in the district",
        ownership={"origin": "fictional original character",
                   "likeness": "no real person likeness"})
    assert c["character_id"].startswith("char_")
    assert c["status"] == "ACTIVE"
    assert c["narrative_role"] == "PROTAGONIST"
    assert c["ownership"]["likeness"] == "no real person likeness"
    fetched = registry.get(c["character_id"])
    assert fetched["name"] == "Kira Vale"
    # required-field validation names the missing fields
    with pytest.raises(errors.InvalidStateValueError) as e:
        registry.create(name="", description="x")
    assert "name" in e.value.extra["missing"]


def test_character_versioning_creates_new_rows_not_edits(registry):
    c = registry.create(name="Kira Vale", description="courier protagonist")
    v1 = registry.create_version(c["character_id"], visual_identity=VISUAL,
                                 change_note="initial design")
    assert v1["version"] == 1 and v1["status"] == "DRAFT"
    assert v1["visual_identity"]["appearance"].startswith("late-20s")
    v2 = registry.revise(c["character_id"],
                         visual_identity={"clothing_and_accessories":
                                          "grey hoodie, same orange bag"},
                         change_note="costume update for winter shoot")
    assert v2["version"] == 2
    assert v2["source_version_id"] == v1["character_version_id"]
    # historical versions preserved byte-for-byte (§12.16)
    again_v1 = registry.get_version(v1["character_version_id"])
    assert again_v1["visual_identity"]["clothing_and_accessories"] == \
        VISUAL["clothing_and_accessories"]
    assert again_v1["status"] == v1["status"]
    # revision without a change_note is refused
    with pytest.raises(errors.InvalidStateValueError):
        registry.revise(c["character_id"], visual_identity={})


def test_freeze_rule_association_and_manifest_usage(registry, conn, settings,
                                                    pipeline_job):
    from avp.storage import StorageBackend
    c = registry.create(name="Kira Vale", description="courier protagonist")
    v1 = registry.create_version(c["character_id"], visual_identity=VISUAL,
                                 change_note="initial design")
    job_id = pipeline_job["job_id"]
    bd = pipeline_job["breakdown"]
    scene_id = bd["scenes"][0]["scene_id"]
    shot_id = bd["scenes"][0]["shots"][0]["shot_id"]
    assoc = registry.associate(v1["character_version_id"], job_id=job_id,
                               scene_id=scene_id, shot_id=shot_id,
                               role_in_scene="protagonist")
    assert assoc["association_id"].startswith("assoc_")
    # DATA_MODEL §3.7 freeze rule: referenced version becomes FROZEN
    v = registry.get_version(v1["character_version_id"])
    assert v["status"] == "FROZEN"
    # the association mirrors a CHARACTER_VERSION reference onto the M2
    # surface so manifests carry the exact version
    refs = conn.execute(
        "SELECT * FROM content_references WHERE character_version_id=?",
        (v1["character_version_id"],)).fetchall()
    assert refs and refs[0]["reference_kind"] == "CHARACTER_VERSION"
    # invalid association targets are rejected
    with pytest.raises(errors.InvalidStateValueError):
        registry.associate(v1["character_version_id"], job_id=job_id,
                           scene_id=None, shot_id=None)


def test_approve_requires_snapshotted_references_approved(registry, references):
    c = registry.create(name="Kira Vale", description="courier")
    ref = _reference(references, c["character_id"])
    # snapshot the reference, but leave the underlying asset unapproved
    v1 = registry.create_version(c["character_id"], visual_identity=VISUAL,
                                 approved_reference_ids=[ref["reference_id"]],
                                 change_note="with refs")
    with pytest.raises(errors.InvalidStateValueError):
        registry.set_version_status(v1["character_version_id"], "APPROVED")
    # approve the underlying asset through the M1 flow, then approval works
    references.set_approval(ref["reference_id"], "VALIDATED")
    approved = registry.set_version_status(v1["character_version_id"],
                                           "APPROVED")
    assert approved["status"] == "APPROVED"
    # APPROVED -> FROZEN ok; FROZEN -> APPROVED refused (freeze is final)
    frozen = registry.set_version_status(v1["character_version_id"], "FROZEN")
    assert frozen["status"] == "FROZEN"
    with pytest.raises(errors.CharacterVersionStateError):
        registry.set_version_status(v1["character_version_id"], "APPROVED")


def test_unknown_visual_identity_fields_rejected(registry):
    c = registry.create(name="Kira Vale", description="courier")
    with pytest.raises(errors.InvalidStateValueError) as e:
        registry.create_version(c["character_id"],
                                visual_identity={"wings": "feathered"},
                                change_note="bad fields")
    assert "wings" in str(e.value.detail)
    with pytest.raises(errors.InvalidStateValueError):
        registry.create_version(c["character_id"],
                                visual_identity={"appearance": ""})


def test_historical_versions_preserved_across_freeze_and_revision(
        registry, references, pipeline_job):
    c = registry.create(name="Kira Vale", description="courier")
    ref = _reference(references, c["character_id"])
    references.set_approval(ref["reference_id"], "VALIDATED")
    v1 = registry.create_version(c["character_id"], visual_identity=VISUAL,
                                 approved_reference_ids=[ref["reference_id"]],
                                 change_note="initial")
    registry.set_version_status(v1["character_version_id"], "APPROVED")
    scene_id = pipeline_job["breakdown"]["scenes"][1]["scene_id"]
    registry.associate(v1["character_version_id"],
                       job_id=pipeline_job["job_id"], scene_id=scene_id)
    v2 = registry.revise(c["character_id"],
                         visual_identity={"appearance": "older, scarred"},
                         change_note="aging for episode 2")
    assert v2["version"] == 2 and v2["status"] == "DRAFT"
    v1_after = registry.get_version(v1["character_version_id"])
    assert v1_after["status"] == "FROZEN"
    assert v1_after["visual_identity"]["appearance"].startswith("late-20s")
    assert v1_after["approved_reference_ids"] == [ref["reference_id"]]
    versions = registry.list_versions(c["character_id"])
    assert [v["version"] for v in versions] == [1, 2]
