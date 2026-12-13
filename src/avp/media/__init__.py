"""M4 Media Engineering & Rendering.

Deterministic media engineering on top of the M1-M3 layers: creative
providers supply the INPUTS (registered assets); this package turns a
validated manifest into a playable, validated, versioned video through
explicit timeline instructions and the FFmpeg CLI.

Modules:
  inspection   FFprobe-based media inspection + compatibility validation
  timeline     versioned timeline documents built from validated manifests
  audio        audio track plans, FFmpeg filter graphs, mixing safeguards
  subtitles    SRT/VTT pipeline with a strict timing-source policy
  render       FFmpeg render engine (construct -> execute -> validate)
  registry     render/timeline/preview persistence + idempotent identity
  invalidation dependency-aware change classification (§9)
  service      tool availability report (§12)

No network, no AI calls: FFmpeg is the only external binary. FFmpeg never
touches original asset bytes - renders are new objects under
jobs/{job_id}/renders/.
"""
