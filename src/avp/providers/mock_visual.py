"""M3 visual-generation provider adapter (mock lane).

Directive §5: visual generation must accommodate the Flow-assisted human
workflow, official APIs, external imports and procedural/manual assets - the
AUTOMATED lane represented here is the MOCK: deterministic, offline bytes so
the whole generation-request lifecycle can be executed and tested without
any network, account or paid dependency.

- performs NO network I/O and imports NO provider SDK,
- is deterministic (same payload -> same bytes),
- consumes 1 flow_credit per call on its own DAY window through the same
  allowance pre-flight as every other lane,
- declares reference-image AND character-reference support because the mock
  genuinely incorporates the reference checksums into its deterministic
  output fingerprint (a capability we can honestly advertise).
"""
from __future__ import annotations

import hashlib
import json

from avp.config import Settings
from avp.providers.base import Capability, ProviderAdapter

MOCK_VISUAL_DAILY_CREDITS = 50
MAX_DURATION_SECONDS = 12.0


def _visual_bytes(media_type: str, payload: dict) -> dict:
    basis = json.dumps({"media": media_type, "payload": payload},
                       sort_keys=True, ensure_ascii=False).encode()
    digest = hashlib.sha256(basis).hexdigest()
    params = payload.get("parameters") or {}
    width, height = params.get("width", 720), params.get("height", 1280)
    duration = params.get("duration_seconds")
    out = {
        "media_type": media_type,
        "content_sha256": digest,
        "width": width,
        "height": height,
    }
    if media_type == "image":
        out["bytes"] = b"mock-image:" + digest[:32].encode()
        out["artifact_ref"] = f"mock://mock_visual/image/{digest[:16]}"
    else:
        seconds = float(duration if duration is not None else 6.0)
        if seconds <= 0 or seconds > MAX_DURATION_SECONDS:
            raise ValueError(
                f"video duration {seconds}s outside the declared constraint"
                f" (0, {MAX_DURATION_SECONDS}]s")
        out["bytes"] = b"mock-video:" + digest[:32].encode() * 8
        out["duration_seconds"] = seconds
        out["frame_rate"] = float(params.get("fps", 30))
        out["artifact_ref"] = f"mock://mock_visual/video/{digest[:16]}"
    return out


class MockVisualProvider(ProviderAdapter):
    """Deterministic image/video generation, mock lane (free, offline)."""

    def __init__(self, conn, settings: Settings, job_id: str | None = None):
        super().__init__(
            conn, settings,
            Capability(provider_id="mock_visual", model_id="mock-image-1",
                       operations={"generate_image", "generate_video"},
                       deterministic=True, paid=False,
                       allowance_units_per_call=1.0),
            job_id=job_id,
        )
        self.allowance_window = self.ledger.ensure_window(
            "mock_visual", "RECURRING_ALLOWANCE", "DAY",
            MOCK_VISUAL_DAILY_CREDITS, "flow_credits")

    def _call(self, operation: str, payload: dict) -> dict:
        if operation == "generate_image":
            return _visual_bytes("image", payload)
        if operation == "generate_video":
            return _visual_bytes("video", payload)
        from avp import errors
        raise errors.InvalidStateValueError(
            f"mock_visual declares only 'generate_image' and 'generate_video';"
            f" got {operation!r}")
