"""Compile the C++ Monte Carlo engine used by the backend."""

from __future__ import annotations

import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "engine" / "src" / "simulate_cli.cpp"
GARCH_SOURCE = ROOT / "engine" / "src" / "garch_cli.cpp"
MERTON_SOURCE = ROOT / "engine" / "src" / "merton_cli.cpp"
HEADER = ROOT / "engine" / "include" / "rng.hpp"
BUILD_DIR = ROOT / "engine" / "build"
BINARY = BUILD_DIR / "simulate_cli"
GARCH_BINARY = BUILD_DIR / "garch_cli"
MERTON_BINARY = BUILD_DIR / "merton_cli"


def _build(source: Path, binary: Path, force: bool = False) -> Path:
    BUILD_DIR.mkdir(parents=True, exist_ok=True)
    newest_source = max(source.stat().st_mtime, HEADER.stat().st_mtime)
    if not force and binary.exists() and binary.stat().st_mtime >= newest_source:
        return binary

    result = subprocess.run(
        ["g++", "-O2", "-std=c++17", str(source), "-o", str(binary)],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise RuntimeError(f"Engine build failed:\n{result.stderr}")
    return binary


def build_engine(force: bool = False) -> Path:
    """Build `simulate_cli` if missing or stale and return the binary path."""
    return _build(SOURCE, BINARY, force)


def build_garch_engine(force: bool = False) -> Path:
    """Build `garch_cli` if missing or stale and return the binary path."""
    return _build(GARCH_SOURCE, GARCH_BINARY, force)


def build_merton_engine(force: bool = False) -> Path:
    """Build `merton_cli` if missing or stale and return the binary path."""
    return _build(MERTON_SOURCE, MERTON_BINARY, force)


if __name__ == "__main__":
    print(build_engine(force=True))
