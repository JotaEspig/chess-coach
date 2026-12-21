"""Time-management analysis: which engine-detected errors were probably caused by the clock.

The same remaining time means very different things at 1+0 and at 15+10, so every
threshold is derived from the game's time control (base seconds + increment).
All thresholds are heuristics, not facts: labels say "probable", never "caused".
"""

from __future__ import annotations

from collections import defaultdict

SERIOUS = ("mistake", "blunder")


def parse_tc(tc: str | None) -> tuple[int, int] | None:
    """'180+2' -> (180, 2); '600' -> (600, 0); daily ('1/86400'), '-' or junk -> None."""
    if not tc or tc == "-" or tc.startswith("1/"):
        return None
    base, _, inc = tc.partition("+")
    try:
        b, i = int(base), int(inc or 0)
    except ValueError:
        return None
    return (b, i) if b > 0 else None


def low_clock_threshold(base: int, inc: int) -> float:
    """Seconds left below which the player is considered 'in time pressure'.

    max(10% of base, 5 x increment, 5s): 1+0 -> 6s, 3+2 -> 18s, 5+3 -> 30s,
    10+0 -> 60s, 15+10 -> 90s. A large increment keeps the bar higher because
    it refills the clock but does not buy thinking time in complex positions.
    """
    return max(0.10 * base, 5 * inc, 5.0)


def rushed_threshold(base: int, inc: int) -> float:
    """Seconds spent on a move at or below which it counts as 'played instantly'."""
    return max(1.5, min(5.0, 0.01 * base))


def classify_move(clock: float | None, spent: float | None, move_no: int, base: int, inc: int) -> str:
    """'time_pressure' | 'rushed' | 'normal' | 'unknown' for one of the player's moves."""
    if clock is None:
        return "unknown"
    if clock < low_clock_threshold(base, inc):
        return "time_pressure"
    if spent is not None and move_no > 10 and spent <= rushed_threshold(base, inc):
        return "rushed"
    return "normal"


def _confidence(n: int) -> str:
    return "anecdotal" if n < 10 else "moderate" if n < 30 else "solid"


def _rate(errs: int, moves: int) -> float | None:
    return round(100 * errs / moves, 1) if moves else None


def summarize_time(results: list[dict], games_by_id: dict) -> dict:
    """Aggregate per-move timing (written by engine.analyze_game) per time control.

    Each result carries `timing`: [[move_no, clock_after, seconds_spent, error_kind_or_None], ...]
    for the player's own moves.
    """
    cats: dict = defaultdict(lambda: defaultdict(int))
    total = defaultdict(int)
    open_spend: list[float] = []
    tp_entry: list[int] = []
    n_games = skipped = 0
    for r in results:
        g = games_by_id.get(r["id"]) or {}
        tc = parse_tc(g.get("time_control"))
        timing = r.get("timing")
        if not tc or not timing or all(m[1] is None for m in timing):
            skipped += 1
            continue
        base, inc = tc
        n_games += 1
        cat = g.get("category", "unknown")
        entered = None
        for move_no, clock, spent, kind in timing:
            label = classify_move(clock, spent, move_no, base, inc)
            if label == "unknown":
                continue
            serious = kind in SERIOUS
            for bucket in (cats[cat], total):
                bucket["moves"] += 1
                bucket[f"moves_{label}"] += 1
                if serious:
                    bucket["serious"] += 1
                    bucket[f"serious_{label}"] += 1
            if label == "time_pressure" and entered is None:
                entered = move_no
        if entered is not None:
            tp_entry.append(entered)
        first10 = [m[2] for m in timing if m[0] <= 10 and m[2] is not None]
        if first10:
            open_spend.append(100 * sum(first10) / base)
    if not n_games:
        return {"games": 0, "games_without_clock": skipped,
                "note": "No usable clock data (PGN needs [%clk] comments and a real-time TimeControl); time-management claims cannot be made."}

    def block(b) -> dict:
        s = b["serious"]
        return {
            "moves": b["moves"], "serious_errors": s,
            "serious_error_rate_pct": _rate(s, b["moves"]),
            "rate_in_time_pressure_pct": _rate(b["serious_time_pressure"], b["moves_time_pressure"]),
            "rate_comfortable_pct": _rate(b["serious_normal"] + b["serious_rushed"], b["moves_normal"] + b["moves_rushed"]),
            "rate_rushed_pct": _rate(b["serious_rushed"], b["moves_rushed"]),
            "rate_normal_pct": _rate(b["serious_normal"], b["moves_normal"]),
            "share_moves_in_time_pressure_pct": _rate(b["moves_time_pressure"], b["moves"]),
            "serious_in_time_pressure": b["serious_time_pressure"],
            "serious_rushed": b["serious_rushed"],
            "serious_normal": b["serious_normal"],
            "confidence": _confidence(s),
        }

    overall = block(total)
    by_cat = {c: block(b) for c, b in sorted(cats.items())}
    s = total["serious"]
    tp_share = _rate(total["serious_time_pressure"], s)
    rushed_share = _rate(total["serious_rushed"], s)
    out = {
        "games": n_games, "games_without_clock": skipped,
        "overall": overall, "by_category": by_cat,
        "serious_errors_in_time_pressure_pct": tp_share,
        "serious_errors_rushed_pct": rushed_share,
        "avg_opening_time_pct_of_base": round(sum(open_spend) / len(open_spend), 1) if open_spend else None,
        "games_reaching_time_pressure_pct": round(100 * len(tp_entry) / n_games, 1),
        "avg_move_entering_time_pressure": round(sum(tp_entry) / len(tp_entry), 1) if tp_entry else None,
        "thresholds_note": "Time pressure = clock below max(10% of base, 5 x increment, 5s) for the game's time control; "
                           "rushed = non-opening move played in <= max(1.5s, min(5s, 1% of base)) with a comfortable clock.",
        "caveat": "Heuristic attribution: an error under low time is 'probably' time-related, not proven. "
                  "Compare error rates, not single moves.",
    }
    out["advice"] = advice(out)
    return out


