"""YouTube platform adapter - the first distribution destination (P4 §5).

Uses the OFFICIAL YouTube Data API v3 REST endpoints directly over httpx
(no scraping, no browser automation, no unofficial wrappers):

  - OAuth 2.0 for installed applications (accounts.google.com authorization,
    oauth2.googleapis.com token exchange, refresh-token flow, loopback
    redirect served by the canonical FastAPI app)
  - scope: https://www.googleapis.com/auth/youtube.upload
  - resumable upload protocol (videos.insert, uploadType=resumable):
    session initiation returns a Location session URI; chunked PUTs with
    Content-Range; 308 Resume Incomplete; status queries with bytes */N;
    expired sessions answer 404; completion returns the video resource
  - publication tracking via videos.list?part=status,processingDetails,snippet
    - upload.status.uploadStatus (uploaded/processed/rejected/failed) and
      processingDetails.processingStatus stay DISTINCT facts: a completed
      upload request is not a publicly accessible video
  - thumbnail attachment via thumbnails.set where supported

Quota posture (verify current numbers in the Google Cloud console):
videos.insert draws on the dedicated upload quota (default project limits
around 100 uploads/day); list/update calls consume the standard daily
allocation. Quota errors are classified QUOTA_EXCEEDED and never retried
automatically.

Credentials: the OAuth client configuration is a file referenced by
AVP_YOUTUBE_CLIENT_SECRETS_PATH; refresh/access tokens live ONLY in the
local credential store (OS keyring or chmod-600 fallback). Nothing is
hardcoded, logged or persisted to SQLite.

httpx is imported lazily so that the local/manual workflow functions on hosts
where the live adapter is not installed.
"""
from __future__ import annotations

import json
import secrets
import time
import uuid
from pathlib import Path
from urllib.parse import urlencode

from avp import errors
from avp.config import Settings
from avp.distribution.base import (
    DistributionAdapter,
    PlatformAdapterError,
    PlatformAuthExpired,
    PlatformOutcomeUnknown,
    PlatformUploadInterrupted,
)
from avp.distribution.credentials import CredentialStore, load_client_config
from avp.logging_setup import get_logger, log

log_ = get_logger("avp.distribution.youtube")

YOUTUBE_UPLOAD_SCOPE = "https://www.googleapis.com/auth/youtube.upload"
AUTHORIZATION_ENDPOINT = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_ENDPOINT = "https://oauth2.googleapis.com/token"
REVOKE_ENDPOINT = "https://oauth2.googleapis.com/revoke"
UPLOAD_INITIATE_ENDPOINT = (
    "https://www.googleapis.com/upload/youtube/v3/videos")
VIDEOS_ENDPOINT = "https://www.googleapis.com/youtube/v3/videos"
THUMBNAIL_ENDPOINT = "https://www.googleapis.com/upload/youtube/v3/thumbnails/set"
CHANNELS_ENDPOINT = "https://www.googleapis.com/youtube/v3/channels"

PRIVACY_STATUSES = ("private", "public", "unlisted")
TOKEN_EXPIRY_MARGIN_SECONDS = 60

# short-lived OAuth state (CSRF) for the operator-initiated authorization
# flow; single-process by design (personal studio, one operator).
_PENDING_OAUTH_STATE: dict[str, float] = {}
OAUTH_STATE_TTL_SECONDS = 600


def video_url_for(video_id: str) -> str:
    return f"https://www.youtube.com/watch?v={video_id}"


def _httpx():
    try:
        import httpx
        return httpx
    except ImportError as exc:  # pragma: no cover - guarded by configured()
        raise PlatformAdapterError(
            "ADAPTER_NOT_CONFIGURED",
            "the live YouTube adapter needs the httpx package installed") from exc


def classify_http_failure(status: int, payload: dict | None) -> PlatformAdapterError:
    """Map a YouTube API error response to a classified adapter error."""
    reasons = []
    for item in (payload or {}).get("error", {}).get("errors", []) or []:
        reasons.append(str(item.get("reason", "")))
    reasons_blob = " ".join(reasons)
    detail = (payload or {}).get("error", {}).get("message") or f"HTTP {status}"
    if status in (401,) or "invalidCredentials" in reasons_blob or \
            "authError" in reasons_blob or "tokenExpired" in reasons_blob:
        return PlatformAuthExpired("AUTH_EXPIRED", detail)
    if status == 403:
        if "quotaExceeded" in reasons_blob or "dailyLimitExceeded" in reasons_blob \
                or "quotaExceeded" in detail:
            return PlatformAdapterError("QUOTA_EXCEEDED", detail)
        if "rateLimitExceeded" in reasons_blob or "userRateLimitExceeded" in reasons_blob:
            return PlatformAdapterError("RATE_LIMITED", detail)
        return PlatformAdapterError("PLATFORM_REJECTED", detail)
    if status in (500, 502, 503, 504):
        return PlatformAdapterError("ADAPTER_ERROR", f"platform server error: {detail}")
    return PlatformAdapterError("PLATFORM_REJECTED", detail)


