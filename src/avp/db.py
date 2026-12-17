"""SQLite access and migrations.

DATA_MODEL §1/§4: SQLite in WAL mode; all access through this module's
connections; schema changes ONLY via migrations. The migration runner is
transactional per file and records applied versions in schema_migrations.
"""
import sqlite3
import time
from datetime import datetime, timezone
from pathlib import Path


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def connect(db_path: str | Path) -> sqlite3.Connection:
    """Open a connection with the approved pragmas. isolation_level=None
    (autocommit); transactions are opened explicitly where needed.

    check_same_thread=False is required for the FastAPI service: sync
    dependency setup, endpoint execution and teardown run on different
    anyio worker threads, so one request-scoped connection legitimately
    crosses threads. Connections are never shared between requests, and
    WAL + busy_timeout keep concurrent per-request connections safe.
    """
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), isolation_level=None, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA busy_timeout=5000")
    conn.execute("PRAGMA synchronous=NORMAL")
    return conn


def migrate(conn: sqlite3.Connection, migrations_dir: str | Path) -> list[str]:
    """Apply pending migrations (lexical order) inside one transaction each."""
    mdir = Path(migrations_dir)
    conn.execute(
        "CREATE TABLE IF NOT EXISTS schema_migrations "
        "(version TEXT PRIMARY KEY, applied_at TEXT NOT NULL)"
    )
    applied = {r["version"] for r in conn.execute("SELECT version FROM schema_migrations")}
    newly = []
    for path in sorted(mdir.glob("*.sql")):
        if path.name in applied:
            continue
        sql = path.read_text(encoding="utf-8")
        script = (
            "BEGIN;\n"
            + sql
            + f"\nINSERT INTO schema_migrations(version, applied_at) "
              f"VALUES ('{path.name}', '{utc_now_iso()}');\nCOMMIT;"
        )
        try:
            conn.executescript(script)
        except Exception:
            conn.execute("ROLLBACK")
            raise
        newly.append(path.name)
    return newly


def migration_version(conn: sqlite3.Connection) -> list[str]:
    return [r["version"] for r in conn.execute(
        "SELECT version FROM schema_migrations ORDER BY version"
    )]


def wait_wal_checkpoint(conn: sqlite3.Connection) -> None:
    """Best-effort WAL checkpoint (used by the demo script on shutdown)."""
    try:
        conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    except sqlite3.OperationalError:
        time.sleep(0.1)
