#!/usr/bin/env python3
"""
Network_all.py - Unified Network Simulation Launcher

This repository contains multiple Mininet-WiFi network simulations under different
project folders. This launcher provides a single, consistent CLI to run them.

See: README_Network_all.md
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path
from typing import Iterable


SUPPORTED_MODES = ("full", "3auv", "1auv")
CCN_BASELINE_PROJECT = "CCN_Project"

# Prefer explicit mapping when the "main" network file isn't named Network.py.
PROJECT_ENTRYPOINTS = {
    "CCN_Project_Fuzzy": "fuzzy_Network.py",
    "CCN_Project_LinUCB": "linucb_Network.py",
    "CCN_Project_QLearning_Improved": "qlearning_improved_Network.py",
    # These projects use Network.py as their entrypoint (fallback covers them):
    # - CCN_Project_LinUCB_Customized
    # - CCN_Project_LinUCB_BSC_Side
    # - CCN_Project_ROV_Measurement
}

BASELINE_ALGORITHMS = (
    "distance",
    "fuzzy",
    "linucb",
    "qlearning",
    "qlearning_improved",
    "underwater_qlearning",
)


def _require_root() -> None:
    # Mininet/Mininet-WiFi requires root on Linux.
    if os.name != "nt":
        geteuid = getattr(os, "geteuid", None)
        if callable(geteuid) and geteuid() != 0:
            raise PermissionError("This script must be run with root privileges (use sudo).")


def _candidate_roots(script_dir: Path) -> list[Path]:
    """Search roots for finding project directories across common VM layouts."""
    cwd = Path.cwd().resolve()
    home = Path.home().resolve()

    candidates: list[Path] = [
        cwd,
        cwd.parent,
        script_dir,
        script_dir.parent,
        Path("/home/mohammad/shared-folder"),
        Path("/home/mohammad/SharedF"),
        Path("/home/ubuntu/shared"),
        Path("/home/ubuntu/underwater"),
        home,
        home / "shared-folder",
        home / "shared",
        home / "underwater",
    ]

    # De-duplicate while preserving order
    seen: set[Path] = set()
    unique: list[Path] = []
    for p in candidates:
        rp = p.resolve() if p.exists() else p
        if rp not in seen:
            seen.add(rp)
            unique.append(rp)
    return unique


def _find_project_dir(project: str, roots: Iterable[Path]) -> Path | None:
    for root in roots:
        candidate = root / project
        if candidate.is_dir():
            return candidate
    return None


def _resolve_entrypoint(project: str, project_dir: Path | None, script_dir: Path) -> tuple[Path, Path]:
    """
    Return (entrypoint_file, run_cwd).
    """
    # Special-case the baseline project: in this repo snapshot, CCN_Project/ may not exist.
    if project == CCN_BASELINE_PROJECT:
        if project_dir is not None:
            # If the folder exists, prefer a "distance_Network.py" if present, else Network.py.
            for filename in ("distance_Network.py", "Network.py"):
                candidate = project_dir / filename
                if candidate.is_file():
                    return candidate, project_dir
        # Fallback to repository root Network.py (consolidated baseline runner).
        candidate = script_dir / "Network.py"
        return candidate, script_dir

    if project_dir is None:
        raise FileNotFoundError(f"Project directory not found for: {project}")

    mapped = PROJECT_ENTRYPOINTS.get(project)
    if mapped:
        entry = project_dir / mapped
        if entry.is_file():
            return entry, project_dir

    # Fallback: most projects use Network.py.
    fallback = project_dir / "Network.py"
    if fallback.is_file():
        return fallback, project_dir

    # As a last resort, if exactly one *_Network.py exists, use it.
    network_files = sorted(project_dir.glob("*_Network.py"))
    if len(network_files) == 1:
        return network_files[0], project_dir

    raise FileNotFoundError(
        f"Could not find a Network entrypoint for {project}. "
        f"Expected {mapped or 'Network.py'} inside {project_dir}."
    )


def _build_command(entrypoint: Path, mode: str, project: str, algorithm: str | None) -> list[str]:
    cmd = [sys.executable, str(entrypoint), "--mode", mode]

    # Baseline supports algorithm selection; others generally don't.
    if project == CCN_BASELINE_PROJECT:
        cmd.extend(["--algorithm", algorithm or "distance"])
    elif algorithm is not None:
        raise ValueError("--algorithm is only supported with --project CCN_Project")

    return cmd


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Unified launcher for project Network simulations (Mininet-WiFi)."
    )
    parser.add_argument(
        "--project",
        required=True,
        help="Project folder to use (e.g., CCN_Project_LinUCB, CCN_Project_Fuzzy, ...)",
    )
    parser.add_argument(
        "--mode",
        choices=SUPPORTED_MODES,
        default="full",
        help="Simulation mode: full (10 AUVs), 3auv (3 AUVs), 1auv (1 AUV).",
    )
    parser.add_argument(
        "--algorithm",
        choices=BASELINE_ALGORITHMS,
        help="Handover algorithm (only for --project CCN_Project).",
    )

    args = parser.parse_args()

    try:
        _require_root()
    except PermissionError as e:
        print(f"❌ {e}", file=sys.stderr)
        return 1

    script_dir = Path(__file__).resolve().parent
    roots = _candidate_roots(script_dir)
    project_dir = _find_project_dir(args.project, roots)

    try:
        entrypoint, run_cwd = _resolve_entrypoint(args.project, project_dir, script_dir)
        cmd = _build_command(entrypoint, args.mode, args.project, args.algorithm)
    except (FileNotFoundError, ValueError) as e:
        print(f"❌ {e}", file=sys.stderr)
        if project_dir is None:
            print("\nSearched for the project folder in:", file=sys.stderr)
            for r in roots:
                print(f"  - {r}", file=sys.stderr)
        return 1

    print("✓ Network_all launcher")
    print(f"  Project:     {args.project}")
    print(f"  Mode:        {args.mode}")
    if args.project == CCN_BASELINE_PROJECT:
        print(f"  Algorithm:   {args.algorithm or 'distance'}")
    print(f"  Entrypoint:  {entrypoint}")
    print(f"  Working dir: {run_cwd}")
    print("")

    env = os.environ.copy()
    # Ensure the project directory and repo root are importable.
    pythonpath_parts = []
    if project_dir is not None:
        pythonpath_parts.append(str(project_dir))
    pythonpath_parts.append(str(script_dir))
    existing_pp = env.get("PYTHONPATH")
    if existing_pp:
        pythonpath_parts.append(existing_pp)
    env["PYTHONPATH"] = os.pathsep.join(pythonpath_parts)

    completed = subprocess.run(cmd, cwd=str(run_cwd), env=env)
    return int(completed.returncode)


if __name__ == "__main__":
    raise SystemExit(main())