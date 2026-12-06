"""Download games from the public Chess.com API (no authentication required)."""

from __future__ import annotations

import json
import re
import time
import urllib.error
import urllib.request
from pathlib import Path

API = "https://api.chess.com/pub/player"
UA = "chess-coach/0.1 (open-source game analysis script)"  # generic: no personal data
_USER_RE = re.compile(r"^[A-Za-z0-9_-]{3,25}$")


def _get(url: str, retries: int = 3) -> bytes:
    for attempt in range(retries):
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Encoding": "identity"})
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code == 429 and attempt < retries - 1:
                time.sleep(2 * (attempt + 1))
                continue
            raise
    raise RuntimeError("unreachable")


def fetch_chesscom(username: str, out_dir: Path, months: int = 6) -> list[Path]:
    """Download the PGN of the most recent `months` monthly archives into out_dir."""
    if not _USER_RE.match(username):
        raise ValueError(f"Invalid Chess.com username: {username!r}")
    archives = json.loads(_get(f"{API}/{username.lower()}/games/archives"))["archives"]
    out_dir.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    for url in archives[-months:]:
        m = re.search(r"/games/(\d{4})/(\d{2})$", url)
        if not m:
            continue
        dest = out_dir / f"{m.group(1)}-{m.group(2)}.pgn"
        dest.write_bytes(_get(url + "/pgn"))
        written.append(dest)
        time.sleep(0.3)  # be polite to the API
    return written
