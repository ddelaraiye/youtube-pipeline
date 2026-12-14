"""M2 acceptance: provider capability registry, mock text adapter (no live
calls possible), and route-vs-capability validation.

The roadmap live-call rule is asserted structurally:
- the registry contains NO live adapter for any lane,
- declared-but-unconnected lanes cannot be constructed (ProviderNotConnected
  before any I/O),
- the mock text adapter runs with sockets patched out,
- the paid structural gate (M1) still applies to every adapter.
"""
from __future__ import annotations

import socket

import pytest

from avp import errors
from avp.content.routes import RouteRegistry, load_route_definitions
from avp.providers.base import Capability, ProviderAdapter
from avp.providers.mock_text import MockTextProvider
from avp.providers.registry import REGISTRY, ProviderRegistry, list_declarations

PAYLOAD = {
    "job": {"job_id": "job_x", "title": "Rooftop chase", "idea": {
        "idea_id": "idea_x", "title": "Rooftop chase at dawn",
        "description": "A courier is chased across rooftops.",
        "intended_audience": "action fans", "language": "en",
        "target_duration_seconds": 60}},
    "profile": {
        "duration_constraints": {"min_seconds": 30, "target_seconds": 60,
                                 "max_seconds": 120},
        "narrative_structure": [{"beat": "hook", "weight": 1},
                                {"beat": "climax", "weight": 2}],
        "scene_composition": {"requires_characters": True,
                              "characters_allowed": True,
                              "requires_dialogue": False,
                              "dialogue_allowed": True},
        "visual_requirements": {"style": "cinematic", "motion": "dynamic"},
        "audio_requirements": {"music": "tension"},
    },
}


# ---------------------------------------------------------------------------
# provider capability registry
# ---------------------------------------------------------------------------
def test_registry_declares_mock_and_deferred_lanes():
    declarations = {d["provider_id"]: d for d in list_declarations()}
    assert {"mock_free", "mock_paid", "mock_text", "flow",
            "gemini_text"} <= set(declarations)
    for pid in ("mock_free", "mock_text"):
        assert declarations[pid]["connected"] is True
        assert declarations[pid]["lane"] == "mock"
    # declared but NOT connected - and never silently connected
    for pid in ("flow", "gemini_text"):
        assert declarations[pid]["connected"] is False
    assert declarations["mock_paid"]["paid"] is True


def test_no_live_adapter_can_be_constructed(conn, settings):
    registry = ProviderRegistry()
    for pid in ("flow", "gemini_text"):
        with pytest.raises(errors.ProviderNotConnected):
            registry.create_adapter(pid, conn, settings)
    with pytest.raises(errors.ProviderNotConnected):
        registry.create_adapter("ghost", conn, settings)
    # connected lanes are exactly the mocks
    for pid in ("mock_free", "mock_text", "mock_paid"):
        adapter = registry.create_adapter(pid, conn, settings)
        assert isinstance(adapter, ProviderAdapter)


def test_mock_text_adapter_is_offline_deterministic_and_metered(conn, settings):
    # structural offline proof: any socket creation aborts the test
    real_socket = socket.socket

    class NoNetwork(AssertionError):
        pass

    def poisoned(*a, **k):
        raise NoNetwork("network attempted while paid_ops_enabled=false")

    socket.socket = poisoned
    try:
        a1 = MockTextProvider(conn, settings, job_id=None)
        r1 = a1.execute("generate_script", PAYLOAD)
        r2 = MockTextProvider(conn, settings, job_id=None) \
            .execute("generate_script", PAYLOAD)
    finally:
        socket.socket = real_socket
    s1, s2 = r1["script"], r2["script"]
    assert s1 == s2  # deterministic structured output
    for key in ("title", "premise", "opening_hook", "narrative_beats",
                "scenes", "ending", "estimated_duration_seconds"):
        assert key in s1
    assert s1["title"] == "Rooftop chase at dawn"
    assert r1["usage"]["units"] == 1.0
    assert r1["usage"]["unit_type"] == "api_requests"
    assert r1["usage"]["is_paid"] == 0
    # metered through the allowance ledger (1 request per generation)
    windows = [w for w in __import__("avp.ledger", fromlist=["AllowanceLedger"])
               .AllowanceLedger(conn).status("mock_text")]
    used = sum(w["units_used"] for w in windows)
    assert used == 2.0


def test_mock_text_adapter_declares_only_generate_script(conn, settings):
    adapter = MockTextProvider(conn, settings)
    with pytest.raises(errors.InvalidStateValueError):
        adapter.execute("generate_image", PAYLOAD)


def test_paid_lane_still_structurally_blocked(conn, settings):
    """M1's structural guarantee must survive M2: the paid mock lane is
    refused before any I/O while paid_ops_enabled=false."""
    from avp.providers.mock import MockPaidProvider
    adapter = MockPaidProvider(conn, settings, job_id=None)
    adapter.ensure_paid_window()
    with pytest.raises(errors.PaidOperationsDisabled):
        adapter.execute("generate_image", {"x": 1})


# ---------------------------------------------------------------------------
# route registry vs capability declarations
# ---------------------------------------------------------------------------
def test_route_definitions_load_and_cover_directive():
    defs = load_route_definitions()
    assert set(defs) == {"flow_assisted", "provider_api", "imported_media",
                         "procedural", "deferred"}
    assert defs["flow_assisted"]["provider_id"] == "flow"
    assert defs["flow_assisted"]["execution"] == "manual_assisted_import"
    assert defs["deferred"]["execution"] == "deferred"
    # no unofficial browser automation exists as a route
    assert "browser_automation" not in defs


def test_flow_assisted_default_is_valid_declared_not_connected():
    registry = RouteRegistry(providers=ProviderRegistry())
    assignment = registry.validate_assignment("flow_assisted", {})
    assert assignment["provider_id"] == "flow"
    assert assignment["provider_connected"] is False  # does NOT imply connection
    assert assignment["execution"] == "manual_assisted_import"
    # valid assignment, but the lane itself never blocks readiness (manual lane)
    assert registry.production_blockers(assignment) == []


def test_provider_api_against_capability_declarations():
    registry = RouteRegistry(providers=ProviderRegistry())
    ok = registry.validate_assignment(
        "provider_api", {"provider_id": "mock_free", "operation": "generate_image"})
    assert ok["provider_connected"] is True
    with pytest.raises(errors.InvalidStateValueError):
        registry.validate_assignment("provider_api", {})  # no provider named
    with pytest.raises(errors.InvalidStateValueError):
        registry.validate_assignment(
            "provider_api", {"provider_id": "ghost", "operation": "generate_video"})
    with pytest.raises(errors.InvalidStateValueError):
        registry.validate_assignment(
            "provider_api", {"provider_id": "flow", "operation": "synthesize_speech"})


def test_procedural_requires_spec_and_deferred_blocks():
    registry = RouteRegistry(providers=ProviderRegistry())
    with pytest.raises(errors.InvalidStateValueError):
        registry.validate_assignment("procedural", {})
    ok = registry.validate_assignment("procedural",
                                      {"procedural_spec": "build text cards"})
    assert registry.production_blockers(ok) == []
    deferred = registry.validate_assignment("deferred", {})
    blockers = registry.production_blockers(deferred)
    assert [b["code"] for b in blockers] == ["SHOT_ROUTE_DEFERRED"]
