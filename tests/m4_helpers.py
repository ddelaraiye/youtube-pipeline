"""Shared M4 helpers: a pipeline job seeded with REAL registered media
(directive §13: small generated fixtures instead of large files)."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from media_fixtures import make_png, make_wav  # noqa: E402

from avp.content.breakdown import SceneBreakdownRepo  # noqa: E402
from avp.repos import AssetsRepo  # noqa: E402
from avp.storage import StorageBackend  # noqa: E402


def seed_visuals(conn, storage: StorageBackend, job: dict, *,
                 width: int = 320, height: int = 180) -> dict:
    """Register a real PNG per scene and attach it as SCENE_IMAGE so the
    timeline builder resolves every shot to a live visual source."""
    assets = AssetsRepo(conn, storage)
    breakdown = SceneBreakdownRepo(conn, storage)
    by_scene = {}
    for scene in job["breakdown"]["scenes"]:
        png = make_png(width, height, rgb=(60 + 30 * scene["sequence"], 90, 160),
                       variant=scene["sequence"])
        asset = assets.register(
            asset_type="IMAGE", job_id=job["job_id"],
            file_name=f"scene_{scene['sequence']}.png", data=png,
            mime_type="image/png", source_type="system_generated",
            width=width, height=height,
            license_metadata={"source_attribution":
                              "locally generated fixture (test)"},
        )
        breakdown.add_reference(
            job["job_id"], reference_kind="SCENE_IMAGE",
            scene_id=scene["scene_id"], asset_id=asset["asset_id"],
            label=f"scene {scene['sequence']} visual")
        by_scene[scene["scene_id"]] = asset
    return by_scene


def register_audio(conn, storage, job: dict, *, seconds: float = 1.0,
                   freq: int = 440, asset_type: str = "AUDIO") -> dict:
    assets = AssetsRepo(conn, storage)
    wav = make_wav(seconds, freq=freq)
    return assets.register(
        asset_type=asset_type, job_id=job["job_id"], file_name="tone.wav",
        data=wav, mime_type="audio/wav", source_type="system_generated",
        duration_seconds=seconds,
        license_metadata={"source_attribution": "locally generated fixture"},
    )
