# Distribution architecture (P4 / M6)

Owner-authorized P4 adds the first publishing capability to the Personal
Studio: an approved render goes through a controlled distribution lifecycle
to YouTube. This document records the architectural decisions and boundaries.
The operator-facing setup lives in `docs/setup/YOUTUBE_CREDENTIALS.md`.

## 1. Lifecycle

    Approved render → Distribution preparation → Metadata → Preflight →
    Operator confirmation → Upload → Publication tracking

The four safety-relevant actions are deliberately separate (P4 directive §9):

1. **Approving a render** — the P3 approval system (unchanged); binds render
   id + identity + output checksum.
2. **Preparing the distribution package** — `POST /jobs/{id}/distributions`;
   binds the EXACT approved render, re-runs the P3 consumption-time
   verification (re-hash of the actual output bytes), validates metadata,
   refuses duplicates.
3. **Confirming the publishing settings** — `POST .../confirm`; requires a
   preflight run on the current metadata revision; locks the metadata.
4. **Initiating the upload** — `POST .../initiate-upload`; requires
   CONFIRMED + preflight PASSED; performs the real external upload.

No automatic upload follows approval; no automatic public publication
exists (privacy status is operator-selected and confirmed); no hidden
retries exist.

## 2. Separation from the production workflow

- Distribution rows live in new tables (migration 0008); the production
  tables are untouched.
- **Publishing never changes production job state.** After P3 approval the
  job sits in APPROVED/APPROVAL_VERIFIED; distribution keeps it there.
  The approved state machine's PUBLISH-stage rows (UPLOAD_PENDING →
  UPLOADING → UPLOADED_PRIVATE → SCHEDULED/PUBLISHED) remain reserved for a
  later milestone: they have no failure-safe backward transitions, so
  driving them from a publishing lifecycle could strand a completed
  production after a failed upload — exactly what P4 forbids.
- A publishing failure is recorded on `distribution_jobs` +
  `distribution_upload_attempts` and is visible in the Studio; the
  production remains a completed, valid record.

## 3. Eligibility gate (reuses P3, adds nothing parallel)

A distribution consumes one exact approved render. At prepare and at
preflight the service:

1. requires an ACTIVE approval row for the render;
2. checks the binding matches (render_identity, output_sha256);
3. calls `ApprovalService.verify(approval_id)` — the P3 consumption-time
   gate that re-hashes the actual output file; a mismatch or missing file
   invalidates the approval and refuses the distribution.

A newer render never inherits an older render's approval (P3 invalidates
prior approvals at the render success boundary); an invalidated approval can
never start an upload.

## 4. Adapter boundary

`avp.distribution.base.DistributionAdapter` is a small abstract contract:

- `configured()` / `account_status()` — credential + account posture
- `validate_metadata()` — pure platform-specific validation
- `preflight()` — platform-side blockers/warnings
- `start_upload()` / `resume_upload()` — resumable upload with progress
  callback; classified failures only
- `reconcile()` — resolve an unknown outcome against the platform
- `publication_status()` / `set_thumbnail()` — post-upload tracking

There is deliberately **no registry, no plugin framework** (P4 directive
§6). The extension seam is the adapter-factory callable injected into
`DistributionService`; `default_adapter_factory` resolves `youtube` today.
Adding another destination later means implementing the adapter and
extending that one factory — no speculative adapters are built now.

### Error classification

Every adapter failure carries an error code with retry semantics
(`base.ERROR_CODES`):

| Code | Retry semantics | Meaning |
|---|---|---|
| UPLOAD_INTERRUPTED / NETWORK_ERROR | resume | session URI kept; continue from recorded offset |
| OUTCOME_UNKNOWN | reconcile | the platform must be asked before any second upload |
| SESSION_EXPIRED | fresh | the session is provably gone; nothing durable transferred |
| QUOTA_EXCEEDED / RATE_LIMITED / AUTH_EXPIRED / AUTH_REVOKED / PLATFORM_REJECTED / ADAPTER_NOT_CONFIGURED / ADAPTER_ERROR | manual | operator action required first |

## 5. Persistence (migration 0008, additive)

- `distribution_accounts` — public account references (channel id/title,
  OAuth state). **Tokens never live here or anywhere in the database.**
- `distribution_jobs` — one intended publication; binding columns
  (render_id, render_identity, output_sha256, approval_id, platform) are
  trigger-immutable; lifecycle columns move forward:
  READY → CONFIRMED → UPLOADING → PROCESSING → COMPLETED (+ FAILED /
  CANCELLED). A partial unique index enforces one live distribution per
  (render, platform).
