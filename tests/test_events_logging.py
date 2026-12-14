"""M1 acceptance: structured logging + append-only events with correlation;
secrets never reach logs or event detail_json."""
from __future__ import annotations

import json
import logging

from avp.events import record_event
from avp.logging_setup import JsonFormatter, correlation, redact


def test_event_outcomes_validated(conn):
    import pytest
    from avp import errors
    with pytest.raises(errors.InvalidStateValueError):
        record_event(conn, operation="x", outcome="NOT_AN_OUTCOME")


def test_event_detail_redacted_persisted(conn, job_id):
    record_event(conn, operation="mock_call", outcome="STARTED", job_id=job_id,
                 detail={"gemini_api_key": "supersecret", "prompt": "safe text"})
    row = conn.execute("SELECT detail_json FROM events WHERE job_id=? AND"
                       " operation='mock_call'", (job_id,)).fetchone()
    stored = json.loads(row["detail_json"])
    assert stored["gemini_api_key"] == "***REDACTED***"
    assert stored["prompt"] == "safe text"


def test_list_events_correlation_fields(conn, settings, tmp_path, job_id):
    from avp.repos import AssetsRepo
    from avp.storage import StorageBackend
    assets = AssetsRepo(conn, StorageBackend(tmp_path / "media_events"))
    asset = assets.register(asset_type="IMAGE", file_name="x.png", data=b"z",
                            job_id=job_id)
    ops = [r["operation"] for r in reversed(conn.execute(
        "SELECT operation FROM events WHERE job_id=? ORDER BY rowid DESC",
        (job_id,)).fetchall())]
    assert ops[0] == "job_create" and "asset_register" in ops  # insertion order
    listed = [r["asset_id"] for r in conn.execute(
        "SELECT asset_id FROM events WHERE job_id=?", (job_id,)).fetchall()
        if r["asset_id"]]
    assert asset["asset_id"] in listed  # correlation job -> asset present


def test_json_log_format_with_correlation_and_redaction(tmp_path):
    formatter = JsonFormatter()
    logger = logging.getLogger("avp.test.json")
    logger.setLevel(logging.INFO)
    with correlation(job_id="job_abc", operation="provider:generate_text"):
        record = logger.makeRecord("avp.test.json", logging.INFO, "p", 1,
                                   "calling provider", (), None,
                                   extra={"avp_extra": {"api_key": "k", "units": 1}})
        line = json.loads(formatter.format(record))  # format while correlation active
    assert line["level"] == "INFO" and line["job_id"] == "job_abc"
    assert line["operation"] == "provider:generate_text"
    assert line["api_key"] == "***REDACTED***" and line["units"] == 1
