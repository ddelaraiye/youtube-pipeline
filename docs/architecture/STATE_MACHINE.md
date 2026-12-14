# STATE MACHINE

**Status:** M0 deliverable, submitted for owner review.
**Scope:** production job lifecycle, transition rules, failure semantics, recovery, approval and publication integrity.

---

## 1. Distinguishing three kinds of status

| Kind | Stored in | Meaning |
|---|---|---|
| **Production job state** | `production_jobs.current_state` | Where the video is in its lifecycle. The only status that gates behaviour. |
| Stage | `production_jobs.current_stage` | Which pipeline stage the job is executing or awaiting. |
| Workflow execution status | `workflow_executions.status` | Whether an n8n run succeeded. Descriptive only — never gates publishing or review. |

An n8n workflow can succeed while the job remains in REVIEW_REQUIRED; a failed execution does not by itself change job state (blueprint §6.1).

## 2. States

| State | Meaning |
|---|---|
| `IDEA` | Captured, not yet researched |
| `RESEARCHING` | Research in progress |
| `SCRIPT_READY` | Script version exists and is operator-reviewable |
| `PLANNING` | Scene breakdown / manifest construction in progress |
| `ASSET_PRODUCTION` | Character/visual/audio/subtitle assets being produced; partially resumable |
| `RENDERING` | FFmpeg render running or queued |
| `QA` | Automated technical QA running |
| `REVIEW_REQUIRED` | Render + QA report delivered to Notion; human action required |
| `REVISION_REQUIRED` | Human requested changes; scoped revision pending |
| `APPROVED` | Human approval recorded for a specific render checksum |
| `APPROVAL_VERIFIED` | Approval re-verified against the exact file at publish pre-flight |
| `UPLOAD_PENDING` | Approved; upload authorised and queued |
| `UPLOADING` | Upload in progress |
| `UPLOADED_PRIVATE` | Upload succeeded; video private/unlisted on YouTube |
| `SCHEDULED` | Publish time set via API |
| `PUBLISHED` | Publicly available (verified via API, not assumed from upload success) |
| `CANCELLED` / `REJECTED` / `FAILED` / `ARCHIVED` | Terminal / exceptional states |

## 3. Transitions

| From | To | Trigger | Guard |
|---|---|---|---|
| IDEA | RESEARCHING | Intake accepted | — |
| RESEARCHING | SCRIPT_READY | Script version persisted | Research output stored |
| SCRIPT_READY | PLANNING | Operator accepts script | Script reviewed or owner-waived |
| PLANNING | ASSET_PRODUCTION | Manifest validated | Manifest validator pass |
| ASSET_PRODUCTION | RENDERING | All manifest assets VALIDATED/APPROVED | Dependency graph complete; no missing assets |
| RENDERING | QA | Render COMPLETE with checksum | Output file validated |
| QA | REVIEW_REQUIRED | QA passed | qa_reports.passed = true |
| QA | REVISION_REQUIRED | QA failed | Automated findings attached |
| REVIEW_REQUIRED | REVISION_REQUIRED | Human decision: revise | Revision notes recorded; affected set computed (DATA_MODEL §5) |
| REVIEW_REQUIRED | APPROVED | Human decision: approve | Review record binds render_id + sha256 |
| REVISION_REQUIRED | ASSET_PRODUCTION | Revision plan executed | Only affected assets in scope |
| REVISION_REQUIRED | RENDERING | Revision touched render inputs only (e.g. subtitles) | No asset regeneration needed |
| APPROVED | APPROVAL_VERIFIED | Publish pre-flight | Re-hashed file sha256 == approval sha256 |
| APPROVAL_VERIFIED | UPLOAD_PENDING | Owner-authorized publish action | Publication record created |
| UPLOAD_PENDING | UPLOADING | Upload started | upload_operation_key registered |
| UPLOADING | UPLOADED_PRIVATE | YouTube confirms upload | youtube_video_id stored |
| UPLOADED_PRIVATE | SCHEDULED | Schedule applied via API | API confirms |
| UPLOADED_PRIVATE / SCHEDULED | PUBLISHED | API confirms public availability | Never inferred from upload alone |
| Any active state | FAILED | Unrecoverable stage failure | Failure recorded; assets preserved |
| Any active state | CANCELLED | Owner decision | Work preserved |
| REJECTED | ARCHIVED | Owner decision | History retained |