- `distribution_metadata_revisions` — append-only metadata history
  (revision_no, canonical metadata sha256, validation snapshot). A
  COMPLETED distribution with the same metadata hash blocks an exact
  duplicate publication; a new revision is a new intended publication.
- `distribution_upload_attempts` — append-only attempt history
  (UPLOADING / INTERRUPTED / OUTCOME_UNKNOWN / COMPLETED / FAILED) with
  the resumable session URI and byte offsets; at most one in-flight or
  unresolved attempt per distribution (partial unique index). Retries
  APPEND attempts; evidence is never overwritten or deleted.

All lifecycle changes are audited through the M1 append-only event log
(`distribution_prepare`, `distribution_preflight`, `distribution_confirm`,
`distribution_upload_start`, `distribution_upload_complete`,
`distribution_upload_interrupted`, `distribution_upload_unknown`,
`distribution_upload_failed`, `distribution_retry`,
`distribution_reconcile`, `distribution_publication_refresh`,
`distribution_cancel`, `distribution_export`,
`distribution_manual_publication`, `distribution_oauth_*`).

## 6. YouTube adapter

Implemented over the **official** YouTube Data API v3 REST endpoints with
httpx (no scraping, no browser automation, no unofficial wrappers):

- OAuth 2.0 installed-application flow for the `youtube.upload` scope;
  authorization URL via `accounts.google.com`, token exchange + refresh via
  `oauth2.googleapis.com`, loopback redirect served by the canonical
  FastAPI app (`GET /distribution/youtube/oauth/callback`), server-side
  revocation on disconnect (best effort).
- Resumable upload protocol for `videos.insert` (uploadType=resumable):
  session initiation with `X-Upload-Content-*` headers, chunked PUTs with
  `Content-Range` (256 KiB-aligned chunks), 308 Resume Incomplete handling,
  status queries via `Content-Range: bytes */N`, expired-session (404/410)
  detection, completion resource parsing. If the final chunk's response is
  lost, the attempt is recorded OUTCOME_UNKNOWN — reconciliation queries
  the session; an expired session means the upload never completed, so a
  fresh upload is safe.
- Publication tracking via `videos.list?part=status,processingDetails`:
  `uploadStatus` (uploaded/processed/rejected/failed) and
  `processingStatus` (processing/succeeded/failed/terminated) stay DISTINCT
  facts. A completed upload request is not a publicly accessible video;
  COMPLETED means processed, and public accessibility is exactly the
  privacy status the operator confirmed.
- `thumbnails.set` support (registered THUMBNAIL assets, ≤2 MB), best
  effort — a thumbnail failure never fails the publication.

Quota posture: `videos.insert` draws on the dedicated upload quota
(default project limits are published in the Google Cloud console;
historically ~1,600 units against the 10,000 daily allocation and roughly
100 uploads/day); list/update calls consume the standard daily allocation.
Quota errors are classified QUOTA_EXCEEDED and never retried automatically.
Verify current numbers in your own console.

## 7. Credentials

- The Google Cloud OAuth client configuration ("client secrets" JSON) is an
  operator-supplied file referenced by `AVP_YOUTUBE_CLIENT_SECRETS_PATH`;
  it is read at use time and never copied into the database or logs.
- Refresh/access tokens live ONLY in the local credential store
  (`avp.distribution.credentials`): OS keyring via the `keyring` package
  when importable, otherwise a chmod-600 file store (fallback is logged).
  `AVP_CREDENTIALS_STORE=auto|keyring|file` overrides selection.
- Nothing is hardcoded; the M1 log/event redaction filter also applies; a
  regression test asserts tokens never reach the database.

## 8. Manual mode (no credentials required)

Without OAuth configuration the rest of the workflow stays useful:

- prepare, metadata revisions, preflight (BLOCKED with an explicit
  credential blocker), confirm, **export-package** (writes a package JSON
  with the verified file reference, checksum, exact metadata and
  step-by-step instructions to `storage_root/distribution/{id}/`), and
  **record-manual-publication** (records the operator-performed upload;
  upload status honestly UNVERIFIED — platform status cannot be checked
  without credentials, and `refresh-publication` refuses manual records).

## 9. Upload execution

`initiate-upload` creates the attempt row (so the Studio can poll) and
drives the upload on a daemon thread with its OWN SQLite connection;
progress (bytes uploaded) is persisted per chunk, so the Studio's
Distribution tab shows live progress. Tests run the same code path
synchronously behind the `distribution_background_uploads` app-state flag.

## 10. Testing

`tests/test_distribution_m6.py` runs the lifecycle over REAL FFmpeg renders
through the same HTTP endpoints the Studio calls, with a mocked adapter
implementing the documented contract. No test touches a real YouTube
account; no live publishing has been executed.
