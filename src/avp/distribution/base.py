"""Platform-adapter boundary for distribution.

A small, practical interface (P4 directive §6): package preparation and
lifecycle live in avp.distribution.service (platform-neutral); an adapter
owns only what is genuinely platform-specific:

  - metadata validation for the destination
  - authentication / account status
  - upload initiation, progress and resumable recovery
  - publication status
  - error classification

The adapter NEVER touches SQLite: it receives plain paths and metadata and
returns plain results or raises classified PlatformAdapterError subclasses.

Extension seam: there is deliberately NO adapter registry or plugin framework
(P4 directive §6 - no speculative adapters, no marketplace). The extension
point is the adapter-factory callable injected into DistributionService;
avp.distribution.service.default_adapter_factory resolves 'youtube' today.
Adding another destination later means implementing DistributionAdapter and
extending that one factory function.
"""
from __future__ import annotations

from pathlib import Path
from typing import Callable

from avp import errors

# -- classified error codes ----------------------------------------------------
# Retryability semantics drive what the service permits on retry:
#   resume   - continue the resumable session (no duplicate video possible)
#   fresh    - a fresh upload is safe; the previous attempt provably
#              transferred nothing durable (session gone / nothing initiated)
#   manual   - recoverable only by an operator action (reconnect account,
#              wait for quota, fix metadata)
#   reconcile- outcome uncertain: reconcile with the platform BEFORE any
#              further upload is initiated (P4 directive §9)
ERROR_CODES = {
    "ADAPTER_NOT_CONFIGURED": {"retry": "manual"},
    "AUTH_EXPIRED": {"retry": "manual"},          # reconnect the account
    "AUTH_REVOKED": {"retry": "manual"},
    "QUOTA_EXCEEDED": {"retry": "manual"},        # wait for reset / raise limits
    "RATE_LIMITED": {"retry": "manual"},
    "UPLOAD_INTERRUPTED": {"retry": "resume"},    # session URI kept
    "NETWORK_ERROR": {"retry": "resume"},
    "OUTCOME_UNKNOWN": {"retry": "reconcile"},    # upload may or may not exist
    "SESSION_EXPIRED": {"retry": "fresh"},        # nothing durable transferred
    "PLATFORM_REJECTED": {"retry": "manual"},     # metadata / policy problem
    "ADAPTER_ERROR": {"retry": "manual"},
}


def retry_semantics(error_code: str | None) -> str:
    return ERROR_CODES.get(error_code or "", {"retry": "manual"})["retry"]


class PlatformAdapterError(errors.AVPError):
    """A classified failure from a distribution platform adapter.

    `error_code` is one of ERROR_CODES; `retry_semantics` carries the retry
    classification; payloads never contain credentials."""
    code = "PLATFORM_ADAPTER_ERROR"
    status = 502
    message = "Distribution platform reported a classified failure"

    def __init__(self, error_code: str, detail: str | None = None,
                 *, platform: str | None = None, **extra):
        if error_code not in ERROR_CODES:
            raise errors.InvalidStateValueError(
                f"error_code must be one of {sorted(ERROR_CODES)}",
                allowed=sorted(ERROR_CODES))
        self.error_code = error_code
        super().__init__(detail or self.message,
                         error_code=error_code,
                         retry_semantics=retry_semantics(error_code),
                         platform=platform, **extra)


class PlatformUploadInterrupted(PlatformAdapterError):
    """The upload connection broke; the resumable session may still exist."""
    def __init__(self, session_uri: str, bytes_uploaded: int, detail: str,
                 **extra):
        super().__init__("UPLOAD_INTERRUPTED", detail, session_uri=session_uri,
                         bytes_uploaded=bytes_uploaded, **extra)


class PlatformOutcomeUnknown(PlatformAdapterError):
    """The final chunk may or may not have been accepted; the outcome must be
    reconciled through the platform before another upload is initiated."""
    def __init__(self, session_uri: str, bytes_sent: int, detail: str, **extra):
        super().__init__("OUTCOME_UNKNOWN", detail, session_uri=session_uri,
                         bytes_uploaded=bytes_sent, **extra)


class PlatformAuthExpired(PlatformAdapterError):
    """Authorization is missing/expired/revoked; the operator must reconnect."""


# -- adapter interface -----------------------------------------------------------
class DistributionAdapter:
    """Base class for a distribution destination adapter.

    Contract (P4 directive §6): the platform-neutral service prepares the
    package, drives the lifecycle and persists evidence; the adapter handles
    platform specifics and classifies every failure. Adapters never read or
    write the database.
    """
    platform = "abstract"

    def capabilities(self) -> dict:
        return {
            "metadata_validation": True,
            "resumable_upload": False,
            "processing_tracking": False,
            "thumbnail_upload": False,
            "manual_mode": True,
        }

    # -- account / auth ---------------------------------------------------------
    def configured(self) -> bool:
        """Whether platform credentials are configured at all (client config
        present). False means the workflow stays in local/manual mode."""
        raise NotImplementedError

    def account_status(self, account_id: str | None) -> dict:
        """Static + best-effort status of the referenced account (or the
        default account when None). Never raises for a missing account -
        returns a status the UI can explain."""
        raise NotImplementedError

    def validate_metadata(self, metadata: dict) -> list[str]:
        """Platform-specific metadata validation. Returns a list of actionable
        error strings; empty means valid. Pure function - no I/O."""
        raise NotImplementedError

    def preflight(self, *, metadata: dict, output_path: Path,
                  account_id: str | None) -> dict:
        """Platform-side eligibility checks (credentials, account, quota
        posture). Returns {'blockers': [...], 'warnings': [...]}."""
        raise NotImplementedError

    # -- upload -------------------------------------------------------------------
    def start_upload(self, *, output_path: Path, metadata: dict,
                     account_id: str | None,
                     on_progress: Callable[[int], None] | None = None) -> dict:
        """Perform a resumable upload of the exact output bytes.

        Returns {'video_id': ..., 'session_uri': ..., 'response': {...}} on
        success. Progress is reported through on_progress(bytes_uploaded).
        Raises PlatformUploadInterrupted / PlatformOutcomeUnknown /
        PlatformAdapterError subclasses on classified failures."""
        raise NotImplementedError

    def resume_upload(self, *, session_uri: str, output_path: Path,
                      bytes_already_uploaded: int, metadata: dict,
                      account_id: str | None,
                      on_progress: Callable[[int], None] | None = None) -> dict:
        """Resume an interrupted resumable session. Same result contract as
        start_upload."""
        raise NotImplementedError

    def reconcile(self, *, session_uri: str, total_bytes: int) -> dict:
        """Resolve an uncertain outcome: {'completed': bool, 'video_id': ...,
        'bytes_uploaded': ...} or {'session_gone': True} when the platform no
        longer knows the session (an expired session means the upload never
        completed)."""
        raise NotImplementedError

    # -- publication ----------------------------------------------------------------
    def publication_status(self, *, video_id: str,
                           account_id: str | None) -> dict:
        """Track the returned video: {'video_id', 'video_url', 'upload_status',
        'processing_status', 'privacy_status', ...}. A successful upload and a
        publicly accessible video are distinct facts and stay distinct."""
        raise NotImplementedError

    def set_thumbnail(self, *, video_id: str, thumbnail_path: Path,
                      account_id: str | None) -> dict | None:
        """Attach a thumbnail where the platform supports it. Returns a result
        dict or None when unsupported."""
        raise NotImplementedError
