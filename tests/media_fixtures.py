"""Tiny REAL media fixtures generated locally with Pillow/FFmpeg.

Directive §13: small generated fixtures instead of large media files. These
are genuine playable objects (PNG images, WAV tones, MP4 clips) so the render
engine is tested end-to-end with real bytes - no provider, no network.
"""
from __future__ import annotations

import io
import math
import struct
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw

from avp.media.inspection import FFMPEG


def make_png(width: int = 320, height: int = 180, rgb=(90, 140, 200),
             variant: int = 0) -> bytes:
    """Deterministic gradient image with an index-variant accent bar."""
    img = Image.new("RGB", (width, height))
    base = ImageDraw.Draw(img)
    r0, g0, b0 = rgb
    for y in range(height):
        t = y / max(height - 1, 1)
        base.line([(0, y), (width, y)],
                  fill=(int(r0 * (1 - t * 0.4)), int(g0 * (1 - t * 0.2)),
                        int(b0 * (1 - t * 0.3))))
    accent = (200 + variant * 20) % 255
    base.rectangle([0, height - 12, width, height], fill=(accent, 40, 60))
    base.ellipse([width // 3, height // 4, width // 3 + 40, height // 4 + 40],
                 outline=(255, 255, 255), width=3)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def make_wav(seconds: float = 1.0, freq: int = 440, amp: int = 9000,
             sample_rate: int = 48000) -> bytes:
    """A real mono 16-bit PCM WAV tone of the requested duration."""
    n = int(seconds * sample_rate)
    frames = bytearray()
    fade = int(sample_rate * 0.05)  # 50ms fade to avoid clicks
    for i in range(n):
        env = 1.0
        if i < fade:
            env = i / fade
        elif i > n - fade:
            env = max((n - i) / fade, 0.0)
        value = int(amp * env * math.sin(2 * math.pi * freq * i / sample_rate))
        frames += struct.pack("<h", value)
    header = (b"RIFF" + struct.pack("<I", 36 + len(frames)) + b"WAVE"
              + b"fmt " + struct.pack("<IHHIIHH", 16, 1, 1, sample_rate,
                                      sample_rate * 2, 2, 16)
              + b"data" + struct.pack("<I", len(frames)))
    return header + bytes(frames)


def make_silence_wav(seconds: float = 1.0, sample_rate: int = 48000) -> bytes:
    return make_wav(seconds, freq=440, amp=0, sample_rate=sample_rate)


def make_mp4(seconds: float = 1.0, width: int = 320, height: int = 180,
             fps: int = 24, color: str = "blue") -> bytes:
    """A real H.264 MP4 clip (ffmpeg lavfi color source), tiny by construction."""
    tmp = Path("/tmp") / f"avp_test_{abs(hash((seconds, width, height, fps, color)))}.mp4"
    subprocess.run(
        [FFMPEG, "-y", "-hide_banner", "-loglevel", "error", "-nostdin",
         "-f", "lavfi", "-i",
         f"color=c={color}:size={width}x{height}:rate={fps}:duration={seconds}",
         "-t", f"{seconds}", "-pix_fmt", "yuv420p", "-c:v", "libx264",
         "-preset", "ultrafast", "-crf", "30", str(tmp)],
        check=True, capture_output=True, timeout=60)
    data = tmp.read_bytes()
    tmp.unlink()
    return data


SAMPLE_SRT = (
    "1\n00:00:00,000 --> 00:00:01,500\nKira moves through the alley.\n\n"
    "2\n00:00:01,500 --> 00:00:03,000\nThe contact is waiting.\n"
)
