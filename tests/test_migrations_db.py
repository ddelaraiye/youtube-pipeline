"""M1 acceptance: database initialization, migrations, WAL, append-only."""
from __future__ import annotations

import sqlite3
import threading

import pytest

from avp.bootstrap import MIGRATIONS_DIR
from avp.db import connect, migrate, migration_version


def test_fresh_db_applies_all_migrations(settings, conn):
    versions = migration_version(conn)
    # M4 adds migration 0006 (media rendering) - list updated accordingly
    assert versions == ["0001_core.sql", "0002_assets.sql", "0003_operations.sql",
                        "0004_content_intelligence.sql", "0005_creative_layer.sql",
                        "0006_media_rendering.sql"]
    mode = conn.execute("PRAGMA journal_mode").fetchone()[0]
    assert mode == "wal"  # DATA_MODEL §4: SQLite in WAL mode
    fks = conn.execute("PRAGMA foreign_keys").fetchone()[0]
    assert fks == 1


def test_migrations_idempotent(settings):
    conn = connect(settings.db_path)
    before = migration_version(conn)
    again = migrate(conn, MIGRATIONS_DIR)
    assert migration_version(conn) == before and again == []
    conn.close()


def test_seed_rows_present(conn):
    ch = conn.execute("SELECT * FROM channels WHERE channel_id='chan_default'").fetchone()
    assert ch is not None
    pr = conn.execute("SELECT * FROM production_profiles WHERE profile_id=? AND version=2",
                      ("prof_action_cinematic",)).fetchone()
    assert pr is not None and pr["name"] == "ACTION_CINEMATIC"


def test_events_and_transitions_are_append_only(conn, job_id):
    conn.execute("INSERT INTO events (event_id, operation, outcome, created_at)"
                 " VALUES ('e_x','op','STARTED','2026-11-29T00:00:00Z')")
    with pytest.raises(sqlite3.DatabaseError) as exc:
        conn.execute("UPDATE events SET outcome='SUCCEEDED' WHERE event_id='e_x'")
    assert "append-only" in str(exc.value)
    with pytest.raises(sqlite3.DatabaseError):
        conn.execute("DELETE FROM events WHERE event_id='e_x'")
    # a matching row is required for a BEFORE UPDATE trigger to fire
    conn.execute(
        "INSERT INTO state_transitions (transition_id, job_id, from_state, to_state,"
        " actor, created_at) VALUES ('t_x', ?, 'IDEA', 'RESEARCHING', 'test',"
        " '2026-11-29T00:00:00Z')", (job_id,))
    with pytest.raises(sqlite3.DatabaseError) as exc2:
        conn.execute("UPDATE state_transitions SET actor='evil' WHERE transition_id='t_x'")
    assert "append-only" in str(exc2.value)


def test_foreign_keys_enforced(conn):
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(
            "INSERT INTO production_jobs (job_id, channel_id, profile_id,"
            " profile_version, title, current_state, current_stage, created_at,"
            " updated_at) VALUES ('job_bad','chan_missing','prof_action_cinematic',"
            "2,'x','IDEA','INTAKE','2026-11-29T00:00:00Z','2026-11-29T00:00:00Z')")


def test_jobs_profile_composite_fk(conn):
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(
            "INSERT INTO production_jobs (job_id, channel_id, profile_id,"
            " profile_version, title, current_state, current_stage, created_at,"
            " updated_at) VALUES ('job_bad2','chan_default','prof_action_cinematic',"
            "99,'x','IDEA','INTAKE','2026-11-29T00:00:00Z','2026-11-29T00:00:00Z')")


def test_connection_is_usable_across_threads(settings):
    # The FastAPI service runs sync dependency setup, endpoint execution and
    # teardown on different anyio worker threads, so a request-scoped
    # connection legitimately crosses threads. Before the fix the Studio's
    # parallel first-paint fetches intermittently failed with
    # "SQLite objects created in a thread can only be used in that same
    # thread" (TECHNICAL_AUDIT.md A-08).
    conn = connect(settings.db_path)
    results: dict = {}

    def worker():
        try:
            results["versions"] = migration_version(conn)
        except Exception as exc:  # noqa: BLE001 - surfaced by the assert below
            results["error"] = exc

    thread = threading.Thread(target=worker)
    thread.start()
    thread.join()
    assert "error" not in results, results.get("error")
    assert len(results["versions"]) == 6
    conn.close()
