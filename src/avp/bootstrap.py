"""Application bootstrap: migrations + storage layout + default allowance.

Runnable: `python -m avp.bootstrap` initializes (or upgrades) the production
database at AVP_DB_PATH and prints a JSON summary. `initialize()` is invoked
by the service factory as well, so the API always starts against a migrated
database. Bootstrap also seeds the default recurring DAY window for the
`flow` provider (E1: 50 credits/day, no rollover).
"""
from __future__ import annotations

import json
from pathlib import Path

from avp.config import Settings
from avp.db import connect, migrate, migration_version
from avp.ledger import AllowanceLedger
from avp.logging_setup import get_logger, log
from avp.storage import StorageBackend

log_ = get_logger("avp.bootstrap")

# migrations ship inside the repository (src/avp -> repo root -> migrations)
MIGRATIONS_DIR = Path(__file__).resolve().parents[2] / "migrations"


def initialize(settings: Settings) -> dict:
    """Idempotent: applies pending migrations, ensures the storage layout and
    the default `flow` allowance window. Safe to call on every startup."""
    conn = connect(settings.db_path)
    try:
        applied = migrate(conn, MIGRATIONS_DIR)
        ledger = AllowanceLedger(conn)
        window = ledger.ensure_window(
            "flow", "RECURRING_ALLOWANCE", "DAY",
            settings.default_allowance_units, settings.default_allowance_units_type)
        versions = migration_version(conn)
    finally:
        conn.close()
    StorageBackend(settings.storage_root)  # ensures the job-scoped layout
    if applied:
        log(log_, 20, "migrations applied", applied=applied)
    return {
        "db_path": str(settings.db_path),
        "schema_migrations": versions,
        "newly_applied": applied,
        "flow_window": window,
        "storage_root": str(settings.storage_root),
        "paid_ops_enabled": settings.paid_ops_enabled,
    }


def main() -> int:
    settings = Settings()
    summary = initialize(settings)
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
