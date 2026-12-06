"""SCID vs. PC integration: export games for SCID, convert PGN -> SCID database with pgnscid."""

from __future__ import annotations

import platform
import shutil
import subprocess
from pathlib import Path

INSTALL_HINTS = {
    "Linux": "Arch (AUR): `yay -S scid_vs_pc` | Debian/Ubuntu: `sudo apt install scid` (classic SCID) or get SCID vs. PC from https://scidvspc.sourceforge.net/",
    "Darwin": "Get SCID vs. PC from https://scidvspc.sourceforge.net/ (or `brew install --cask scid-vs-pc` if available).",
    "Windows": "Download the installer from https://scidvspc.sourceforge.net/ and add its folder (with pgnscid.exe) to PATH.",
}


def find_scid() -> dict:
    return {
        "gui": next((p for n in ("scid", "scid_vs_pc", "scidvspc") if (p := shutil.which(n))), None),
        "pgnscid": shutil.which("pgnscid"),
    }


def missing_message() -> str:
    hint = INSTALL_HINTS.get(platform.system(), "See https://scidvspc.sourceforge.net/")
    return f"SCID vs. PC (pgnscid) was not found. Please install it and re-run.\n  {hint}"


def export_pgn(games: list[dict], dest: Path, color: str | None = None, family: str | None = None) -> int:
    """Write (optionally filtered) games as one PGN that SCID can import."""
    sel = [g for g in games if (not color or g["color"] == color) and (not family or family.lower() in g["family"].lower())]
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text("\n\n".join(g["pgn"].strip() for g in sel) + "\n", encoding="utf-8")
    return len(sel)


def convert_to_scid(pgn: Path) -> Path:
    """Run pgnscid to create <name>.si4 (+ .sg4/.sn4). Raises if pgnscid is missing."""
    tool = find_scid()["pgnscid"]
    if not tool:
        raise FileNotFoundError(missing_message())
    subprocess.run([tool, "-f", str(pgn)], check=True)
    return pgn.with_suffix(".si4")
