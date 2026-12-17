# YouTube credentials setup (P4 distribution)

This guide configures the **free, official** path for live YouTube uploads
from the Studio. Everything here uses the free-tier YouTube Data API — no
paid services, no subscriptions. Until this setup is complete, the
distribution workflow runs in local/manual mode (prepare, metadata,
preflight, confirm, package export and manual-publication recording all
work without credentials).

## 1. What you need before starting

- A Google account that owns (or manages) the target YouTube channel.
- Python 3.12+ with the repository's `requirements.txt` installed
  (`httpx` is included; `pip install keyring` is optional but recommended
  so tokens land in your OS keyring instead of the file fallback).

## 2. Create the Google Cloud project and enable the API

1. Go to <https://console.cloud.google.com/> and create a project (e.g.
   "personal-studio-publisher"). Free tier; no billing required.
2. Open **APIs & Services → Library**, search for **YouTube Data API v3**
   and press **Enable**.
3. Check the **Quotas** page for the enabled API. Default allocations are
   published there (roughly 100 uploads/day on the dedicated upload bucket;
   standard endpoints share the daily unit allocation; quotas reset at
   midnight Pacific Time). If a test upload reports `quotaExceeded`, wait
   for the reset — the Studio classifies this as `QUOTA_EXCEEDED` and
   never auto-retries.

## 3. Configure the Google Auth Platform app (consent screen)

Console pages now live under **APIs & Services → Google Auth Platform**
(Branding / Audience / Data access / Clients):

1. **Branding**: app name (e.g. "Personal Studio Publisher"), your user
   support email and developer contact. No homepage or domain is needed
   for personal use.
2. **Audience**: User type **External**; add your own Google account as a
   test user.
3. **Data access**: add the scope
   `https://www.googleapis.com/auth/youtube.upload`.
4. Publishing status: the reliable choice for a single-operator studio is
   **Publish app** (stay unverified). With sensitive scopes users then see
   the "Google hasn't verified this app" warning at consent (continue via
   **Advanced → Go to <app>**), but refresh tokens stay valid. If you
   instead leave the app in **Testing** status, note that Google expires
   refresh tokens **7 days after consent** for sensitive scopes, so the
   account would need weekly reconnecting. Formal verification is never
   required for personal use.

## 4. Create the OAuth client (Web application)

Use client type **Web application** — not Desktop. The Studio's callback
is a fixed endpoint of the running FastAPI service and the token exchange
is a standard confidential authorization-code exchange: exactly Google's
web-application client profile. Desktop clients offer no "Authorized
redirect URIs" field in the console at all, so the callback URI below
cannot be registered on them.

1. **Google Auth Platform → Clients → Create client**, application type
   **Web application**.
2. Under **Authorized redirect URIs** add EXACTLY (Google enforces exact
   matching of scheme, case and trailing slash; `http://localhost` is the
   documented exception to the HTTPS-only rule):

   ```
   http://localhost:8000/distribution/youtube/oauth/callback
   ```

   If you run uvicorn on another port/host, register that exact origin and
   set `AVP_YOUTUBE_OAUTH_REDIRECT_URI` accordingly.
3. Create the client, then **Download JSON** and store it somewhere
   private on the host, e.g. `C:\avp\client_secret.json` (Windows) or
   `/secure/avp/client_secret.json` (Linux/macOS). The download contains
   a `"web": { ... }` section — the Studio's loader accepts both `web`
   and `installed` shapes. This file is read at use time — never commit
   it, never put it in the repository.

## 5. Point the service at the configuration

Set environment variables (e.g. in your private `.env` — `.env` is
gitignored; see `.env.example` for all P4 variables):

```bash
AVP_YOUTUBE_CLIENT_SECRETS_PATH=C:\avp\client_secret.json   # Windows path; Linux/macOS e.g. /secure/avp/client_secret.json
AVP_YOUTUBE_OAUTH_REDIRECT_URI=http://localhost:8000/distribution/youtube/oauth/callback
AVP_CREDENTIALS_STORE=auto          # keyring when available, else chmod-600 file store
AVP_DISTRIBUTION_CREDENTIALS_DIR=data/credentials
```

