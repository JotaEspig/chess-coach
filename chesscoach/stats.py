"""Rating-aware statistics: opening tables, color/time-control splits, phase and style inputs."""

from __future__ import annotations

import math
from collections import defaultdict
from statistics import mean


def wilson(score: float, n: int, z: float = 1.96) -> tuple[float, float]:
    """Wilson interval for a score proportion (draws count as 0.5)."""
    if n == 0:
        return (0.0, 1.0)
    p = score / n
    d = 1 + z * z / n
    c = p + z * z / (2 * n)
    m = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return ((c - m) / d, (c + m) / d)


def expected_score(me: float, opp: float) -> float:
    return 1 / (1 + 10 ** ((opp - me) / 400))


def _pts(g: dict) -> float:
    return {"W": 1.0, "D": 0.5, "L": 0.0}[g["result"]]


def summarize(games: list[dict]) -> dict:
    n = len(games)
    if not n:
        return {"games": 0}
    w = sum(g["result"] == "W" for g in games)
    d = sum(g["result"] == "D" for g in games)
    l = n - w - d
    score = w + 0.5 * d
    lo, hi = wilson(score, n)
    rated = [g for g in games if g["my_elo"] and g["opp_elo"]]
    out = {
        "games": n,
        "win": w, "draw": d, "loss": l,
        "score_pct": round(100 * score / n, 1),
        "ci95": [round(100 * lo, 1), round(100 * hi, 1)],
        "avg_my_elo": round(mean(g["my_elo"] for g in rated)) if rated else None,
        "avg_opp_elo": round(mean(g["opp_elo"] for g in rated)) if rated else None,
    }
    if rated:
        exp = mean(expected_score(g["my_elo"], g["opp_elo"]) for g in rated)
        act = mean(_pts(g) for g in rated)
        out["expected_pct"] = round(100 * exp, 1)
        out["over_expected_pct"] = round(100 * (act - exp), 1)
    return out


def _confidence(n: int, ci: list[float]) -> str:
    if n < 15:
        return "anecdotal"
    if ci[1] < 50:
        return "significantly_below_50"
    if ci[0] > 50:
        return "significantly_above_50"
    return "inconclusive"


def group_table(games: list[dict], key, min_games: int = 5) -> list[dict]:
    buckets: dict = defaultdict(list)
    for g in games:
        buckets[key(g)].append(g)
    rows = []
    for k, gs in buckets.items():
        if len(gs) < min_games:
            continue
        s = summarize(gs)
        s["key"] = k
        s["evidence"] = _confidence(s["games"], s["ci95"])
        rows.append(s)
    return sorted(rows, key=lambda r: -r["games"])


def opening_tables(games: list[dict], min_games: int = 5) -> dict:
    out = {}
    white = [g for g in games if g["color"] == "white"]
    black = [g for g in games if g["color"] == "black"]
    out["white_family"] = group_table(white, lambda g: g["family"], min_games)
    out["white_opening"] = group_table(white, lambda g: g["opening"], min_games)
    out["black_vs_first_move"] = group_table(black, lambda g: g["first_move"], min_games)
    out["black_family"] = group_table(black, lambda g: g["family"], min_games)
    out["black_opening"] = group_table(black, lambda g: g["opening"], min_games)
    return out


def _len_bucket(g: dict) -> str:
    m = (g["plies"] + 1) // 2
    return "<=20" if m <= 20 else "21-35" if m <= 35 else "36-45" if m <= 45 else "46+"


def _gap_bucket(g: dict) -> str | None:
    if not (g["my_elo"] and g["opp_elo"]):
        return None
    d = g["opp_elo"] - g["my_elo"]
    return "opp much weaker (<-100)" if d < -100 else "opp weaker (-100..-30)" if d < -30 else \
        "even (-30..30)" if d <= 30 else "opp stronger (30..100)" if d <= 100 else "opp much stronger (>100)"


def monthly_rating(games: list[dict]) -> list[dict]:
    by: dict = defaultdict(list)
    for g in games:
        if g["my_elo"]:
            by[g["date"][:7]].append(g["my_elo"])
    return [{"month": m, "avg_elo": round(mean(v)), "games": len(v)} for m, v in sorted(by.items())]


def loss_modes(games: list[dict]) -> dict:
    losses = [g for g in games if g["result"] == "L"]
    wins = [g for g in games if g["result"] == "W"]

    def dist(gs):
        c: dict = defaultdict(int)
        for g in gs:
            c[g["termination"]] += 1
        return {k: round(100 * v / len(gs), 1) for k, v in sorted(c.items(), key=lambda kv: -kv[1])} if gs else {}

    return {"losses": len(losses), "loss_by": dist(losses), "wins": len(wins), "win_by": dist(wins)}


def compute_stats(games: list[dict], min_games: int = 5) -> dict:
    return {
        "overall": summarize(games),
        "by_color": {c: summarize([g for g in games if g["color"] == c]) for c in ("white", "black")},
        "by_category": group_table(games, lambda g: g["category"], 1),
        "by_game_length_moves": group_table(games, _len_bucket, 1),
        "by_rating_gap": [r for r in group_table(games, _gap_bucket, 1) if r["key"]],
        "by_termination": loss_modes(games),
        "openings": opening_tables(games, min_games),
        "monthly_rating": monthly_rating(games),
        "date_range": [games[0]["date"], games[-1]["date"]] if games else None,
    }