def parse_range_end(range_header: str | None) -> int | None:
    """Parse a 308 `Range: bytes=0-N` header -> number of bytes received (N+1)."""
    if not range_header:
        return None
    value = range_header.strip()
    if value.startswith("bytes="):
        spec = value[len("bytes="):]
        if "-" in spec:
            end = spec.split("-", 1)[1].strip()
            if end.isdigit():
                return int(end) + 1
    return None


def validate_youtube_metadata(metadata: dict) -> list[str]:
    """YouTube-specific metadata validation aligned with the official field
    limits: title <= 100 chars, description <= 5000 chars, total tag length
    <= 500 chars, privacyStatus in the API's enum, publishAt only with
    private. Pure function - no I/O, no credentials."""
    errs: list[str] = []
    title = (metadata.get("title") or "").strip()
    if not title:
        errs.append("title: required for YouTube")
    elif len(title) > 100:
        errs.append(f"title: exceeds YouTube's 100-character limit"
                    f" ({len(title)} characters)")
    description = metadata.get("description") or ""
    if len(description) > 5000:
        errs.append(f"description: exceeds YouTube's 5000-character limit"
                    f" ({len(description)} characters)")
    tags = metadata.get("tags") or []
    if not isinstance(tags, list) or any(not isinstance(t, str) for t in tags):
        errs.append("tags: must be a list of strings")
    else:
        joined = ",".join(t.strip() for t in tags if t.strip())
        if len(joined) > 500:
            errs.append(f"tags: combined length exceeds YouTube's"
                        f" 500-character limit ({len(joined)} characters)")
        if any(len(t.strip()) == 0 for t in tags):
            errs.append("tags: empty tag entries are not allowed")
    category = metadata.get("category_id")
    if category is not None and (not isinstance(category, str) or not category.isdigit()):
        errs.append("category_id: must be a numeric YouTube category id"
                    " (e.g. 22 = People & Blogs)")
    privacy = metadata.get("privacy_status")
    if privacy not in PRIVACY_STATUSES:
        errs.append(f"privacy_status: must be one of {list(PRIVACY_STATUSES)}")
    publish_at = metadata.get("publish_at")
    if publish_at:
        if privacy != "private":
            errs.append("publish_at: YouTube requires privacyStatus=private"
                        " for scheduled publishing")
        else:
            try:
                time.strptime(publish_at[:19], "%Y-%m-%dT%H:%M:%S")
            except (ValueError, TypeError):
                errs.append("publish_at: must be an RFC3339 datetime"
                            " (e.g. 2026-12-25T15:00:00Z)")
    kids = metadata.get("self_declared_made_for_kids")
    if kids is not None and not isinstance(kids, bool):
        errs.append("self_declared_made_for_kids: must be a boolean")
    language = metadata.get("language")
    if language is not None and (not isinstance(language, str)
                                 or len(language) < 2 or len(language) > 10):
        errs.append("language: must be an ISO language tag (e.g. 'en')")
    return errs


