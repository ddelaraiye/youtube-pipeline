# VS1 demonstration evidence

This directory documents the VS1 demonstration deliverables. The binary
media files themselves are **not committed** — the repository-establishment
environment could write to GitHub only through a text-oriented API channel
(no git CLI credentials available), which cannot carry binary content. The
files are preserved in the owner's project archive; verify them against the
SHA-256 checksums below before trusting any copy.

## Recorded evidence set (original run, 2026-11-30, per VS1_demo_report.json)

| File | Bytes | SHA-256 |
|---|---:|---|
| `VS1_animatic_render.mp4` | 371,137 | `b3036397160522deb9f130489a768925159c38d7d0055b0128473d7ed7483296` |
| `VS1_preview_320p.mp4` | 190,422 | `1e307d772d1fe1141f97293a7060d93bba861a234449c8411ba882014527bf31` |
| `VS1_preview_frame.png` | 20,907 | `e39e9db6dbd48ca9ba286dcfcc86c79cbc5db765df64f48339b638234086d5e7` |
| `VS1_demo_report.json` | 1,872 | `a25f230cd3b5cdf205ecea2e71c00a03cdbb272632a137cc852dd26e65d7060d` |

ffprobe (independently re-verified 2026-12-14): H.264 1280×720 @ 12 fps,
AAC 48 kHz stereo, duration 60.0 s. Render identity recorded in the demo
report: `rnd_06639ba6cd814a85a0a14ce965d2b918`, identity
`c31fb61198324174`, output sha256 prefix `b3036397160522de` (matches).

## Honest nature of the output

The video is an **ANIMATIC** — storyboard-style video assembled by the M4
render engine from registered still images, a real narration/music audio mix
(loudnorm −16 LUFS) and burned-in subtitles. It is playable in any standard
player but is **NOT cinematic footage**. All creative inputs are locally
generated fixtures with `system_generated` provenance; rights status is
**UNVERIFIED** and nothing here claims commercially cleared material.

## Reproduction

```bash
pip install -r requirements.txt && pip install "pillow>=11,<12" && pip install -e .
python scripts/demo_vs1_render.py     # writes VS1_* artifacts + VS1_demo_report.json
```

Reproduced independently on 2026-12-14 (Python 3.12.16, ffmpeg 7.1.5):

- Preview assets were **byte-identical** to the recorded set
  (`VS1_preview_320p.mp4`, `VS1_preview_frame.png` — same SHA-256).
- The master render was **structurally identical** (H.264 1280×720 @ 12 fps,
  AAC, 60.0 s, exactly 371,137 bytes) but **not byte-identical**:
  SHA-256 `1152d8b7622aad938c75305de1229b40659dfba9546237a7fbd30fa46f5d147d`.
  Render identity values differ per run (random ids); byte-level render
  determinism is not claimed anywhere in the M4 design — identity reuse in
  the registry is keyed on inputs within one database, not on output bytes.
- Full details: `docs/VERIFICATION_REPORT.md`.