On Windows, either keep the repo-root `.env` file (gitignored), set the
values for the current PowerShell session with
`$env:AVP_YOUTUBE_CLIENT_SECRETS_PATH = "C:\avp\client_secret.json"`, or
persist them for all future terminals with
`setx AVP_YOUTUBE_CLIENT_SECRETS_PATH "C:\avp\client_secret.json"`.

Restart the service. The Studio Distribution tab now shows YouTube as
configured and offers **Connect YouTube account**.

## 6. Connect the account (operator action)

1. Open the Studio → production → **Distribution** tab → **Destination
   account** → **Connect YouTube account**. A Google consent page opens;
   if the app is published unverified, choose **Advanced → Go to <app
   name> (unsafe)** first — this is your own project and you are its only
   user. Approve the `youtube.upload` grant for your channel.
2. Google redirects back to the Studio; the account appears as CONNECTED.
   Tokens (refresh/access) are stored **only** in the local credential
   store — never in the SQLite database, never in logs, never in API
   responses. **Disconnect** deletes the stored tokens and revokes the
   grant server-side (best effort).
3. If authorization expires later (`AUTH_EXPIRED`), reconnect the account;
   the failed upload stays recorded and can be retried after reconnecting.

## 7. First live test — keep it private or unlisted

1. Open an APPROVED production's Distribution tab, prepare a distribution
   package, and set **Privacy status: Private** (or Unlisted) in the
   metadata editor.
2. Run **preflight** (should be PASSED), **Confirm publishing settings**,
   review the exact summary, then **Initiate upload**.
3. Watch the progress; when the video id and URL appear, verify in
   **YouTube Studio** that the video is exactly as expected (title,
   privacy, file) before ever considering a public upload.
4. Note honestly: a live test upload under your own credentials is the
   only thing that can turn "live publishing verified" from unverified to
   verified. Until that has happened, the repository's documentation says
   exactly that.

## 8. Manual mode (no credentials, nothing to configure)

The Distribution tab also supports a fully local workflow:

1. Prepare + preflight + **Confirm publishing settings** (preflight will
   show the credential blocker — acknowledged by confirming).
2. **Export manual package**: the Studio writes a package JSON containing
   the verified output file path + sha256, the exact metadata and
   step-by-step instructions.
3. Upload the file yourself via <https://studio.youtube.com> following the
   package, then **Record manual publication** with the resulting video
   URL. The Studio records it with upload status `UNVERIFIED` — without
   credentials the platform status cannot be checked, and the history
   says so.

## 9. Troubleshooting

| Symptom | Meaning | What to do |
|---|---|---|
| `DISTRIBUTION_UPLOAD_REFUSED: preflight has not passed` | blockers listed in the preflight panel | fix the blockers (credentials, metadata) and re-run preflight |
| attempt INTERRUPTED | connection dropped mid-upload | **Retry** resumes the same resumable session from the recorded offset |
| attempt OUTCOME_UNKNOWN | final chunk's response was lost | **Reconcile with platform** first; retry is refused until reconciled |
| FAILED `SESSION_EXPIRED` | the resumable session expired (uploads never completed) | safe to **Retry** (fresh upload) |
| FAILED `QUOTA_EXCEEDED` | project upload quota exhausted | wait for the midnight PT reset; check console quotas |
| FAILED `AUTH_EXPIRED` | refresh token rejected | reconnect the account |
| FAILED `PLATFORM_REJECTED` | metadata/policy problem | correct the metadata, prepare a new distribution |
| consent page shows `redirect_uri_mismatch` | the console redirect URI is not byte-identical to the configured one | make the **Authorized redirect URIs** entry exactly equal `AVP_YOUTUBE_OAUTH_REDIRECT_URI` (scheme, port, path, no trailing slash) |
