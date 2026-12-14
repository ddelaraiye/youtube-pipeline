"""M2 Content Intelligence.

The content layer turns a raw idea into a versioned, validated production
manifest. It is strictly separate from media generation (M3) and rendering
(M4): it reads/writes production state ONLY through the same SQLite database
and StorageBackend used by M1 - there is no second authoritative store.

Modules:
  profiles    production profile registry (DB-backed, versioned, validated)
  ideas       idea intake + relationship to production jobs
  scripts     script versioning (generated + manual-edit resubmission)
  breakdown   script -> scenes/shots/references conversion
  routes      per-shot production route registry (config-driven)
  generation  provider-abstracted script generation service
  manifest    manifest v1 builder + validator (actionable errors)
"""
