"""Static files: which ones exist, and versioned URLs so browsers can cache them for long."""

from __future__ import annotations

import hashlib
from functools import lru_cache
from pathlib import Path

try:
    # Written by scripts/build_cloudflare.py: a Worker serves static files elsewhere
    # and cannot look at them.
    from ._bundle import STATIC_VERSIONS
except ImportError:
    STATIC_VERSIONS = None

STATIC_ROOT = Path(__file__).parent / "static"


def file_version(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()[:10]


@lru_cache(maxsize=None)
def _disk_version(filename: str, modified_ns: int) -> str:
    return file_version(STATIC_ROOT / filename)


def static_version(filename: str) -> str | None:
    """A short content hash, or None when the file does not exist."""
    if STATIC_VERSIONS is not None:
        return STATIC_VERSIONS.get(filename)
    path = STATIC_ROOT / filename
    if not path.is_file():
        return None
    return _disk_version(filename, path.stat().st_mtime_ns)


def add_static_version(endpoint: str, values: dict) -> None:
    if endpoint == "static" and "filename" in values and "v" not in values:
        version = static_version(values["filename"])
        if version:
            values["v"] = version
