#!/usr/bin/env python3
"""AI Video Production System - production host environment probe (M0).

Read-only assessment of the machine intended to run the production system.
Makes NO external API calls, writes NO files, changes NO configuration.
Only performs DNS-level reachability checks (no network connections beyond
DNS resolution).

Usage:
    python3 environment_check.py            # human-readable summary
    python3 environment_check.py --json     # machine-readable output

Share the output with the M0 review so the production-host columns of
docs/ENVIRONMENT_ASSESSMENT.md can be filled with measured facts.
"""

from __future__ import annotations

import argparse
import json
import platform
import shutil
import socket
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

# Standard library sqlite3 availability implies SQLite support for the app.
import sqlite3


@dataclass
class CheckResult:
    name: str
    ok: bool | None          # True/False; None = informational / not applicable
    detail: str
    meets_minimum: str | None = None  # "PASS"/"FAIL"/None


@dataclass
class Report:
    host: dict = field(default_factory=dict)
    components: list[CheckResult] = field(default_factory=list)
    reachability: list[CheckResult] = field(default_factory=list)
    resources: dict = field(default_factory=dict)


def run_version(cmd: list[str], first_line_only: bool = True) -> str | None:
    exe = shutil.which(cmd[0])
    if exe is None:
        return None
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=15)
        text = (out.stdout or out.stderr or "").strip()
        if not text:
            return "(no output)"
        lines = text.splitlines()
        return lines[0].strip() if first_line_only else text
    except (subprocess.TimeoutExpired, OSError):
        return "(failed to execute)"


def check(name: str, ok: bool | None, detail: str, minimum: str | None = None) -> CheckResult:
    return CheckResult(name=name, ok=ok, detail=detail, meets_minimum=minimum)


def probe() -> Report:
    r = Report()

    r.host = {
        "system": platform.system(),
        "release": platform.release(),
        "machine": platform.machine(),
        "python": sys.version.split()[0],
        "python_executable": sys.executable,
    }

    # --- core components -------------------------------------------------
    py_ok = sys.version_info >= (3, 12)
    r.components.append(
        check(
            "python",
            py_ok,
            sys.version.split()[0],
            "PASS" if py_ok else "FAIL (need 3.12+)",
        )
    )

    try:
        sqlite_ver = sqlite3.sqlite_version
        r.components.append(check("sqlite (stdlib)", True, f"SQLite {sqlite_ver}", "PASS"))
    except Exception as exc:  # pragma: no cover
        r.components.append(check("sqlite (stdlib)", False, f"unavailable: {exc}", "FAIL"))

    ffmpeg_ver = run_version(["ffmpeg", "-version"])
    r.components.append(
        check(
            "ffmpeg",
            ffmpeg_ver is not None,
            ffmpeg_ver or "not found in PATH",
            "PASS" if ffmpeg_ver else "FAIL (required for rendering)",
        )
    )

    ffprobe_ver = run_version(["ffprobe", "-version"])
    r.components.append(
        check("ffprobe", ffprobe_ver is not None, ffprobe_ver or "not found in PATH",
              "PASS" if ffprobe_ver else "FAIL (required for inspection)")
    )

    # FFmpeg encoders needed by the render profile (h264 + aac).
    encoders_raw = run_version(["ffmpeg", "-hide_banner", "-encoders"], first_line_only=False) or ""
    has_h264 = "libx264" in encoders_raw or " libx264 " in encoders_raw or "h264" in encoders_raw
    has_aac = "\naac" in encoders_raw or " aac " in encoders_raw or "aac " in encoders_raw
    r.components.append(
        check("ffmpeg encoders h264/aac", bool(has_h264 and has_aac),
              f"libx264/h264={'yes' if has_h264 else 'no'} aac={'yes' if has_aac else 'no'}",
              "PASS" if (has_h264 and has_aac) else "FAIL (render profile needs both)")
    )

    git_ver = run_version(["git", "--version"])
    r.components.append(check("git", git_ver is not None, git_ver or "not found", None))

    node_ver = run_version(["node", "--version"])
    r.components.append(
        check("node", node_ver is not None, node_ver or "not found",
              ("PASS" if node_ver and node_ver.lstrip("v").split(".")[0].isdigit()
               and int(node_ver.lstrip("v").split(".")[0]) >= 20 else
               ("INFO" if node_ver else "INFO (needed for n8n unless Docker)")))
    )

    n8n_path = shutil.which("n8n")
    r.components.append(
        check("n8n", n8n_path is not None, n8n_path or "not found in PATH",
              "INFO (orchestrator; install self-hosted if not present)")
    )

    docker_ver = run_version(["docker", "--version"])
    r.components.append(
        check("docker", docker_ver is not None, docker_ver or "not found",
              "INFO (optional; alternative n8n runtime)")
    )

    # --- resources --------------------------------------------------------
    try:
        usage = shutil.disk_usage(Path.home().anchor or "/")
        free_gb = usage.free / (1024 ** 3)
        r.resources["disk_free_gb"] = round(free_gb, 1)
        r.resources["disk_ok"] = free_gb >= 50
        r.components.append(
            check("disk free (>=50 GB recommended)", free_gb >= 50,
                  f"{free_gb:.1f} GB free", "PASS" if free_gb >= 50 else "LOW")
        )
    except Exception as exc:
        r.resources["disk_free_gb"] = None
        r.components.append(check("disk free", None, f"could not determine: {exc}", None))

    try:
        import os

        pages = os.sysconf("SC_PAGE_SIZE")
        total_mem_gb = (os.sysconf("SC_PHYS_PAGES") * pages) / (1024 ** 3)
        r.resources["ram_gb"] = round(total_mem_gb, 1)
        r.components.append(
            check("RAM (>=8 GB recommended)", total_mem_gb >= 8,
                  f"{total_mem_gb:.1f} GB total", "PASS" if total_mem_gb >= 8 else "LOW")
        )
    except Exception:
        r.resources["ram_gb"] = None

    cpu = os.cpu_count() if (os := sys.modules.get("os")) else None
    try:
        import os as _os
        cpu = _os.cpu_count()
    except Exception:
        pass
    r.resources["cpu_count"] = cpu

    # --- network reachability (DNS only, no API calls) ---------------------
    hosts = [
        ("generativelanguage.googleapis.com", "Google Gemini API (automated visuals)"),
        ("api.fish.audio", "Fish Audio (voice)"),
        ("api.notion.com", "Notion API (editorial desk)"),
        ("www.googleapis.com", "YouTube Data API (publishing)"),
    ]
    for hostname, purpose in hosts:
        try:
            socket.gethostbyname(hostname)
            r.reachability.append(check(f"DNS {hostname}", True, purpose, "PASS"))
        except OSError as exc:
            r.reachability.append(check(f"DNS {hostname}", False, f"{purpose}: {exc}", "FAIL"))

    return r


