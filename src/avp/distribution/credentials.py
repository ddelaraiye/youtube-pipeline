"""Local credential storage for distribution accounts (P4 directive §5/§7).

OAuth refresh tokens are NOT stored in the production SQLite database and
NEVER in logs or API responses. This module keeps them in:

  1. the OS keyring (via the `keyring` package) when importable, or
  2. a fallback file store under the configured credentials directory with
     owner-only permissions (0600) and a clear logged warning, or
  3. explicit `file` selection via AVP_CREDENTIALS_STORE.

Selection: AVP_CREDENTIALS_STORE = auto (default) | keyring | file.
Client configuration (the Google Cloud "client secret" JSON) stays a file on
the operator's host referenced by AVP_YOUTUBE_CLIENT_SECRETS_PATH; its
contents are read at use time and never persisted by this service.

Store records are small JSON documents, e.g.
  {"access_token": ..., "refresh_token": ..., "expires_at": ..., "scope": ...}
Nothing here ever writes to the database, and `redact()` in logging_setup
scrubs any secret-looking key that would otherwise reach a log line or an
event detail payload.
"""
from __future__ import annotations

import json
import os
import stat
from pathlib import Path

from avp import errors
from avp.config import Settings
from avp.logging_setup import get_logger, log

log_ = get_logger("avp.distribution.credentials")

SERVICE_NAME = "avp.distribution"


class CredentialStoreError(errors.AVPError):
    code = "CREDENTIAL_STORE_ERROR"
    status = 500
    message = "Local credential storage failed; tokens were not written"


def _keyring_available() -> bool:
    try:
        import keyring  # noqa: F401
        return True
    except Exception:
        return False


class CredentialStore:
    def __init__(self, settings: Settings):
        self.mode = settings.credentials_store
        if self.mode == "auto":
            self.mode = "keyring" if _keyring_available() else "file"
        if self.mode == "keyring" and not _keyring_available():
            self.mode = "file"
        if self.mode == "file":
            self.dir = Path(settings.distribution_credentials_dir)
            self.dir.mkdir(parents=True, exist_ok=True)
            if _keyring_available():
                log(log_, 30,
                    "credential store fallback: using chmod-600 file store;"
                    " install the `keyring` package for OS-keyring storage",
                    dir=str(self.dir))
            else:
                log(log_, 30,
                    "credential store: file fallback (no OS keyring"
                    " available); file permissions restricted to the owner",
                    dir=str(self.dir))
        self.keyring = None
        if self.mode == "keyring":
            import keyring as _keyring
            self.keyring = _keyring

    # -- key helpers ------------------------------------------------------------
    def _key(self, platform: str, account_id: str) -> str:
        return f"{SERVICE_NAME}:{platform}:{account_id}"

    def _path(self, platform: str, account_id: str) -> Path:
        safe = f"{platform}_{account_id}".replace("/", "_").replace("\\", "_")
        return self.dir / f"{safe}.json"

    # -- api ----------------------------------------------------------------------
    def set(self, platform: str, account_id: str, payload: dict) -> None:
        if self.mode == "keyring":
            try:
                self.keyring.set_password(
                    SERVICE_NAME, self._key(platform, account_id),
                    json.dumps(payload, ensure_ascii=False))
                return
            except Exception as exc:  # keyring backend failure -> no silent loss
                raise CredentialStoreError(
                    f"keyring write failed: {exc}") from exc
        path = self._path(platform, account_id)
        try:
            path.write_text(json.dumps(payload, ensure_ascii=False),
                            encoding="utf-8")
            os.chmod(path, stat.S_IRUSR | stat.S_IWUSR)  # 0600
        except Exception as exc:
            raise CredentialStoreError(f"file store write failed: {exc}") from exc

    def get(self, platform: str, account_id: str) -> dict | None:
        if self.mode == "keyring":
            try:
                raw = self.keyring.get_password(
                    SERVICE_NAME, self._key(platform, account_id))
            except Exception as exc:
                raise CredentialStoreError(
                    f"keyring read failed: {exc}") from exc
            return json.loads(raw) if raw else None
        path = self._path(platform, account_id)
        if not path.is_file():
            return None
        return json.loads(path.read_text(encoding="utf-8"))

    def delete(self, platform: str, account_id: str) -> None:
        if self.mode == "keyring":
            try:
                self.keyring.delete_password(
                    SERVICE_NAME, self._key(platform, account_id))
            except Exception:
                pass  # absent entry is fine for a delete
            return
        path = self._path(platform, account_id)
        if path.exists():
            path.unlink()


def load_client_config(settings: Settings) -> dict:
    """Load the OAuth client configuration file (Google Cloud console
    download). Supports the `installed` and `web` shapes. Returns the inner
    client dict; the file's contents are never copied anywhere else."""
    path = settings.youtube_client_secrets_path
    if not path or not Path(path).is_file():
        raise errors.NotFoundError(
            "OAuth client configuration file is not configured or missing;"
            " set AVP_YOUTUBE_CLIENT_SECRETS_PATH to the downloaded"
            " client-secret JSON")
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    for shape in ("installed", "web"):
        if shape in raw:
            client = raw[shape]
            for field in ("client_id", "client_secret"):
                if not client.get(field):
                    raise errors.InvalidStateValueError(
                        f"client configuration is missing {field}")
            if shape == "installed":
                # Google's own guidance: the installed-app client secret is
                # not treated as a confidential credential.
                client["_shape"] = "installed"
            return client
    raise errors.InvalidStateValueError(
        "client configuration JSON has neither an 'installed' nor a 'web'"
        " section")
