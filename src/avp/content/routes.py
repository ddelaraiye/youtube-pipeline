"""Per-shot production route registry (M2 directive §F).

Route definitions live in route_definitions.json (configuration, not code).
Each definition states what a VALID assignment requires:

  requires_capability_declaration  the named provider lane must exist in the
                                   provider capability registry
  provider_id/provider_operation   fixed for flow_assisted; for provider_api
                                   they come from the shot's route_config
  requires_asset_reference         at least one imported asset must back the shot
  requires_spec                    a procedural spec must be present

Production-readiness is separate from assignment validity:
  - flow_assisted is the VS-1 default and is valid while the `flow` lane is
    DECLARED (manual assisted lane - no API call is made by this system);
  - provider_api is production-ready only when its lane is CONNECTED
    (an adapter exists); declared-but-unconnected lanes yield a blocker;
  - deferred always yields a blocker (decision postponed).
No unofficial browser automation exists anywhere in this registry.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:  # pragma: no cover
    from avp.providers.registry import ProviderRegistry

from avp import errors
from avp.ids import new_id

_ROUTE_FILE = Path(__file__).with_name("route_definitions.json")

ROUTE_IDS = {"flow_assisted", "provider_api", "imported_media", "procedural", "deferred"}


def load_route_definitions(path: str | Path | None = None) -> dict:
    return json.loads(Path(path or _ROUTE_FILE).read_text(encoding="utf-8"))


class RouteRegistry:
    """Config-driven validation of route assignments against provider
    capability declarations."""

    def __init__(self, definitions: dict | None = None,
                 providers: "ProviderRegistry | None" = None):
        self.definitions = definitions or load_route_definitions()
        self.providers = providers

    def get(self, route_id: str) -> dict:
        d = self.definitions.get(route_id)
        if d is None:
            raise errors.InvalidStateValueError(
                f"unknown production route {route_id!r}",
                allowed=sorted(self.definitions))
        return d

    def validate_assignment(self, route_id: str, route_config: dict | None,
                            *, allowed_routes: list[str] | None = None) -> dict:
        """Validate a single shot assignment. Returns the normalized
        assignment record (adds provider_connected when a lane is named).
        Raises InvalidStateValueError with actionable detail."""
        definition = self.get(route_id)
        if allowed_routes is not None and route_id not in allowed_routes:
            raise errors.InvalidStateValueError(
                f"route {route_id!r} is not allowed by this production profile"
                f" (allowed: {sorted(allowed_routes)})")
        config = dict(route_config or {})
        record = {"route_id": route_id, "config": config,
                  "execution": definition["execution"]}

        if definition.get("requires_capability_declaration"):
            provider_id = definition.get("provider_id") or config.get("provider_id")
            operation = definition.get("provider_operation") or config.get("operation")
            if not provider_id:
                raise errors.InvalidStateValueError(
                    f"route {route_id!r} requires provider_id in route_config")
            if not operation:
                raise errors.InvalidStateValueError(
                    f"route {route_id!r} requires an operation in route_config")
            declaration = (self.providers.get(provider_id)
                           if self.providers else None)
            if declaration is None:
                raise errors.InvalidStateValueError(
                    f"provider {provider_id!r} is not declared in the provider"
                    " capability registry; assign a declared lane",
                    provider_id=provider_id, operation=operation)
            if operation not in declaration.operations:
                raise errors.InvalidStateValueError(
                    f"provider {provider_id!r} does not declare operation"
                    f" {operation!r}; declared: {sorted(declaration.operations)}",
                    provider_id=provider_id, operation=operation)
            record.update(provider_id=provider_id, provider_operation=operation,
                          provider_connected=declaration.connected,
                          provider_paid=declaration.paid)
        elif definition.get("requires_spec"):
            spec = config.get("procedural_spec")
            if not spec or not str(spec).strip():
                raise errors.InvalidStateValueError(
                    f"route {route_id!r} requires a non-empty procedural_spec"
                    " in route_config (what will be built and how)")
        return record

    def production_blockers(self, assignment: dict,
                            imported_asset_count: int = 0) -> list[dict]:
        """Blockers that keep a manifest from being production-ready
        (separate from schema-validation errors)."""
        route_id = assignment["route_id"]
        definition = self.definitions[route_id]
        blockers: list[dict] = []
        if route_id == "deferred":
            blockers.append({
                "code": "SHOT_ROUTE_DEFERRED", "object_type": "shot",
                "field": "route.route_id", "message":
                    "route decision is deferred; assign a concrete route"})
        if definition.get("requires_spec") and not (
                assignment.get("config", {}).get("procedural_spec")
                or imported_asset_count > 0):
            blockers.append({
                "code": "PROCEDURAL_SPEC_MISSING", "object_type": "shot",
                "field": "route.route_config.procedural_spec",
                "message": "procedural route needs a procedural_spec or an attached asset"})
        if definition.get("requires_asset_reference") and imported_asset_count == 0:
            blockers.append({
                "code": "MISSING_IMPORTED_ASSET", "object_type": "shot",
                "field": "required_assets",
                "message": f"route {route_id!r} requires an imported asset reference"})
        if route_id == "provider_api" and assignment.get("provider_connected") is False:
            blockers.append({
                "code": "PROVIDER_NOT_CONNECTED", "object_type": "shot",
                "field": "route.provider_id",
                "message": f"provider lane {assignment.get('provider_id')!r} is"
                           " declared but not connected; no adapter exists"})
        return blockers


def new_shot_id() -> str:
    return new_id("shot")


def new_reference_id() -> str:
    return new_id("ref")
