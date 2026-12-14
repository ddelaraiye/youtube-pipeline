"""Structured JSON logging with correlation and secret redaction.

- One JSON object per line: ts, level, logger, message + correlation fields
  (job_id / operation / operation_key) pulled from contextvars.
- Values of keys that look like secrets (api_key, token, secret, password,
  authorization) are replaced with ***REDACTED*** before anything is written
  to logs OR to event detail_json (blueprint: secrets never in code, logs or
  Notion; ARCHITECTURE §3).
"""
from __future__ import annotations

import contextvars
import json
import logging
import re
import sys
from contextlib import contextmanager
from datetime import datetime, timezone

from avp.config import Settings

job_id_var: contextvars.ContextVar[str | None] = contextvars.ContextVar("job_id", default=None)
operation_var: contextvars.ContextVar[str | None] = contextvars.ContextVar("operation", default=None)
operation_key_var: contextvars.ContextVar[str | None] = contextvars.ContextVar("operation_key", default=None)

_SECRET_KEY = re.compile(r"(api[_-]?key|token|secret|password|authorization|credential)", re.I)


def redact(value):
    """Recursively redact secret-looking keys from dicts/lists/strings."""
    if isinstance(value, dict):
        return {
            k: ("***REDACTED***" if _SECRET_KEY.search(str(k)) else redact(v))
            for k, v in value.items()
        }
    if isinstance(value, (list, tuple)):
        return [redact(v) for v in value]
    return value


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "ts": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        for var, key in (
            (job_id_var, "job_id"),
            (operation_var, "operation"),
            (operation_key_var, "operation_key"),
        ):
            if var.get():
                payload[key] = var.get()
        extra = getattr(record, "avp_extra", None)
        if extra:
            payload.update(redact(extra) if isinstance(extra, dict) else {"detail": str(extra)})
        return json.dumps(payload, ensure_ascii=False, default=str)


_configured = False


def setup_logging(settings: Settings) -> None:
    global _configured
    if _configured:
        return
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.setLevel(settings.log_level)
    root.addHandler(handler)
    if settings.log_file:
        settings.log_file.parent.mkdir(parents=True, exist_ok=True)
        fh = logging.FileHandler(settings.log_file, encoding="utf-8")
        fh.setFormatter(JsonFormatter())
        root.addHandler(fh)
    _configured = True


@contextmanager
def correlation(job_id: str | None = None, operation: str | None = None,
                operation_key: str | None = None):
    """Set correlation fields for everything logged inside the block."""
    t1 = job_id_var.set(job_id)
    t2 = operation_var.set(operation)
    t3 = operation_key_var.set(operation_key)
    try:
        yield
    finally:
        job_id_var.reset(t1)
        operation_var.reset(t2)
        operation_key_var.reset(t3)


def log(logger: logging.Logger, level: int, message: str, **extra) -> None:
    logger.log(level, message, extra={"avp_extra": extra})


def get_logger(name: str) -> logging.Logger:
    return logging.getLogger(name)
