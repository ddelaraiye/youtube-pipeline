"""M3 creative production layer: persistent characters, reference assets,
voice profiles, creative provider validation, generation-request lifecycle
and rights/provenance - built ON TOP of M1 infrastructure (single SQLite
authority, single asset registry, M2 content intelligence).

Modules:
  rights       rights status taxonomy + evidence ledger (directive §7)
  voice        VoiceProfileRegistry (directive §4)
  characters   CharacterRegistry + versioning + freeze rule (directive §2)
  references   ReferenceManager on the M1 asset registry (directive §3)
  providers_m3 capability validation against provider declarations (§5)
  generation   generation-request lifecycle + mock execution + retry (§6)

Boundaries: no live provider calls, no browser automation, no paid
operations; the only connected lanes remain mocks.
"""
