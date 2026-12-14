"""avp - AI Video Production System (M1 infrastructure + M2 content
intelligence + M3 creative production).

Package layout (src/avp):
    config          settings (AVP_-prefixed env / .env, paid_ops_enabled=false)
    db              SQLite connection (WAL, FKs ON) + migration runner
    statemachine    approved job states + validated transitions (+ PAUSED_ALLOWANCE_EXHAUSTED)
    events          append-only event log with correlation (ADR-006)
    operations      operation-key mechanics: register / skip / reconcile (DATA_MODEL §6)
    ledger          allowance_ledger + pre-flight checks (v2.2 design extension)
    storage         local StorageBackend, job-scoped directory tree
    repos           jobs / manifests / assets data access (SQLite is the sole authority)
    providers       adapter base with the structural paid-operation guard;
                    capability registry (mock + manual lanes connected, live
                    lanes declared-not-connected); mock text/visual/voice
                    providers incl. the M3 creative lanes
    content         M2 content intelligence: profiles, ideas, scripts,
                    breakdown, routes, manifest builder/validator
    creative        M3 creative production: character registry (versioning +
                    freeze rule), reference assets, voice profiles, provider
                    capability validation, generation-request lifecycle,
                    rights/provenance ledger
    orchestration   embedded LangGraph: M1 skeleton + M2 content pipeline
                    (checkpoints = execution progress only)
    service         FastAPI app (M1 + M2 + M3 endpoints)
"""

__version__ = "3.1.0"
