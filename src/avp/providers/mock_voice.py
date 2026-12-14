"""M3 voice-synthesis provider adapter (mock lane).

Stands in for the local Kokoro voice candidate (M4 target) exactly at the
interface level (voice profile + text -> audio bytes). It:

- performs NO network I/O and imports NO provider SDK,
- is deterministic (same text + voice config -> same WAV bytes),
- generates a valid RIFF/WAVE container (8 kHz mono 16-bit PCM, sine tone
  seeded by the content hash) so downstream audio tooling sees real audio,
- consumes 1 api_request per call on its own DAY window.
"""
from __future__ import annotations

import hashlib
import json
import math
import struct

from avp.config import Settings
from avp.providers.base import Capability, ProviderAdapter

MOCK_VOICE_DAILY_REQUESTS = 500
SAMPLE_RATE = 8000
MAX_DURATION_SECONDS = 30.0


def _wav_bytes(payload: dict) -> dict:
    text = str(payload.get("text") or "")
    voice = payload.get("voice") or {}
    basis = json.dumps({"text": text, "voice": voice},
                       sort_keys=True, ensure_ascii=False).encode()
    digest = hashlib.sha256(basis).hexdigest()
    duration = min(max(len(text) * 0.06, 0.5), MAX_DURATION_SECONDS)
    n_samples = int(duration * SAMPLE_RATE)
    freq = 180 + int(digest[:4], 16) % 220  # deterministic pitch 180-399 Hz
    amp = 12000
    frames = bytearray()
    for i in range(n_samples):
        value = int(amp * math.sin(2 * math.pi * freq * i / SAMPLE_RATE))
        frames += struct.pack("<h", value)
    header = b"RIFF" + struct.pack("<I", 36 + len(frames)) + b"WAVE"
    header += b"fmt " + struct.pack("<IHHIIHH", 16, 1, 1, SAMPLE_RATE,
                                    SAMPLE_RATE * 2, 2, 16)
    header += b"data" + struct.pack("<I", len(frames))
    wav = header + bytes(frames)
    return {
        "media_type": "audio",
        "bytes": wav,
        "content_sha256": hashlib.sha256(wav).hexdigest(),
        "duration_seconds": round(duration, 2),
        "audio_sample_rate": SAMPLE_RATE,
        "artifact_ref": f"mock://mock_voice/speech/{digest[:16]}",
    }


class MockVoiceProvider(ProviderAdapter):
    """Deterministic speech synthesis, mock lane (free, offline)."""

    def __init__(self, conn, settings: Settings, job_id: str | None = None):
        super().__init__(
            conn, settings,
            Capability(provider_id="mock_voice", model_id="mock-kokoro-82m",
                       operations={"synthesize_speech"},
                       deterministic=True, paid=False,
                       allowance_units_per_call=1.0),
            job_id=job_id,
        )
        self.allowance_window = self.ledger.ensure_window(
            "mock_voice", "RECURRING_ALLOWANCE", "DAY",
            MOCK_VOICE_DAILY_REQUESTS, "api_requests")

    def _call(self, operation: str, payload: dict) -> dict:
        if operation != "synthesize_speech":
            from avp import errors
            raise errors.InvalidStateValueError(
                f"mock_voice declares only 'synthesize_speech';"
                f" got {operation!r}")
        return _wav_bytes(payload)