def render_human(rep: Report) -> str:
    lines = []
    lines.append("AI Video Production System - production host environment probe")
    lines.append("=" * 64)
    lines.append(f"Host: {rep.host['system']} {rep.host['release']} ({rep.host['machine']})")
    lines.append(f"Python: {rep.host['python']}  ({rep.host['python_executable']})")
    lines.append("")
    lines.append("Components:")
    for c in rep.components:
        if c.meets_minimum == "FAIL":
            flag = "[FAIL]"
        elif c.meets_minimum == "LOW":
            flag = "[WARN]"
        elif c.meets_minimum and c.meets_minimum.startswith("INFO"):
            flag = "[INFO]"
        elif c.ok is True:
            flag = "[ OK ]"
        else:
            flag = "[INFO]"
        min_part = f"  minimum: {c.meets_minimum}" if c.meets_minimum else ""
        lines.append(f"  {flag} {c.name:<32} {c.detail}{min_part}")
    lines.append("")
    lines.append("Network reachability (DNS resolution only - no API calls made):")
    for c in rep.reachability:
        flag = {True: "[ OK ]", False: "[FAIL]", None: "[INFO]"}[bool(c.ok)]
        lines.append(f"  {flag} {c.name:<44} {c.detail}")
    lines.append("")
    lines.append("Resources:")
    lines.append(f"  CPU cores: {rep.resources.get('cpu_count')}")
    lines.append(f"  RAM: {rep.resources.get('ram_gb')} GB")
    lines.append(f"  Disk free: {rep.resources.get('disk_free_gb')} GB")
    lines.append("")
    lines.append("This probe is read-only and made no external API calls.")
    lines.append("Share this output as input to docs/ENVIRONMENT_ASSESSMENT.md (production host).")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="Read-only production host probe")
    parser.add_argument("--json", action="store_true", help="emit machine-readable JSON")
    args = parser.parse_args()

    rep = probe()
    if args.json:

        def enc(cr: CheckResult) -> dict:
            return {"name": cr.name, "ok": cr.ok, "detail": cr.detail, "minimum": cr.meets_minimum}

        payload = {
            "host": rep.host,
            "components": [enc(c) for c in rep.components],
            "reachability": [enc(c) for c in rep.reachability],
            "resources": rep.resources,
        }
        print(json.dumps(payload, indent=2))
    else:
        print(render_human(rep))
    return 0


if __name__ == "__main__":
    main()
