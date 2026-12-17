"""M1 acceptance: assets register and store locally; checksums, versions,
supersession (originals never overwritten), license-metadata rule."""
from __future__ import annotations

import pytest

from avp import errors
from avp.repos import AssetsRepo
from avp.storage import sha256_bytes

PNG_BYTES = b"\x89PNG\r\n\x1a\nfake-image-data"
PNG_SHA = sha256_bytes(PNG_BYTES)


def _repo(conn, settings) -> AssetsRepo:
    from avp.storage import StorageBackend
    return AssetsRepo(conn, StorageBackend(settings.storage_root))


def test_register_asset_stores_file_with_checksum(conn, settings, job_id):
    repo = _repo(conn, settings)
    asset = repo.register(asset_type="IMAGE", file_name="keyframe 01.png",
                          data=PNG_BYTES, job_id=job_id,
                          source_type="system_generated", provider_id="mock_free",
                          model_id="mock-model-1", generation_prompt="a keyframe")
    assert asset["sha256"] == PNG_SHA
    assert asset["approval_status"] == "GENERATED"
    # job-scoped directory tree: jobs/{job_id}/assets/image/...
    expected_prefix = settings.storage_root.resolve() / "jobs" / job_id / "assets" / "image"
    actual = settings.storage_root / asset["storage_uri"].removeprefix("file://")
    assert expected_prefix in actual.resolve().parents
    assert actual.read_bytes() == PNG_BYTES
    assert asset["file_size"] == len(PNG_BYTES)
    assert asset["file_name"] == "keyframe_01.png"  # sanitized


def test_imported_asset_requires_license_metadata_before_validated(conn, settings, job_id):
    repo = _repo(conn, settings)
    asset = repo.register(asset_type="IMAGE", file_name="ref.png", data=PNG_BYTES,
                          job_id=job_id, source_type="external_import")
    assert asset["approval_status"] == "IMPORTED"
    with pytest.raises(errors.LicenseMetadataRequired):
        repo.set_approval_status(asset["asset_id"], "VALIDATED")
    ok = repo.set_approval_status(asset["asset_id"], "VALIDATED",
                                  license_metadata={"license": "CC0", "source_url": "https://example"})
    assert ok["approval_status"] == "VALIDATED"
    stored = repo.get(asset["asset_id"])
    assert stored["license_metadata"]["license"] == "CC0"


def test_approval_flow_rejects_invalid_step(conn, settings, job_id):
    repo = _repo(conn, settings)
    asset = repo.register(asset_type="AUDIO", file_name="narration.wav",
                          data=b"RIFFfake", job_id=job_id, source_type="system_generated")
    with pytest.raises(errors.InvalidTransitionError):
        repo.set_approval_status(asset["asset_id"], "APPROVED")  # GENERATED -> APPROVED


def test_supersede_preserves_original(conn, settings, job_id):
    repo = _repo(conn, settings)
    old = repo.register(asset_type="IMAGE", file_name="v1.png", data=b"original-bytes",
                        job_id=job_id, source_type="system_generated")
    new = repo.supersede(old["asset_id"], data=b"replacement-bytes", file_name="v2.png")
    assert new["asset_id"] != old["asset_id"]
    old_after = repo.get(old["asset_id"])
    assert old_after["approval_status"] == "SUPERSEDED"
    assert old_after["superseded_by"] == new["asset_id"]
    # originals preserved byte-for-byte; no overwrite
    old_path = settings.storage_root / old["storage_uri"].removeprefix("file://")
    assert old_path.read_bytes() == b"original-bytes"
    assert repo.get(new["asset_id"])["sha256"] == sha256_bytes(b"replacement-bytes")
    with pytest.raises(errors.InvalidStateValueError):
        repo.supersede(old["asset_id"], data=b"x")  # already superseded


def test_registry_asset_without_job(conn, settings):
    repo = _repo(conn, settings)
    asset = repo.register(asset_type="GRAPHIC", file_name="shared.png",
                          data=PNG_BYTES, job_id=None)
    actual = settings.storage_root / asset["storage_uri"].removeprefix("file://")
    assert "registry" in actual.parts and asset["job_id"] is None


def test_dependency_graph_rows(conn, settings, job_id):
    repo = _repo(conn, settings)
    base = repo.register(asset_type="IMAGE", file_name="ref.png", data=b"ref",
                         job_id=job_id)
    derived = repo.register(asset_type="VIDEO", file_name="clip.mp4", data=b"vid",
                            job_id=job_id)
    dep = repo.add_dependency(derived["asset_id"], depends_on_asset_id=base["asset_id"],
                              component="reference_image")
    assert dep["depends_on_asset_id"] == base["asset_id"]


def test_asset_file_endpoint_serves_stored_bytes(client, job_id):
    """Studio P2: registered media must be inspectable/playable in the
    browser through a read-only file view over the same StorageBackend."""
    payload = b"\x89PNG\r\n\x1a\nstudio-preview-bytes"
    upload = client.post(f"/jobs/{job_id}/assets", files={
        "file": ("still_frame.png", payload, "image/png")},
        data={"asset_type": "IMAGE", "source_type": "system_generated",
              "mime_type": "image/png"})
    assert upload.status_code == 201
    asset = upload.json()
    assert asset["mime_type"] == "image/png"

    served = client.get(f"/assets/{asset['asset_id']}/file")
    assert served.status_code == 200
    assert served.content == payload
    assert served.headers["content-type"].startswith("image/png")

    unknown = client.get("/assets/asset_missing/file")
    assert unknown.status_code == 404
