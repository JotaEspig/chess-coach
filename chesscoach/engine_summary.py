"""Aggregate per-game engine results into rating-aware summaries."""

from __future__ import annotations

from collections import Counter, defaultdict
from statistics import mean

from .benchmarks import band_for


def summarize_engine(results: list[dict], games_by_id: dict, version: str, settings: str) -> dict:
    if not results:
        return {"games": 0}
    acpls = [r["acpl"] for r in results if r["acpl"] is not None]
    errs = [e for r in results for e in r["errors"]]
    by_kind = Counter(e["kind"] for e in errs)
    by_phase = Counter(e["phase"] for e in errs if e["kind"] in ("mistake", "blunder"))
    elos = [games_by_id[r["id"]]["my_elo"] for r in results if games_by_id.get(r["id"], {}).get("my_elo")]
    band = band_for(mean(elos)) if elos else None
    avg = round(mean(acpls), 1) if acpls else None
    lo_hi = band["acpl_range"] if band else None
    pos = None
    if avg and lo_hi:
        pos = "above" if avg > lo_hi[1] else "below" if avg < lo_hi[0] else "within"
    total_serious = sum(by_phase.values())
    share = {p: round(100 * c / total_serious, 1) for p, c in by_phase.items()} if total_serious else {}
    blunders_per_game = round(by_kind.get("blunder", 0) / len(results), 2)
    # opening quality independent of result: eval at move 10 per family
    fam: dict = defaultdict(list)
    for r in results:
        g = games_by_id.get(r["id"])
        if g:
            fam[(g["color"], g["family"])].append(r["eval_move10_cp"])
    opening_eval = sorted(
        ({"color": c, "family": f, "games": len(v), "avg_eval_move10_cp": round(mean(v))} for (c, f), v in fam.items() if len(v) >= 3),
        key=lambda x: x["avg_eval_move10_cp"],
    )
    # time pressure vs errors
    tp = [e for e in errs if e.get("clock") is not None]
    low_clock = [e for e in tp if e["clock"] < 30]
    worst = max(share, key=share.get) if share else None
    worst_errs = sorted((e for e in errs if e["kind"] == "blunder"), key=lambda e: -e["cpl"])[:15]
    return {
        "games": len(results), "engine": version, "settings": settings,
        "avg_acpl": avg, "band": band, "acpl_vs_band": pos,
        "blunders_per_game": blunders_per_game,
        "errors_by_kind": dict(by_kind), "errors_by_phase": share, "worst_phase": worst,
        "serious_errors_with_low_clock_pct": round(100 * sum(e["kind"] in ("mistake", "blunder") for e in low_clock) / max(1, sum(e["kind"] in ("mistake", "blunder") for e in tp)), 1) if tp else None,
        "opening_eval_move10": opening_eval,
        "worst_blunders": [{"game": r_id, **e} for r_id, e in
                           [(next(r["id"] for r in results if e in r["errors"]), e) for e in worst_errs]],
        "note": "Engine values are from the given Stockfish/settings; depth is shallow, treat small differences as noise.",
    }
