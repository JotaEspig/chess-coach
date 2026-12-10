"""Free reference game databases for opening study (downloaded on request, kept local).

Files go to `databases/` (git-ignored). Zips are never extracted: read them in
memory (e.g. `zipfile` + python-chess), as the rest of the toolkit does.
"""

from __future__ import annotations

import urllib.request
import zipfile
from pathlib import Path

from .paths import DATABASES

UA = "chess-coach/0.1 (open-source game analysis script)"  # generic: no personal data

# name -> metadata. Sizes are the published archive sizes (bytes), used as a sanity check.
CATALOG: dict[str, dict] = {
    "kingbase2019": {
        "url": "https://archive.org/download/KingBase2019/KingBase2019-pgn.zip",
        "file": "KingBase2019-pgn.zip",
        "size": 458_606_123,
        "desc": "KingBase 2019: ~2.2M master/strong OTB games since 1990, Elo > 2000 (PGN, zipped)",
    },
    "kingbase-lite2019": {
        "url": "https://archive.org/download/KingBaseLite2019/KingBaseLite2019-pgn.zip",
        "file": "KingBaseLite2019-pgn.zip",
        "size": 243_013_522,
        "desc": "KingBase Lite 2019: >1M games since 2000, Elo > 2200 (PGN, zipped)",
    },
}


def target_path(name: str, base: Path | None = None) -> Path:
    if name not in CATALOG:
        raise ValueError(f"Unknown database {name!r}. Available: {', '.join(CATALOG)}")
    return (base or DATABASES) / CATALOG[name]["file"]


def status(name: str, base: Path | None = None) -> str:
    p = target_path(name, base)
    if not p.exists():
        return "not downloaded"
    ok = p.stat().st_size == CATALOG[name]["size"]
    return f"downloaded ({p.stat().st_size / 1e6:.0f} MB)" + ("" if ok else " - SIZE MISMATCH, re-download with --force")


def verify(name: str, base: Path | None = None) -> None:
    """Raise if the file is missing, has the wrong size or is not a readable zip."""
    p = target_path(name, base)
    if not p.exists():
        raise FileNotFoundError(p)
    if p.stat().st_size != CATALOG[name]["size"]:
        raise ValueError(f"{p.name}: size {p.stat().st_size} != expected {CATALOG[name]['size']}")
    if not zipfile.is_zipfile(p):
        raise ValueError(f"{p.name}: not a valid zip")


def download(name: str, base: Path | None = None, force: bool = False, progress=None) -> Path:
    """Download a catalog database to databases/ (resumes nothing; writes via .part then renames)."""
    dest = target_path(name, base)
    if dest.exists() and not force:
        verify(name, base)
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_suffix(dest.suffix + ".part")
    req = urllib.request.Request(CATALOG[name]["url"], headers={"User-Agent": UA})
    done = 0
    with urllib.request.urlopen(req, timeout=60) as r, part.open("wb") as f:
        while chunk := r.read(1 << 20):
            f.write(chunk)
            done += len(chunk)
            if progress:
                progress(done, CATALOG[name]["size"])
    part.replace(dest)
    try:
        verify(name, base)
    except Exception:
        dest.unlink(missing_ok=True)
        raise
    return dest
