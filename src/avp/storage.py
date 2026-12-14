"""Local StorageBackend (ARCHITECTURE §3/§6.1 item 3, blueprint §10.4).

Media lives on the local filesystem behind this abstraction, in a job-scoped
directory tree:

    {storage_root}/
      jobs/{job_id}/assets/{asset_type}/{asset_id}_{file_name}
      jobs/{job_id}/scripts/  manifests/  renders/
      registry/{asset_type}/          # job-independent shared assets
      tmp/

Originals are preserved: there is no delete/overwrite path - a replacement
is a new asset row linked via superseded_by (DATA_MODEL §9). storage_uri is
recorded as file://<path-relative-to-root> so the tree stays portable.
"""
from __future__ import annotations

import hashlib
import re
from pathlib import Path

from avp import errors
from avp.db import utc_now_iso

_ASSET_TYPES = {
    "IMAGE", "VIDEO", "AUDIO", "MUSIC", "SOUND_EFFECT", "SUBTITLE",
    "GRAPHIC", "THUMBNAIL", "REFERENCE_IMAGE", "OTHER",
}
SOURCE_TYPES = {"flow_manual", "api_automated", "external_import", "system_generated"}
KINDS = {"assets", "scripts", "manifests", "renders", "timelines"}

_UNSAFE = re.compile(r"[^A-Za-z0-9._-]+")


def safe_file_name(name: str) -> str:
    cleaned = _UNSAFE.sub("_", Path(name).name).strip("._")
    return cleaned or "unnamed"


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class StorageBackend:
    def __init__(self, root: str | Path):
        self.root = Path(root)
        self.ensure_layout()

    def ensure_layout(self) -> None:
        for sub in ("jobs", "registry", "tmp"):
            (self.root / sub).mkdir(parents=True, exist_ok=True)

    # -- path construction -------------------------------------------------
    def job_dir(self, job_id: str, kind: str = "assets") -> Path:
        if kind not in KINDS:
            raise errors.InvalidStateValueError(f"unknown storage kind {kind!r}")
        return self.root / "jobs" / job_id / kind

    def asset_path(self, job_id: str | None, asset_type: str, asset_id: str,
                   file_name: str) -> Path:
        if asset_type not in _ASSET_TYPES:
            raise errors.InvalidStateValueError(
                f"asset_type must be one of {sorted(_ASSET_TYPES)}",
                allowed=sorted(_ASSET_TYPES),
            )
        fname = f"{asset_id}_{safe_file_name(file_name)}"
        if job_id:
            return self.job_dir(job_id, "assets") / asset_type.lower() / fname
        return self.root / "registry" / asset_type.lower() / fname

    def tmp_path(self, job_id: str, file_name: str) -> Path:
        return self.root / "tmp" / f"{job_id}_{safe_file_name(file_name)}"

    # -- io ----------------------------------------------------------------
    def put_bytes(self, path: Path, data: bytes) -> dict:
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.exists():  # originals are never overwritten
            raise errors.AlreadyExistsError(
                f"refusing to overwrite existing object {path.name}"
            )
        path.write_bytes(data)
        rel = path.relative_to(self.root).as_posix()
        return {
            "storage_uri": f"file://{rel}",
            "file_size": len(data),
            "sha256": sha256_bytes(data),
            "written_at": utc_now_iso(),
        }

    def put_text(self, path: Path, text: str) -> dict:
        return self.put_bytes(path, text.encode("utf-8"))

    def read_bytes(self, storage_uri: str) -> bytes:
        rel = storage_uri.removeprefix("file://")
        path = (self.root / rel).resolve()
        root = self.root.resolve()
        if root not in path.parents:
            raise errors.NotFoundError(f"storage_uri outside storage root: {storage_uri}")
        if not path.is_file():
            raise errors.NotFoundError(f"no object at {storage_uri}")
        return path.read_bytes()

    def exists(self, storage_uri: str) -> bool:
        try:
            self.read_bytes(storage_uri)
            return True
        except errors.NotFoundError:
            return False

    def local_path(self, storage_uri: str) -> Path:
        """Resolve a storage_uri to a filesystem path (read-only access for
        external tools such as ffprobe/ffmpeg). Path-safety rules identical
        to read_bytes; renders read originals, never modify them."""
        rel = storage_uri.removeprefix("file://")
        path = (self.root / rel).resolve()
        root = self.root.resolve()
        if root not in path.parents and path != root:
            raise errors.NotFoundError(f"storage_uri outside storage root: {storage_uri}")
        return path
