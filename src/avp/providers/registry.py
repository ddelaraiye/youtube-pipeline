"""Provider capability registry (M2 base + M3 creative extensions).

The registry is the single place where provider LANES are declared, matching
PROVIDER_CONTRACTS capability declarations. Two states exist:

  connected=True   an adapter exists in this codebase (M3: mock providers only)
  connected=False  the lane is DECLARED (per PROVIDER_CONTRACTS) but no adapter
                   exists - no live call is possible; the lane cannot execute

There are deliberately NO live provider adapters (Gemini, Flow API, Fish
Audio, Kokoro runtime, ...) in M3: the roadmap's live-call rule keeps every
lane on mocks until the owner validates and explicitly authorizes that lane.

M3 directive §5 - every declaration now also states:
  input/output formats, reference-image support, character-reference support
  (only where VERIFIED - mock lanes only), duration/resolution constraints,
  authentication requirements, usage/allowance characteristics,
  commercial-use/licensing status and operational availability.
"Do not advertise unsupported capabilities" is honoured literally: mock
lanes declare exactly what their adapters do; declared-but-unconnected lanes
carry UNVERIFIED licensing status and no verified capability claims beyond
the declaration of intent in PROVIDER_CONTRACTS.

Flow-assisted production remains a human-assisted workflow (no programmatic
integration is verified); unofficial browser automation exists nowhere.
"""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass, field

from avp import errors
from avp.config import Settings
from avp.providers.base import Capability, ProviderAdapter
from avp.providers.mock import MockFreeProvider, MockPaidProvider
from avp.providers.mock_text import MockTextProvider
from avp.providers.mock_visual import MockVisualProvider
from avp.providers.mock_voice import MockVoiceProvider


@dataclass(frozen=True)
class ProviderDeclaration:
    provider_id: str
    model_id: str
    operations: frozenset[str]
    paid: bool
    connected: bool
    lane: str          # "mock" | "declared_not_connected" | "manual_assisted"
    description: str
    # -- M3 directive §5 capability declaration fields ------------------------
    input_formats: frozenset[str] = frozenset()
    output_formats: frozenset[str] = frozenset()
    supports_reference_images: bool = False
    supports_character_references: bool = False
    max_duration_seconds: float | None = None
    max_resolution: str | None = None
    auth_requirements: str = "none"
    allowance_units_type: str | None = None     # e.g. flow_credits/api_requests
    allowance_units_per_call: float = 0.0
    licensing_status: str = "UNVERIFIED"        # commercial-use/licensing
    availability: str = "declared_not_connected"