def advice(t: dict) -> list[dict]:
    """Coaching items driven by the numbers (each with its evidence and sample confidence)."""
    o = t["overall"]
    items: list[dict] = []
    conf = o["confidence"]
    tp, comf = o["rate_in_time_pressure_pct"], o["rate_comfortable_pct"]
    if tp is not None and comf is not None and o["serious_in_time_pressure"] >= 3 and tp >= max(1.5 * comf, comf + 3):
        items.append({
            "focus": "time pressure is costing you moves",
            "action": "Bank time earlier: aim to reach move 25 with at least the time-pressure threshold plus a margin; "
                      "use known opening lines fast and spend the saved time on critical middlegame moments. "
                      "When under the threshold, play safe, forcing, simple moves and keep the increment flowing.",
            "why": f"serious-error rate {tp}% per move under time pressure vs {comf}% otherwise "
                   f"({o['serious_in_time_pressure']} of {o['serious_errors']} serious errors, {conf} sample)",
        })
    if (t.get("serious_errors_in_time_pressure_pct") or 0) >= 35 and o["serious_errors"] >= 5:
        items.append({
            "focus": "errors cluster at low clock",
            "action": "Review your last 10 games: at which move did you drop under the threshold, and which move took the most time before that?",
            "why": f"{t['serious_errors_in_time_pressure_pct']}% of mistakes/blunders were made in time pressure",
        })
    nr, ru = o["rate_normal_pct"], o["rate_rushed_pct"]
    if ru is not None and nr is not None and o["serious_rushed"] >= 3 and ru >= max(1.5 * nr, nr + 3):
        items.append({
            "focus": "playing too fast with time to spare",
            "action": "Add a mandatory pause on every non-forced move after the opening: check opponent's checks, captures and threats "
                      "before moving, even when the clock is comfortable.",
            "why": f"{ru}% serious-error rate on near-instant moves vs {nr}% on normally-timed moves "
                   f"({o['serious_rushed']} rushed errors, {conf} sample)",
        })
    ot = t.get("avg_opening_time_pct_of_base")
    if ot is not None and ot >= 20:
        items.append({
            "focus": "too much time in the opening",
            "action": "Cap the first 10 moves at ~10-15% of the base time; if you are out of preparation, play principled moves and save your thinking for the middlegame.",
            "why": f"on average {ot}% of the base time is spent in the first 10 moves",
        })
    if (t.get("games_reaching_time_pressure_pct") or 0) >= 40:
        m = t.get("avg_move_entering_time_pressure")
        items.append({
            "focus": "frequent time scrambles",
            "action": "Set checkpoints (e.g. a third of the clock left by move 15, half by move 25) and speed up when behind schedule.",
            "why": f"{t['games_reaching_time_pressure_pct']}% of games reach time pressure" + (f", on average at move {m}" if m else ""),
        })
    return items