Invalid transitions are rejected by the state machine and recorded as events (`BYPASS_BLOCKED`). Every accepted transition writes `state_transitions`.

## 4. Failure semantics

- A failed operation (provider error, render error, API error) is recorded on the operation record (`generation_jobs.status`, `renders.status`, `events`) with an error class (`TRANSIENT`/`PERMANENT`/`QUOTA`/`BUDGET`/`CAPABILITY`).
- **Job state does not silently change** because an operation failed: the job stays in its stage; retries and recovery act at the operation level.
- Completed work is never destroyed: assets, renders and checkpoints persist through failures (blueprint §6.1 rule 4).
- `FAILED` is entered only when the owner or an unrecoverable condition ends the job.

## 5. Recovery (P8)

1. **Checkpoints:** each stage completion writes a checkpoint (DATA_MODEL §7). The newest valid checkpoint is the resume point.
2. **Idempotency keys:** on resume, completed operations are skipped; in-flight ones are reconciled with the provider (query actual status) rather than blindly repeated.
3. **Reconciliation cases:**
   - *Generation status unknown* → adapter `get_job_status`/`retrieve_asset` against `provider_job_ref`; adopt result.
   - *Upload response lost* → query the channel's uploads for the stored metadata/fingerprint; if found, adopt `youtube_video_id` and mark `UPLOADED_PRIVATE`; only then retry if truly absent. Blind re-upload is forbidden (duplicate publication risk, blueprint §18-D).
   - *Notion sync failure* → job state intact; sync retried independently.
4. **Restart recovery:** on service start, jobs in active states are enumerated; each resumes per (1)–(3). n8n restart must not lose jobs because authority lives in the application database, not in n8n execution state.

## 6. Retry policy

| Error class | MVP policy |
|---|---|
| TRANSIENT | Auto-retry ≤ 3 with backoff; then surface for operator decision |
| QUOTA | Pause job; notify; resume on operator action (or next quota window for YouTube) |
| BUDGET | Hard stop; job returns to a reviewable state with `BUDGET_EXCEEDED` event; owner decides |
| PERMANENT / CAPABILITY | No auto-retry; operator reviews (e.g. request exceeds provider capability declaration) |

## 7. Approval integrity

1. Approval binds: job_id, render_id, render sha256, decision, reviewer, timestamp, notes (blueprint §6.2).
2. Any new render for the job (any manifest or asset change) invalidates prior approvals: `APPROVED` reverts via REVISION_REQUIRED/RENDERING path.
3. Publish pre-flight re-hashes the output file; mismatch → transition blocked, event `BYPASS_BLOCKED`, job returns to REVIEW_REQUIRED.
4. No approval ⇒ no `UPLOAD_PENDING`. Enforced in the service layer and checked by QA production-integrity checks.
5. Merely viewing a video in Notion is never an approval; approvals are explicit decisions written as review records.

## 8. Diagram

```text
IDEA → RESEARCHING → SCRIPT_READY → PLANNING → ASSET_PRODUCTION
      → RENDERING → QA → REVIEW_REQUIRED
                              |            \
                    request revision      approve
                              v              v
                     REVISION_REQUIRED     APPROVED
                              |              |  (re-hash gate)
                              v              v
                  ASSET_PRODUCTION/     APPROVAL_VERIFIED
                       RENDERING             |
                                             v
                                      UPLOAD_PENDING → UPLOADING
                                             → UPLOADED_PRIVATE
                                             → SCHEDULED → PUBLISHED

Exceptional: CANCELLED / REJECTED / FAILED / ARCHIVED (work preserved)
```

Every arrow above records a `state_transitions` row; every operation inside a stage records `events`.
