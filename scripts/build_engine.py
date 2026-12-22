"""Compile the C++ Monte Carlo engine used by the backend."""

from __future__ import annotations

import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "engine" / "src" / "simulate_cli.cpp"
HEADER = ROOT / "engine" / "include" / "rng.hpp"
BUILD_DIR = ROOT / "engine" / "build"
BINARY = BUILD_DIR / "simulate_cli"


def build_engine(force: bool = False) -> Path:
    """Build `simulate_cli` if missing or stale and return the binary path."""
    BUILD_DIR.mkdir(parents=True, exist_ok=True)
    newest_source = max(SOURCE.stat().st_mtime, HEADER.stat().st_mtime)
    if not force and BINARY.exists() and BINARY.stat().st_mtime >= newest_source:
        return BINARY

    result = subprocess.run(
        ["g++", "-O2", "-std=c++17", str(SOURCE), "-o", str(BINARY)],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise RuntimeError(f"Engine build failed:\n{result.stderr}")
    return BINARY


if __name__ == "__main__":
    print(build_engine(force=True))
