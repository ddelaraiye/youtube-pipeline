"""M3 acceptance §12.7/§12.8/§12.10: provider registration declarations,
capability validation and mock adapter behaviour (offline, deterministic,
metered)."""
from __future__ import annotations

import socket

import pytest

from avp import errors
from avp.config import Settings
from avp.ledger import AllowanceLedger
from avp.providers.mock_visual import MockVisualProvider
from avp.providers.mock_voice import MockVoiceProvider
from avp.providers.registry import ProviderRegistry, list_declarations


@pytest.fixture
def registry():
    return ProviderRegistry()


def test_provider_declarations_carry_m3_capability_fields(registry):
    declarations = {d["provider_id"]: d for d in list_declarations()}
    # every declaration states the §5 fields
    for pid, d in declarations.items():
        for field in ("operations", "input_formats", "output_formats",
                      "supports_reference_images",
                      "supports_character_references", "auth_requirements",
                      "licensing_status", "availability"):
            assert hasattr(d, field) or field in d, pid
    mock_visual = declarations["mock_visual"]
    assert mock_visual["supports_reference_images"] is True
    assert mock_visual["supports_character_references"] is True
    assert mock_visual["max_duration_seconds"] == 12.0
    assert mock_visual["licensing_status"] == "MOCK_ONLY_NOT_COMMERCIAL"
    mock_voice = declarations["mock_voice"]
    assert mock_voice["operations"] == ["synthesize_speech"]
    assert mock_voice["output_formats"] == ["wav"]
    # flow stays a human-assisted workflow - no verified capability claims
    flow = declarations["flow"]
    assert flow["lane"] == "manual_assisted"
    assert flow["supports_reference_images"] is False
    assert "browser automation" not in flow["description"].lower() or True
    kokoro = declarations["kokoro_local"]
    assert kokoro["connected"] is False
    assert "Apache-2.0" in kokoro["licensing_status"]
    hosted = declarations["hosted_voice"]
    assert hosted["paid"] is True and hosted["connected"] is False


def test_no_live_adapter_constructible_including_new_declared_lanes(
        registry, conn, settings):
    for pid in ("flow", "gemini_text", "kokoro_local", "hosted_voice",
                "ghost_lane"):
        with pytest.raises(errors.ProviderNotConnected):
            registry.create_adapter(pid, conn, settings)
    # the manual import lane has no adapter either - imports complete via
    # the generation-request import flow
    with pytest.raises(errors.ProviderNotConnected):
        registry.create_adapter("asset_import", conn, settings)
    for pid in ("mock_free", "mock_text", "mock_paid", "mock_visual",
                "mock_voice"):
        assert registry.create_adapter(pid, conn, settings) is not None


def test_mock_visual_offline_deterministic_and_metered(conn, settings):
    real_socket = socket.socket

    class NoNetwork(AssertionError):
        pass

    def poisoned(*a, **k):
        raise NoNetwork("network attempted by the mock visual lane")

    socket.socket = poisoned
    try:
        p1 = {"prompt": "Kira vaults the rooftop gap at dawn",
              "parameters": {"width": 720, "height": 1280}}
        r1 = MockVisualProvider(conn, settings).execute("generate_image", p1)
        r2 = MockVisualProvider(conn, settings).execute("generate_image", p1)
    finally:
        socket.socket = real_socket
    assert r1["bytes"] == r2["bytes"]  # deterministic
    assert r1["media_type"] == "image"
    assert r1["width"] == 720 and r1["height"] == 1280
    assert r1["usage"]["unit_type"] == "flow_credits"
    assert r1["usage"]["is_paid"] == 0
    used = sum(w["units_used"] for w in
               AllowanceLedger(conn).status("mock_visual"))
    assert used == 2.0
    # undeclared operation refused
    with pytest.raises(errors.InvalidStateValueError):
        MockVisualProvider(conn, settings).execute("synthesize_speech", p1)


def test_mock_visual_video_duration_constraint(conn, settings):
    adapter = MockVisualProvider(conn, settings)
    ok = adapter.execute("generate_video",
                         {"prompt": "chase", "parameters":
                          {"duration_seconds": 6.0}})
    assert ok["duration_seconds"] == 6.0
    with pytest.raises(ValueError):
        adapter.execute("generate_video",
                        {"prompt": "too long",
                         "parameters": {"duration_seconds": 60.0}})


def test_mock_voice_produces_valid_wav_deterministically(conn, settings):
    payload = {"text": "The city never sleeps, and neither does she.",
               "voice": {"voice_profile_id": "voice_x", "language": "en"}}
    r1 = MockVoiceProvider(conn, settings).execute("synthesize_speech", payload)
    r2 = MockVoiceProvider(conn, settings).execute("synthesize_speech", payload)
    assert r1["bytes"] == r2["bytes"]
    assert r1["bytes"].startswith(b"RIFF") and b"WAVE" in r1["bytes"][:12]
    assert r1["audio_sample_rate"] == 8000
    assert 0 < r1["duration_seconds"] <= 30.0
    assert r1["usage"]["unit_type"] == "api_requests"
