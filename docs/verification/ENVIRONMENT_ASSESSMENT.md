# ENVIRONMENT ASSESSMENT

**Status:** M0 deliverable, submitted for owner review.
**Method:** direct measurement in the build environment (2026-11-29) + verification checklist for the owner's production host. The build environment where this M0 package was prepared is **not** the production host; production-host figures are to be produced by running `scripts/environment_check.py` (read-only, no API calls, no config changes).

---

## 1. Build environment — measured (evidence)

| Component | Measured | Assessment |
|---|---|---|
| OS | Linux x86_64, kernel 5.10 | Compatible with the target stack |
| Python | 3.12.16 | Meets the 3.12+ requirement; sqlite3 stdlib module present (SQLite 3.53.1) |
| FFmpeg / ffprobe | 7.1.5 (+ libx264 and AAC encoders present) | Meets requirement; suitable for assembly, mixing, subtitles, checksumming. Verified by `scripts/environment_check.py` run on 2026-11-29 (probe output also exercises DNS reachability to Gemini API, Fish Audio, Notion, YouTube hosts — all resolvable). |
| Git | 2.47.3 | OK |
| Node.js | v24.22.3 | Sufficient for self-hosted n8n if required here |
| sqlite3 CLI | Not installed | Non-blocking: application uses the Python stdlib driver; CLI is optional tooling |
| Docker | Not installed | Not required for M0; needed only if the owner chooses Docker-based n8n on the host |
| n8n | Not installed here | Expected — orchestration belongs on the production host; deployment assessed in §3 |
| Resources | 2 vCPU, 4.1 GiB RAM, ~8 GB free disk | Adequate for documentation work; **not** the sizing basis for production rendering |

Conclusion: the approved technology direction (Python + FFmpeg + SQLite + n8n + Notion + provider APIs) is technically coherent and the toolchain versions align. No blocking incompatibility found.

## 2. Production-host requirements matrix

| Requirement | Minimum | Purpose | Verification |
|---|---|---|---|
| OS | Linux (or macOS/Windows with Python) | Host for service, n8n, rendering | probe `platform` |
| Python | 3.12+ | Application layer | probe version |
| FFmpeg + ffprobe | 6.x+ (7.x preferred), with libx264 + AAC encoders | Rendering, inspection | probe version + encoders |
| SQLite | stdlib module (bundled with Python) | Production database | probe import |
| Node.js | 20 LTS+ | n8n runtime (unless Docker) | probe version |
| n8n | Recent stable, self-hosted | Orchestration | probe presence/port; owner installs if absent |
| Disk | ≥ 50 GB free for MVP media | Storage (raw clips, renders, working files) | probe free space |
| RAM | ≥ 8 GB practical | FFmpeg renders + n8n + service | probe total |
| Network | Outbound HTTPS | Provider APIs, Notion, YouTube | probe DNS reachability (no API calls) |

Action required from the owner before M1: run `python3 scripts/environment_check.py` on the production host and share the JSON output. It is read-only and makes no external API calls.

## 3. External service prerequisites (owner-held accounts; none required for M0 approval)

| Service | Purpose | Notes from verification (2026-11-29) |
|---|---|---|
| Gemini API key (paid tier) | Automated visual generation | `gemini-omni-1.1-flash` is the GA video model; Veo 3.1 preview retired 2026-10-22 in Gemini API. Re-verify model IDs/prices/regions at M3. |
| Google Cloud project + OAuth client | YouTube Data API v3 publishing | Default quota 2026: 100 `videos.insert` calls/day (dedicated bucket), 100 `search.list`, 10,000 units general; `videos.update`/`thumbnails.set` 50 units each. OAuth app verification required for production use. |
| Fish Audio account + API key | Narration/dialogue TTS | Models `s2.1-pro` (production) / `s2.1-pro-free` (free testing); word timestamps via SDK; zero-shot cloning supported. |
| Notion workspace + API integration | Editorial control desk | Free tier sufficient; integration token held in `.env`. |
| n8n instance | Orchestration | Self-hosted on production host (owner install); persisted workflow state required. |
| Music/SFX sources | Licensed audio | License metadata mandatory before asset validation (blueprint §21). |

**No paid subscriptions have been created and no API keys have been requested by the agent** (blueprint §28 constraint). Account creation and key provisioning are owner actions, needed at the M3 boundary at the earliest.

## 4. Deployment model recommendation (blueprint M0 task 3)

**Local-first, single host** (owner's machine): Python service + n8n + SQLite + local media storage together; provider APIs are the only external dependencies. Rationale: one operator, small media volumes at MVP, fastest feedback, zero infrastructure spend. The storage and database abstractions keep a later move to cloud/object storage and PostgreSQL a contained migration rather than a rewrite. Hybrid elements (cloud AI generation, Notion, YouTube) are already external by design.

## 5. Environment risks and actions

| Item | Status | Action |
|---|---|---|
| Production host unmeasured | Open | Owner runs the probe script before M1 |
| n8n not yet deployed anywhere measured | Open | Owner installs (Docker or Node) on host; persisted state required; verify webhook + wait behaviour for the review gate |
| YouTube OAuth app verification | Deferred to M6 prep | Owner-initiated; not blocking M1–M5 |
| Veo/Gemini model volatility | Managed by ADR-003 | Re-verify at M3 implementation; adapter isolates changes |
| Region availability of Google video models | To confirm at M3 | Check official region docs before first paid call |