# Declared lanes. Mock adapters are the only connected lanes (M1-M3).
REGISTRY: dict[str, ProviderDeclaration] = {
    "mock_free": ProviderDeclaration(
        provider_id="mock_free", model_id="mock-model-1",
        operations=frozenset({"generate_text", "generate_image"}),
        paid=False, connected=True, lane="mock",
        description="Deterministic free-lane mock (M1); consumes flow_credits.",
        input_formats=frozenset({"json", "text"}),
        output_formats=frozenset({"json", "png"}),
        supports_reference_images=False,
        max_resolution="720p",
        auth_requirements="none (mock)",
        allowance_units_type="flow_credits", allowance_units_per_call=1.0,
        licensing_status="MOCK_ONLY_NOT_COMMERCIAL",
        availability="available_mock"),
    "mock_paid": ProviderDeclaration(
        provider_id="mock_paid", model_id="mock-paid-1",
        operations=frozenset({"generate_image"}),
        paid=True, connected=True, lane="mock",
        description="Paid-lane mock; executes only under an explicit owner ceremony.",
        input_formats=frozenset({"json"}),
        output_formats=frozenset({"png"}),
        max_resolution="720p",
        auth_requirements="none (mock; owner ceremony for the flag)",
        allowance_units_type="usd_cents", allowance_units_per_call=10.0,
        licensing_status="MOCK_ONLY_NOT_COMMERCIAL",
        availability="available_mock"),
    "mock_text": ProviderDeclaration(
        provider_id="mock_text", model_id="mock-gemini-flash",
        operations=frozenset({"generate_script"}),
        paid=False, connected=True, lane="mock",
        description="M2 text adapter validated on mocks; stands in for the"
                    " Gemini free-tier text lane until owner authorization.",
        input_formats=frozenset({"json"}),
        output_formats=frozenset({"json"}),
        auth_requirements="none (mock)",
        allowance_units_type="api_requests", allowance_units_per_call=1.0,
        licensing_status="MOCK_ONLY_NOT_COMMERCIAL",
        availability="available_mock"),
    # -- M3 creative lanes -----------------------------------------------------
    "mock_visual": ProviderDeclaration(
        provider_id="mock_visual", model_id="mock-image-1",
        operations=frozenset({"generate_image", "generate_video"}),
        paid=False, connected=True, lane="mock",
        description="M3 visual generation mock (image/video): deterministic,"
                    " offline, reference-image AND character-reference aware."
                    " Stands in for the officially-supported visual lane until"
                    " owner authorization.",
        input_formats=frozenset({"json", "png", "jpg"}),
        output_formats=frozenset({"png", "mp4"}),
        supports_reference_images=True,
        supports_character_references=True,
        max_duration_seconds=12.0,
        max_resolution="720p",
        auth_requirements="none (mock)",
        allowance_units_type="flow_credits", allowance_units_per_call=1.0,
        licensing_status="MOCK_ONLY_NOT_COMMERCIAL",
        availability="available_mock"),
    "mock_voice": ProviderDeclaration(
        provider_id="mock_voice", model_id="mock-kokoro-82m",
        operations=frozenset({"synthesize_speech"}),
        paid=False, connected=True, lane="mock",
        description="M3 voice mock: deterministic offline WAV synthesis,"
                    " stands in for the local Kokoro lane until the runtime"
                    " is owner-validated (M4).",
        input_formats=frozenset({"json", "text"}),
        output_formats=frozenset({"wav"}),
        max_duration_seconds=120.0,
        auth_requirements="none (mock)",
        allowance_units_type="api_requests", allowance_units_per_call=1.0,
        licensing_status="MOCK_ONLY_NOT_COMMERCIAL",
        availability="available_mock"),
    "asset_import": ProviderDeclaration(
        provider_id="asset_import", model_id="n/a",
        operations=frozenset({"import_image", "import_video",
                              "import_audio", "import_reference"}),
        paid=False, connected=True, lane="manual_assisted",
        description="Human-supplied media import lane (M3): registers"
                    " imported images/video/audio/reference material with"
                    " provenance, checksums and rights metadata. No external"
                    " call is ever made by this system.",
        input_formats=frozenset({"png", "jpg", "mp4", "wav", "mp3", "json"}),
        output_formats=frozenset({"asset"}),
        auth_requirements="none (local files + license metadata required)",
        licensing_status="DEPENDS_ON_SOURCE - license metadata required"
                         " before VALIDATED (DATA_MODEL §9)",
        availability="available_manual"),
    "flow": ProviderDeclaration(
        provider_id="flow", model_id="flow-1",
        operations=frozenset({"generate_video", "generate_image"}),
        paid=False, connected=False, lane="manual_assisted",
        description="Google Flow lane: owner-assisted manual production +"
                    " Route A import. HUMAN-ASSISTED workflow: no officially"
                    " supported programmatic integration is verified, so no"
                    " API adapter exists and none is claimed. No browser"
                    " automation in this system.",
        input_formats=frozenset({"json"}),
        output_formats=frozenset({"mp4", "png"}),
        supports_reference_images=False,   # unverified - not advertised
        supports_character_references=False,
        auth_requirements="owner Google account (outside this system)",
        allowance_units_type="flow_credits",
        licensing_status="UNVERIFIED - Google terms apply",
        availability="manual_assisted"),
    "kokoro_local": ProviderDeclaration(
        provider_id="kokoro_local", model_id="kokoro-82m-v1.0",
        operations=frozenset({"synthesize_speech"}),
        paid=False, connected=False, lane="declared_not_connected",
        description="Local Kokoro voice candidate (M4 target): DECLARED per"
                    " PROVIDER_CONTRACTS; adapter arrives only after the"
                    " local runtime is owner-validated (RTF <= 1.0 check)"
                    " and the lane authorized.",
        input_formats=frozenset({"text"}),
        output_formats=frozenset({"wav"}),
        auth_requirements="none (local runtime)",
        licensing_status="Apache-2.0 model license (declared; outputs"
                         " user-owned)",
        availability="declared_not_connected"),
    "hosted_voice": ProviderDeclaration(
        provider_id="hosted_voice", model_id="hosted-tts",
        operations=frozenset({"synthesize_speech"}),
        paid=True, connected=False, lane="declared_not_connected",
        description="Hosted voice provider lane: DECLARED, PAID class;"
                    " requires owner validation + explicit authorization and"
                    " is subject to the $0 constraint review. Voice cloning"
                    " requires documented consent per profile.",
        input_formats=frozenset({"text"}),
        output_formats=frozenset({"wav", "mp3"}),
        auth_requirements="api_key (not configured)",
        allowance_units_type="usd_cents",
        licensing_status="UNVERIFIED - provider terms apply; cloned voices"
                         " need documented consent",
        availability="declared_not_connected"),
    "gemini_text": ProviderDeclaration(
        provider_id="gemini_text", model_id="gemini-flash",
        operations=frozenset({"generate_script"}),
        paid=False, connected=False, lane="declared_not_connected",
        description="Gemini free-tier text lane: DECLARED per PROVIDER_CONTRACTS;"
                    " first live calls only after owner validation + explicit"
                    " owner authorization (M2 roadmap boundary).",
        input_formats=frozenset({"json"}),
        output_formats=frozenset({"json"}),
        auth_requirements="api_key (not configured)",
        allowance_units_type="api_requests",
        licensing_status="UNVERIFIED - Google terms apply",
        availability="declared_not_connected"),
}


