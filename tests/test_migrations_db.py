"""M1 acceptance: database initialization, migrations, WAL, append-only."""
from __future__ import annotations

import sqlite3
import threading

import pytest

from avp.bootstrap import MIGRATIONS_DIR
from avp.db import connect, migrate, migration_version


def test_fresh_db_applies_all_migrations(settings, conn):
    versions = migration_version(conn)
    # M4 adds 0006 (media rendering); P3 adds 0007 (QA/editorial/approval);
    # P4 adds 0008 (distribution) - list extended accordingly, migrations
    # stay additive
    assert versions == ["0001_core.sql", "0002_assets.sql", "0003_operations.sql",
                        "0004_content_intelligence.sql", "0005_creative_layer.sql",
                        "0006_media_rendering.sql", "0007_qa_editorial.sql",
                        "0008_distribution.sql"]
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