class YouTubeAdapter(DistributionAdapter):
    platform = "youtube"

    def __init__(self, settings: Settings):
        self.settings = settings
        self.tokens = CredentialStore(settings)
        self.chunk_size = settings.upload_chunk_mb * 1024 * 1024

    # -- capabilities -------------------------------------------------------------
    def capabilities(self) -> dict:
        return {
            "metadata_validation": True,
            "resumable_upload": True,
            "processing_tracking": True,
            "thumbnail_upload": True,
            "manual_mode": True,
        }

    # -- OAuth (operator-initiated) -------------------------------------------------
    def configured(self) -> bool:
        path = self.settings.youtube_client_secrets_path
        return bool(path) and Path(path).is_file()

    def authorization_url(self, *, redirect_uri: str | None = None) -> str:
        """Build the consent-screen URL for the youtube.upload scope. The
        state is remembered for the matching completion call (CSRF guard)."""
        client = load_client_config(self.settings)
        state = secrets.token_urlsafe(24)
        _PENDING_OAUTH_STATE[state] = time.time() + OAUTH_STATE_TTL_SECONDS
        params = {
            "client_id": client["client_id"],
            "redirect_uri": redirect_uri or self.settings.youtube_oauth_redirect_uri,
            "response_type": "code",
            "scope": YOUTUBE_UPLOAD_SCOPE,
            "access_type": "offline",   # refresh token is required
            "prompt": "consent",
            "include_granted_scopes": "true",
            "state": state,
        }
        return f"{AUTHORIZATION_ENDPOINT}?{urlencode(params)}"

    def consume_oauth_state(self, state: str) -> None:
        issued = _PENDING_OAUTH_STATE.pop(state, None)
        if issued is None or issued < time.time():
            raise errors.DistributionOAuthError(
                "the authorization state is unknown or expired; start the"
                " authorization again")

    def complete_authorization(self, code: str, *, redirect_uri: str | None = None,
                               account_label: str = "primary") -> dict:
        """Exchange the authorization code for tokens (refresh token always
        returned for installed apps) and store them in the credential store.
        Returns public account info only - tokens stay in the store."""
        client = load_client_config(self.settings)
        httpx = _httpx()
        try:
            response = httpx.post(TOKEN_ENDPOINT, data={
                "code": code,
                "client_id": client["client_id"],
                "client_secret": client["client_secret"],
                "redirect_uri": redirect_uri or self.settings.youtube_oauth_redirect_uri,
                "grant_type": "authorization_code",
            }, timeout=30)
        except httpx.HTTPError as exc:
            raise PlatformAdapterError(
                "NETWORK_ERROR", f"token endpoint unreachable: {exc}") from exc
        if response.status_code != 200:
            # error payloads from the token endpoint carry no credentials
            raise errors.DistributionOAuthError(
                f"token exchange failed (HTTP {response.status_code});"
                " the grant was not accepted")
        payload = response.json()
        tokens = {
            "access_token": payload["access_token"],
            "refresh_token": payload.get("refresh_token"),
            "expires_at": time.time() + int(payload.get("expires_in", 3600)),
            "scope": payload.get("scope", YOUTUBE_UPLOAD_SCOPE),
        }
        account_id = f"yt_{uuid.uuid4().hex[:12]}"
        self.tokens.set("youtube", account_id, tokens)
        profile = self.fetch_channel(account_id)
        return {"account_id": account_id, "label": account_label, **profile}

    def fetch_channel(self, account_id: str) -> dict:
        """Public channel identity via channels.list?mine=true (1 quota unit);
        used to label the connected account. Failures degrade gracefully."""
        httpx = _httpx()
        try:
            access = self._access_token(account_id)
            response = httpx.get(CHANNELS_ENDPOINT, params={
                "part": "snippet", "mine": "true"},
                headers={"Authorization": f"Bearer {access}"}, timeout=30)
        except PlatformAdapterError:
            return {"channel_id": None, "channel_title": None}
        except httpx.HTTPError:
            return {"channel_id": None, "channel_title": None}
        if response.status_code != 200:
            return {"channel_id": None, "channel_title": None}
        items = response.json().get("items", [])
        if not items:
            return {"channel_id": None, "channel_title": None}
        snippet = items[0].get("snippet", {})
        return {"channel_id": items[0].get("id"),
                "channel_title": snippet.get("title")}

    def disconnect(self, account_id: str) -> None:
        """Remove stored tokens; best-effort server-side revocation. The
        account row itself is updated by the service."""
        tokens = self.tokens.get("youtube", account_id)
        refresh = (tokens or {}).get("refresh_token")
        if refresh:
            try:
                httpx = _httpx()
                httpx.post(REVOKE_ENDPOINT,
                           params={"token": refresh}, timeout=15)
            except Exception:
                pass  # local removal proceeds regardless
        self.tokens.delete("youtube", account_id)

    # -- tokens --------------------------------------------------------------------
    def _access_token(self, account_id: str | None) -> str:
        tokens = self.tokens.get("youtube", account_id or "default")
        if not tokens or not tokens.get("access_token"):
            raise PlatformAuthExpired(
                "AUTH_EXPIRED",
                "no stored authorization for this account; connect it first")
        if tokens.get("expires_at", 0) > time.time() + TOKEN_EXPIRY_MARGIN_SECONDS:
            return tokens["access_token"]
        refresh = tokens.get("refresh_token")
        if not refresh:
            raise PlatformAuthExpired(
                "AUTH_EXPIRED", "stored authorization expired without a"
                " refresh token; connect the account again")
        client = load_client_config(self.settings)
        httpx = _httpx()
        try:
            response = httpx.post(TOKEN_ENDPOINT, data={
                "client_id": client["client_id"],
                "client_secret": client["client_secret"],
                "refresh_token": refresh,
                "grant_type": "refresh_token",
            }, timeout=30)
        except httpx.HTTPError as exc:
            raise PlatformAdapterError(
                "NETWORK_ERROR", f"token endpoint unreachable: {exc}") from exc
        if response.status_code != 200:
            reason = ""
            try:
                reason = response.json().get("error", "")
            except Exception:
                pass
            if reason == "invalid_grant" or response.status_code in (400, 401, 403):
                raise PlatformAuthExpired(
                    "AUTH_EXPIRED",
                    "refresh token rejected by Google (revoked or expired);"
                    " reconnect the account", reason=reason)
            raise PlatformAdapterError(
                "ADAPTER_ERROR", f"token refresh failed (HTTP {response.status_code})")
        payload = response.json()
        tokens = {
            **tokens,
            "access_token": payload["access_token"],
            "expires_at": time.time() + int(payload.get("expires_in", 3600)),
            # some responses omit refresh_token; the stored one stays valid
            "refresh_token": payload.get("refresh_token", refresh),
        }
        self.tokens.set("youtube", account_id or "default", tokens)
        return tokens["access_token"]

    def tokens_present(self, account_id: str | None) -> bool:
        try:
            tokens = self.tokens.get("youtube", account_id or "default")
        except errors.AVPError:
            return False
        return bool(tokens and tokens.get("access_token"))

    # -- account status --------------------------------------------------------------
    def account_status(self, account_id: str | None) -> dict:
        if not self.configured():
            return {"state": "NOT_CONFIGURED", "configured": False,
                    "detail": "no OAuth client configuration on the host"
                              " (AVP_YOUTUBE_CLIENT_SECRETS_PATH); the"
                              " local/manual workflow remains available"}
        if not self.tokens_present(account_id):
            return {"state": "NOT_CONNECTED", "configured": True,
                    "detail": "no stored authorization; connect the account"
                              " to enable live uploads"}
        return {"state": "CONNECTED", "configured": True,
                "detail": "stored authorization available"}

    # -- metadata validation ------------------------------------------------------------
    def validate_metadata(self, metadata: dict) -> list[str]:
        return validate_youtube_metadata(metadata)

    # -- preflight ------------------------------------------------------------------------
    def preflight(self, *, metadata: dict, output_path: Path,
                  account_id: str | None) -> dict:
        blockers: list[str] = []
        warnings: list[str] = []
        errors_ = self.validate_metadata(metadata)
        blockers.extend(errors_)
        if not output_path.is_file():
            blockers.append(f"output file missing: {output_path}")
        elif output_path.stat().st_size == 0:
            blockers.append("output file is empty (0 bytes)")
        status = self.account_status(account_id)
        if status["state"] in ("NOT_CONFIGURED", "NOT_CONNECTED"):
            blockers.append(
                f"YouTube account {status['state']}: {status['detail']}"
                " (use the manual export path or connect the account)")
        elif status["state"] == "CONNECTED":
            warnings.append("live upload will consume YouTube upload quota;"
                            " verify remaining quota in the Google Cloud console")
        if (metadata.get("thumbnail_asset_id") is None):
            warnings.append("no thumbnail selected; YouTube will use an"
                            " auto-generated frame")
        suffix = output_path.suffix.lower().lstrip(".")
        if suffix and suffix not in {"mp4", "mov", "mpegts", "m4v"}:
            warnings.append(f"container .{suffix} is unusual for YouTube"
                            " uploads; MP4 (H.264/AAC) is the safe default")
        return {"blockers": blockers, "warnings": warnings}

    # -- upload (resumable protocol) -------------------------------------------------------
    def _video_resource(self, metadata: dict) -> dict:
        snippet: dict = {"title": (metadata.get("title") or "").strip()}
        if metadata.get("description"):
            snippet["description"] = metadata["description"]
        tags = [t.strip() for t in (metadata.get("tags") or []) if t.strip()]
        if tags:
            snippet["tags"] = tags
        if metadata.get("category_id"):
            snippet["categoryId"] = metadata["category_id"]
        if metadata.get("language"):
            snippet["defaultLanguage"] = metadata["language"]
        status: dict = {"privacyStatus": metadata.get("privacy_status") or "private"}
        if metadata.get("self_declared_made_for_kids") is not None:
            status["selfDeclaredMadeForKids"] = \
                metadata["self_declared_made_for_kids"]
        if metadata.get("publish_at"):
            status["publishAt"] = metadata["publish_at"]
        return {"snippet": snippet, "status": status}

    def _classify_put_failure(self, response) -> PlatformAdapterError:
        try:
            payload = response.json()
        except Exception:
            payload = None
        if response.status_code in (401, 403):
            return classify_http_failure(response.status_code, payload)
        return classify_http_failure(response.status_code, payload)

    def _drive_chunks(self, httpx, session_uri: str, access: str,
                      output_path: Path, start_offset: int, total_bytes: int,
                      on_progress) -> dict:
        """PUT the file from start_offset; returns the completion resource.
        Raises classified adapter errors (never bare network exceptions)."""
        uploaded = start_offset
        with open(output_path, "rb") as handle:
            handle.seek(start_offset)
            while uploaded < total_bytes:
                chunk = handle.read(min(self.chunk_size, total_bytes - uploaded))
                end = uploaded + len(chunk) - 1
                headers = {
                    "Authorization": f"Bearer {access}",
                    "Content-Range": f"bytes {uploaded}-{end}/{total_bytes}",
                    "Content-Length": str(len(chunk)),
                }
                try:
                    response = httpx.put(session_uri, content=chunk,
                                         headers=headers, timeout=httpx.Timeout(
                                             30, read=300, write=300))
                except httpx.HTTPError as exc:
                    if uploaded >= total_bytes:
                        raise PlatformOutcomeUnknown(
                            session_uri, uploaded,
                            f"connection lost after the final chunk: {exc}")
                    raise PlatformUploadInterrupted(
                        session_uri, uploaded,
                        f"connection lost during upload: {exc}")
                if response.status_code in (200, 201):
                    try:
                        resource = response.json()
                    except Exception:
                        raise PlatformOutcomeUnknown(
                            session_uri, total_bytes,
                            "upload endpoint answered without a parsable"
                            " video resource")
                    on_progress and on_progress(total_bytes)
                    return resource
                if response.status_code == 308:
                    served = parse_range_end(response.headers.get("Range"))
                    uploaded = served if served is not None else end + 1
                    on_progress and on_progress(uploaded)
                    continue
                raise self._classify_put_failure(response)
            # all bytes sent; if the server never answered the final PUT the
            # loop above already raised OUTCOME_UNKNOWN
        raise PlatformAdapterError(
            "ADAPTER_ERROR", "upload loop exited without a completion response")

    def start_upload(self, *, output_path: Path, metadata: dict,
                     account_id: str | None,
                     on_progress=None) -> dict:
        httpx = _httpx()
        access = self._access_token(account_id)
        total_bytes = output_path.stat().st_size
        resource = self._video_resource(metadata)
        headers = {
            "Authorization": f"Bearer {access}",
            "Content-Type": "application/json; charset=UTF-8",
            "X-Upload-Content-Length": str(total_bytes),
            "X-Upload-Content-Type": "video/mp4",
        }
        try:
            response = httpx.post(
                f"{UPLOAD_INITIATE_ENDPOINT}?uploadType=resumable&part=snippet,status",
                json=resource, headers=headers,
                timeout=httpx.Timeout(30, read=120, write=120))
        except httpx.HTTPError as exc:
            raise PlatformAdapterError(
                "NETWORK_ERROR", f"upload initiation failed: {exc}")
        if response.status_code != 200:
            raise self._classify_put_failure(response)
        session_uri = response.headers.get("Location")
        if not session_uri:
            raise PlatformAdapterError(
                "ADAPTER_ERROR", "upload initiation returned no session URI")
        done = self._drive_chunks(httpx, session_uri, access, output_path,
                                  0, total_bytes, on_progress)
        return {"video_id": done.get("id"), "session_uri": session_uri,
                "response": done}

    def _query_session(self, httpx, session_uri: str, access: str,
                       total_bytes: int) -> tuple[str, dict | None, int | None]:
        """Status query: empty PUT with Content-Range bytes */total.
        Returns (kind, resource, bytes_received) where kind is
        'partial' | 'completed' | 'gone'."""
        headers = {
            "Authorization": f"Bearer {access}",
            "Content-Range": f"bytes */{total_bytes}",
            "Content-Length": "0",
        }
        try:
            response = httpx.put(session_uri, headers=headers,
                                 timeout=httpx.Timeout(30, read=120, write=120))
        except httpx.HTTPError:
            raise PlatformAdapterError(
                "NETWORK_ERROR", "session status query failed; try again")
        if response.status_code in (200, 201):
            try:
                return "completed", response.json(), total_bytes
            except Exception:
                raise PlatformOutcomeUnknown(
                    session_uri, total_bytes,
                    "session query answered without a parsable video resource")
        if response.status_code == 308:
            received = parse_range_end(response.headers.get("Range"))
            return "partial", None, received if received is not None else 0
        if response.status_code in (404, 410):
            return "gone", None, None
        raise self._classify_put_failure(response)

    def resume_upload(self, *, session_uri: str, output_path: Path,
                      bytes_already_uploaded: int, metadata: dict,
                      account_id: str | None, on_progress=None) -> dict:
        httpx = _httpx()
        access = self._access_token(account_id)
        total_bytes = output_path.stat().st_size
        kind, resource, received = self._query_session(
            httpx, session_uri, access, total_bytes)
        if kind == "completed":
            return {"video_id": (resource or {}).get("id"),
                    "session_uri": session_uri, "response": resource}
        if kind == "gone":
            raise PlatformAdapterError(
                "SESSION_EXPIRED",
                "the resumable session no longer exists; the upload never"
                " completed - a fresh upload is safe")
        offset = max(bytes_already_uploaded, received or 0)
        on_progress and on_progress(offset)
        done = self._drive_chunks(httpx, session_uri, access, output_path,
                                  offset, total_bytes, on_progress)
        return {"video_id": done.get("id"), "session_uri": session_uri,
                "response": done}

    def reconcile(self, *, session_uri: str, total_bytes: int) -> dict:
        httpx = _httpx()
        access = self._access_token(None)  # same single operator account
        kind, resource, received = self._query_session(
            httpx, session_uri, access, total_bytes)
        if kind == "completed":
            return {"completed": True, "video_id": (resource or {}).get("id"),
                    "bytes_uploaded": total_bytes}
        if kind == "gone":
            return {"session_gone": True}
        return {"completed": False, "bytes_uploaded": received or 0}

    # -- publication tracking ----------------------------------------------------------------
    def publication_status(self, *, video_id: str,
                           account_id: str | None) -> dict:
        httpx = _httpx()
        access = self._access_token(account_id)
        response = httpx.get(VIDEOS_ENDPOINT, params={
            "part": "status,processingDetails,snippet", "id": video_id},
            headers={"Authorization": f"Bearer {access}"}, timeout=30)
        if response.status_code != 200:
            raise self._classify_put_failure(response)
        items = response.json().get("items", [])
        if not items:
            return {"video_id": video_id, "found": False,
                    "detail": "video not visible to this credential yet"}
        item = items[0]
        status = item.get("status", {})
        processing = item.get("processingDetails", {})
        snippet = item.get("snippet", {})
        return {
            "video_id": video_id,
            "found": True,
            "video_url": video_url_for(video_id),
            "upload_status": status.get("uploadStatus"),
            "processing_status": processing.get("processingStatus"),
            "privacy_status": status.get("privacyStatus"),
            "publish_at": status.get("publishAt"),
            "title": snippet.get("title"),
            "rejection_reason": status.get("failureReason")
            or status.get("rejectionReason"),
        }

    def set_thumbnail(self, *, video_id: str, thumbnail_path: Path,
                      account_id: str | None) -> dict:
        httpx = _httpx()
        access = self._access_token(account_id)
        data = thumbnail_path.read_bytes()
        mime = "image/jpeg" if thumbnail_path.suffix.lower() in (".jpg", ".jpeg") \
            else "image/png"
        response = httpx.post(
            THUMBNAIL_ENDPOINT, params={"videoId": video_id},
            content=data, headers={
                "Authorization": f"Bearer {access}",
                "Content-Type": mime,
            }, timeout=httpx.Timeout(30, read=120, write=120))
        if response.status_code != 200:
            raise self._classify_put_failure(response)
        return {"thumbnail_set": True, "video_id": video_id}
