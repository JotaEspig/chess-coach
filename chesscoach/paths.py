"""Filesystem layout. Everything about a player lives in player_info/<username>/."""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PLAYER_INFO = ROOT / "player_info"
DATABASES = ROOT / "databases"  # gitignored: large downloaded reference game databases

_USER_RE = re.compile(r"^[A-Za-z0-9_.-]{2,40}$")


def validate_username(name: str) -> str:
    if not _USER_RE.match(name):
        raise ValueError(f"Invalid player name: {name!r}")
    return name


class PlayerDir:
    def __init__(self, username: str, base: Path | None = None):
        self.username = validate_username(username).lower()
        self.base = (base or PLAYER_INFO) / self.username

    @property
    def games_dir(self) -> Path:  # gitignored: raw PGNs, normalized games, engine cache
        return self.base / "games"

    @property
    def raw_dir(self) -> Path:
        return self.games_dir / "raw"

    @property
    def games_jsonl(self) -> Path:
        return self.games_dir / "games.jsonl"

    @property
    def engine_cache(self) -> Path:
        return self.games_dir / "engine_cache.jsonl"

    @property
    def profile_json(self) -> Path:
        return self.base / "profile.json"

    @property
    def stats_json(self) -> Path:
        return self.base / "stats.json"

    @property
    def repertoire_md(self) -> Path:
        return self.base / "repertoire.md"

    @property
    def insights_md(self) -> Path:
        return self.base / "insights.md"

    @property
    def history_dir(self) -> Path:
        return self.base / "history"

    @property
    def reports_dir(self) -> Path:
        return self.base / "reports"

    def ensure(self) -> None:
        for d in (self.raw_dir, self.history_dir, self.reports_dir):
            d.mkdir(parents=True, exist_ok=True)