def get(provider_id: str) -> ProviderDeclaration | None:
    return REGISTRY.get(provider_id)


def list_declarations() -> list[dict]:
    out = []
    for d in REGISTRY.values():
        rec = vars(d) | {
            "operations": sorted(d.operations),
            "input_formats": sorted(d.input_formats),
            "output_formats": sorted(d.output_formats),
        }
        out.append(rec)
    return out


def connected_providers() -> list[str]:
    return sorted(pid for pid, d in REGISTRY.items() if d.connected)


class ProviderRegistry:
    """Instance wrapper used by routes/manifest validation, the generation
    service and capability validation so callers share one view of declared
    lanes."""

    def get(self, provider_id: str) -> ProviderDeclaration | None:
        return get(provider_id)

    def require(self, provider_id: str) -> ProviderDeclaration:
        d = get(provider_id)
        if d is None:
            raise errors.InvalidStateValueError(
                f"provider {provider_id!r} is not declared in the provider"
                " capability registry", allowed=sorted(REGISTRY))
        return d

    def create_adapter(self, provider_id: str, conn: sqlite3.Connection,
                       settings: Settings,
                       job_id: str | None = None) -> ProviderAdapter:
        """Instantiate the adapter for a CONNECTED lane. Declared-but-
        unconnected lanes raise ProviderNotConnected BEFORE any I/O - there is
        no live adapter to construct. The manual import lane is not an
        adapter: import requests are completed through the generation-request
        import flow."""
        declaration = self.require(provider_id) if get(provider_id) else None
        if declaration is None or not declaration.connected:
            raise errors.ProviderNotConnected(
                f"provider {provider_id!r} is not connected; no adapter exists"
                " (declared lanes require owner validation + authorization,"
                " unknown providers are not declared at all)",
                provider_id=provider_id)
        if provider_id == "asset_import":
            raise errors.ProviderNotConnected(
                "asset_import is a manual lane; complete import requests via"
                " the generation-request import flow (no adapter)",
                provider_id=provider_id)
        adapters = {
            "mock_free": MockFreeProvider,
            "mock_paid": MockPaidProvider,
            "mock_text": MockTextProvider,
            "mock_visual": MockVisualProvider,
            "mock_voice": MockVoiceProvider,
        }
        cls = adapters.get(provider_id)
        if cls is None:
            raise errors.ProviderNotConnected(
                f"provider {provider_id!r} is marked connected but has no"
                " adapter class (registry inconsistency)", provider_id=provider_id)
        return cls(conn, settings, job_id=job_id)
