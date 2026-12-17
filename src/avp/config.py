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

    # -- P4 distribution -------------------------------------------------------
    # Where OAuth tokens live OUTSIDE the database: auto selects the OS
    # keyring when the `keyring` package is importable, else a chmod-600
    # file store (a fallback is logged). auto | keyring | file.
    credentials_store: str = "auto"
    distribution_credentials_dir: Path = Path("data/credentials")
    # Path to the Google Cloud OAuth client configuration JSON ("client
    # secrets" download). Read at use time; never copied into the DB or logs.
    youtube_client_secrets_path: Path | None = None
    # Redirect URI registered in the Google Cloud console for this app; the
    # service serves the callback route and redirects back to the Studio.
    youtube_oauth_redirect_uri: str = (
        "http://localhost:8000/distribution/youtube/oauth/callback")
    # Resumable-upload chunk size; must be a multiple of 256 KiB.
    upload_chunk_mb: int = Field(default=8, ge=1, le=64)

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

    @field_validator("credentials_store")
    @classmethod
    def _check_credentials_store(cls, v: str) -> str:
        if v not in {"auto", "keyring", "file"}:
            raise ValueError("AVP_CREDENTIALS_STORE must be auto|keyring|file")
        return v


def load_settings() -> Settings:
    return Settings()
