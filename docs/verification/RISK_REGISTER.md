# RISK REGISTER

**Status:** M0 deliverable, submitted for owner review.
**Scale:** likelihood and impact — Low / Medium / High. Review cadence: at every milestone gate.

| ID | Risk | Category | L | I | Mitigation | Residual note |
|---|---|---|---|---|---|---|
| R-01 | Provider market volatility: verified model retired mid-project (observed: Veo 3.1 preview retired in Gemini API 2026-10-22) | Provider | High | Medium | Adapter isolation (P5); capability declarations; re-verification checklist before each live adapter (PROVIDER_CONTRACTS §9); ADR-003 alternatives behind the same interface | Cost of volatility confined to one module |
| R-02 | Google Flow has no official API; temptation to automate the browser | Provider / Architectural | Medium | High | Manual import route is the only sanctioned Flow path (ADR-004); unofficial automation excluded by blueprint §9 | None — decision is structural |
| R-03 | Character visual drift across scenes breaks continuity | Creative | High | Medium | Reference-image-carrying requests (P4); character version freeze; human rejection path; automated scoring deferred with trigger | Manual review is the MVP control |
| R-04 | Cost overrun from repeated paid generations | Cost | Medium | High | Usage metering; pre-flight estimates; per-job budget gate (ADR-008); fingerprint reuse prevents duplicate identical calls; mock/free-tier in development | Budget cap default 25 USD (D6) |
| R-05 | Paid calls leak into automated tests | Cost | Medium | Medium | Mock providers bound by default in test config (PROVIDER_CONTRACTS §8); `is_paid` flag audited in usage records | Structural, not procedural |
| R-06 | Unnecessary regeneration after small revisions (e.g. subtitle edit regenerating visuals) | Architectural | Medium | High | Input fingerprints + dependency graph + scoped invalidation (P3); M5 acceptance test demonstrates asset survival | Algorithm correctness covered by unit tests |
| R-07 | Duplicate YouTube uploads after failed/uncertain uploads | Publishing | Medium | High | Upload operation keys; reconciliation-before-retry (STATE_MACHINE §5); dedicated 100/day upload quota makes accidental spam less likely but not impossible | Reconciliation query design at M6 |
| R-08 | Approval bypass or stale approval used for publish | Governance | Low | High | Approval binds render checksum; publish pre-flight re-hash; BYPASS_BLOCKED events; first publish private (D8) | Enforced in service layer, QA-checked |
| R-09 | SQLite write contention under concurrent workflows | Data | Medium | Medium | WAL mode; single-writer service (all writes via FastAPI service, not direct n8n DB access); concurrency is modest at MVP | Migration trigger documented (ARCHITECTURE §6.2) |
| R-10 | n8n becomes a hidden media/business-logic engine | Architectural | Medium | High | Blueprint §25 rule enforced in review; n8n workflows limited to trigger/coordinate/notify (ADR-007 minimal set) | Code review discipline |
| R-11 | Fish Audio timestamps prove unreliable for subtitle timing | Provider | Low | Low | TimingProvider abstraction with whisper.cpp fallback fixed at M0 (ADR-005); subtitle validation checks | Contained swap |
| R-12 | Secrets leakage (keys in code/logs/Notion) | Security | Medium | High | `.env` only; `.gitignore` coverage; no-secret logging rule; secrets never written to Notion | Owner operational discipline |
| R-13 | Voice cloning rights / likeness issues | Legal | Low | High | `authorization_record` mandatory on voice profiles; adapter refuses unauthorized cloned voices; licensed-source metadata required for imports (blueprint §21) | Owner controls what is registered |
| R-14 | Single-host data loss (disk failure) | Operational | Low | High | MVP: scheduled backup of DB file + `storage/` (simple rsync/copy task, configured at M1); cloud storage deferred with trigger | Documented backup task, not elaborate infra |
| R-15 | YouTube quota/verification friction blocks publishing | Publishing | Low | Medium | 100 uploads/day default verified (2026 quota model); OAuth app verification scheduled before M6; private-first publishing reduces exposure | Owner-initiated verification |
| R-16 | Overengineering pressure (building M7 features early) | Process | Medium | Medium | P1/P2 enforced; deferral triggers with owner approval; review rule rejecting non-VS infrastructure | Owner gate at each milestone |
| R-17 | Render host underpowered for 1080p assembly | Operational | Low | Medium | Measure actual render time at VS-1; FFmpeg settings configurable per profile; distributed rendering deferred with trigger | Evidence collected in first production |
| R-18 | Provider regional restrictions or ToS changes block automated generation | Provider | Medium | Medium | Re-verification checklist (regions/ToS at adapter time); alternative adapters (Vertex AI route) behind same contract | Owner informed before each paid enablement |
