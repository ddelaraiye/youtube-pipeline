"""M3 acceptance §12.3/§12.4: reference registration (registered assets,
never untracked files), approval and supersession preserving originals."""
from __future__ import annotations

import pytest

from avp import errors
from avp.creative.characters import CharacterRegistry
from avp.creative.references import ReferenceManager
from avp.storage import StorageBackend


@pytest.fixture
def references(conn, settings):
    return ReferenceManager(conn, StorageBackend(settings.storage_root))


@pytest.fixture
def character(conn):
    return CharacterRegistry(conn).create(name="Kira Vale",
                                          description="courier protagonist")


def test_reference_is_a_registered_asset_with_checksum(references, character):
    ref = references.register(
        data=b"turnaround-sheet-bytes", file_name="kira_turnaround.png",
        reference_category="CHARACTER_TURNAROUND",
        character_id=character["character_id"],
        source_type="system_generated")
    assert ref["reference_id"].startswith("refa_")
    assert ref["reference_category"] == "CHARACTER_TURNAROUND"
    assert ref["version"] == 1
    assert ref["sha256"] is not None
    assert ref["asset_id"].startswith("asset_")
    assert ref["storage_uri"].startswith("file://registry/")
    # rights default to UNVERIFIED - never assume cleared
    assert ref["rights"]["rights_status"] == "UNVERIFIED"


def test_reference_versions_increment_per_association(references, character):
    cid = character["character_id"]
    r1 = references.register(data=b"a", file_name="a.png",
                             reference_category="CHARACTER_REFERENCE",
                             character_id=cid, source_type="system_generated")
    r2 = references.register(data=b"b", file_name="b.png",
                             reference_category="EXPRESSION_REFERENCE",
                             character_id=cid, source_type="system_generated")
    r3 = references.register(data=b"c", file_name="c.png",
                             reference_category="CHARACTER_REFERENCE",
                             character_id=cid, source_type="system_generated")
    assert (r1["version"], r2["version"], r3["version"]) == (1, 1, 2)


def test_reference_categories_require_association(references):
    with pytest.raises(errors.InvalidStateValueError):
        references.register(data=b"x", file_name="x.png",
                            reference_category="CHARACTER_REFERENCE",
                            source_type="system_generated")
    with pytest.raises(errors.InvalidStateValueError):
        references.register(data=b"x", file_name="x.png",
                            reference_category="ENVIRONMENT_REFERENCE",
                            character_id=None, source_type="system_generated")


def test_environment_references_scope_by_label(references):
    r = references.register(data=b"alley-bytes", file_name="alley.png",
                            reference_category="ENVIRONMENT_REFERENCE",
                            environment_label="Night market alley",
                            source_type="system_generated")
    assert r["environment_label"] == "Night market alley"
    assert r["character_id"] is None
    same = references.register(data=b"alley2", file_name="alley2.png",
                               reference_category="ENVIRONMENT_REFERENCE",
                               environment_label="Night market alley",
                               source_type="system_generated")
    assert same["version"] == 2
    # a different label scopes independently
    other = references.register(data=b"harbor", file_name="harbor.png",
                                reference_category="ENVIRONMENT_REFERENCE",
                                environment_label="Harbor district",
                                source_type="system_generated")
    assert other["version"] == 1


def test_imported_reference_requires_license_before_validated(
        references, character):
    ref = references.register(
        data=b"imported-face", file_name="face.png",
        reference_category="CHARACTER_REFERENCE",
        character_id=character["character_id"], source_type="external_import")
    # DATA_MODEL §9 (unchanged): imported assets need license metadata
    with pytest.raises(errors.LicenseMetadataRequired):
        references.set_approval(ref["reference_id"], "VALIDATED")
    ok = references.set_approval(
        ref["reference_id"], "VALIDATED",
        license_metadata={"license_ref": "owner-created",
                          "source_attribution": "original artwork"})
    assert ok["asset_approval_status"] == "VALIDATED"


def test_supersession_preserves_originals(references, character):
    cid = character["character_id"]
    r1 = references.register(data=b"v1-face", file_name="face_v1.png",
                             reference_category="CHARACTER_REFERENCE",
                             character_id=cid, source_type="system_generated")
    r2 = references.supersede(r1["reference_id"], data=b"v2-face",
                              file_name="face_v2.png",
                              source_type="system_generated")
    assert r2["version"] == 2 and r2["sha256"] != r1["sha256"]
    # original preserved and linked, never overwritten
    old = references.get(r1["reference_id"])
    assert old["superseded_by"] == r2["reference_id"]
    assert old["sha256"] is not None  # original bytes still registered
    # double supersession of the same reference refused
    with pytest.raises(errors.InvalidStateValueError):
        references.supersede(r1["reference_id"], data=b"v3")
    # superseded references are hidden by default and unusable as inputs
    active = references.list(character_id=cid)
    assert [r["reference_id"] for r in active] == [r2["reference_id"]]
    all_refs = references.list(character_id=cid, include_superseded=True)
    assert len(all_refs) == 2
