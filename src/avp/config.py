"""Settings (pydantic-settings). Every variable is AVP_-prefixed; .env is
supported but never committed. M1 requires NO provider credentials; when
M2+ introduce them they arrive as AVP_-prefixed env vars on the host only
and must never be logged (see logging_setup redaction).
"""
from pathlib import Path

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="AVP_", env_file=".env", extra="ignore")

    env_name: str = "dev"
    db_path: Path = Path("data/production.sqlite3")
    checkpoint_db_path: Path = Path("data/checkpoints.sqlite3")
    storage_root: Path = Path("media")
    log_level: str = "INFO"
    log_file: Path | None = Path("logs/service.log")

    # Spending safeguard. Default false. Paid operations are structurally
    # blocked while false (providers/safety.py). Enabling requires an
    # explicit owner ceremony - the service logs a warning when it is true.
    paid_ops_enabled: bool = False

    # Default recurring free allowance (E1: Flow 50 credits/day, no rollover)
    default_allowance_units: float = Field(default=50, gt=0)
    default_allowance_units_type: str = "flow_credits"

    @field_validator("log_level")
    @classmethod
    def _check_log_level(cls, v: str) -> str:
        v = v.upper()
        if v not in {"DEBUG", "INFO", "WARNING", "ERROR"}:
            raise ValueError("AVP_LOG_LEVEL must be DEBUG|INFO|WARNING|ERROR")
        return v

    @field_validator("default_allowance_units_type")
    @classmethod
    def _check_units_type(cls, v: str) -> str:
        if v not in {"flow_credits", "gpu_hours", "neurons", "api_requests", "usd_cents"}:
            raise ValueError("unsupported allowance unit type")
        return v


def load_settings() -> Settings:
    return Settings()
