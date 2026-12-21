"""Playing-style ("personality") profile derived from game features, with evidence and caveats.

Everything here is chess-behavioral inference from the games, not psychology. Each axis lists the
numbers it was computed from so the agent can cite them and flag thin samples.
"""

from __future__ import annotations

from statistics import mean

from .stats import summarize


def _pct(num: int, den: int) -> float | None:
    return round(100 * num / den, 1) if den else None


def _score(games: list[dict]) -> float | None:
    return summarize(games).get("score_pct") if games else None


def style_metrics(games: list[dict]) -> dict:
    n = len(games)
    if not n:
        return {}
    f = lambda g: g["features"]
    short = [g for g in games if (g["plies"] + 1) // 2 <= 20]
    long_ = [g for g in games if (g["plies"] + 1) // 2 >= 46]
    sacs = [g for g in games if f(g)["sac_run_plies"] >= 6]
    leads = [g for g in games if f(g)["lead_run_plies"] >= 6]
    behind = [g for g in games if f(g)["max_deficit"] >= 3]
    early_q = [g for g in games if f(g)["queens_off_ply"] and f(g)["queens_off_ply"] <= 20]
    keep_q = [g for g in games if not f(g)["queens_off_ply"] or f(g)["queens_off_ply"] > 40]
    endg = [g for g in games if f(g)["endgame_ply"]]
    ttrouble = [g for g in games if f(g).get("time_trouble_move") is not None]
    lost = [g for g in games if g["result"] == "L"]
    mates_for = [g for g in games if g["result"] == "W" and g["termination"] == "mate"]
    late_castle = [g for g in games if f(g)["castle_ply"] is None or f(g)["castle_ply"] > 20]
    return {
        "games": n,
        "short_game_share_pct": _pct(len(short), n),
        "short_game_score_pct": _score(short),
        "long_game_score_pct": _score(long_),
        "sacrifice_games_share_pct": _pct(len(sacs), n),
        "sacrifice_games_score_pct": _score(sacs),
        "lead_conversion_pct": (summarize(leads)["score_pct"] if leads else None),
        "lead_games": len(leads),
        "lost_cause_rescue_pct": (summarize(behind)["score_pct"] if behind else None),
        "behind_games": len(behind),
        "early_queen_trade_share_pct": _pct(len(early_q), n),
        "early_queen_trade_score_pct": _score(early_q),
        "queens_kept_score_pct": _score(keep_q),
        "endgame_reach_share_pct": _pct(len(endg), n),
        "endgame_score_pct": _score(endg),
        "time_trouble_share_pct": _pct(len(ttrouble), n),
        "time_trouble_score_pct": _score(ttrouble),
        "lost_on_time_share_of_losses_pct": _pct(sum(g["termination"] == "time" for g in lost), len(lost)),
        "mate_wins_share_of_wins_pct": _pct(len(mates_for), sum(g["result"] == "W" for g in games)),
        "late_or_no_castle_share_pct": _pct(len(late_castle), n),
        "avg_capture_rate": round(mean(f(g)["my_capture_rate"] for g in games if f(g)["my_capture_rate"] is not None), 3),
    }


def _clamp(x: float) -> int:
    return max(0, min(100, round(x)))


def axes_from(m: dict) -> dict:
    """0-100 axes. Missing inputs yield None rather than guesses."""
    if not m:
        return {}
    g = lambda k, d=None: m.get(k) if m.get(k) is not None else d
    return {
        "aggression": _clamp(20 + 1.2 * g("mate_wins_share_of_wins_pct", 20) + 1.0 * g("sacrifice_games_share_pct", 5)
                             + 0.4 * g("short_game_share_pct", 20) - 0.3 * g("early_queen_trade_share_pct", 20)),
        "risk_taking": _clamp(15 + 2.5 * g("sacrifice_games_share_pct", 5) + 0.6 * g("late_or_no_castle_share_pct", 20)
                              + 0.5 * g("short_game_share_pct", 20)),
        "time_pressure_prone": _clamp(2.0 * g("time_trouble_share_pct", 10) + 0.8 * g("lost_on_time_share_of_losses_pct", 10)),
        "conversion": _clamp(g("lead_conversion_pct", 50)),
        "resilience": _clamp(g("lost_cause_rescue_pct", 25) * 1.6),
        "endgame_skill": _clamp(g("endgame_score_pct", 50)),
        "long_game_strength": _clamp(g("long_game_score_pct", 50)),
    }


def archetype(axes: dict) -> dict:
    if not axes:
        return {"name": "Unknown", "description": "No data."}
    a = axes
    if a["aggression"] >= 60 and a["risk_taking"] >= 50:
        name, desc = "Initiative Hunter", "Plays for attack and initiative, accepts risk; wins fast or loses fast."
    elif a["aggression"] >= 55:
        name, desc = "Active Attacker", "Prefers direct, kingside-oriented play and tactics over slow maneuvering."
    elif a["endgame_skill"] >= 58 and a["long_game_strength"] >= 58:
        name, desc = "Patient Grinder", "Outlasts opponents; scores best in long games and endgames."
    elif a["resilience"] >= 55:
        name, desc = "Resilient Counter-Puncher", "Hard to beat when worse; often recovers material or position."
    elif a["time_pressure_prone"] >= 55:
        name, desc = "Clock-Pressed Fighter", "Decent chess hampered by time management."
    else:
        name, desc = "Balanced All-Rounder", "No extreme tendency in the measured axes; improvement is mostly about error rate."
    return {"name": name, "description": desc,
            "caveat": "Behavioral inference from game features (material swings, move counts, clocks), not engine-judged style."}


def build_profile(games: list[dict], engine_summary: dict | None = None) -> dict:
    m = style_metrics(games)
    axes = axes_from(m)
    strengths, weaknesses = [], []

    def add(lst, text, evidence):
        lst.append({"text": text, "evidence": evidence})

    if m:
        if (m.get("long_game_score_pct") or 0) >= 58 and len([g for g in games if (g['plies']+1)//2 >= 46]) >= 15:
            add(strengths, "Strong in long games", f"{m['long_game_score_pct']}% in games of 46+ moves")
        if (m.get("lead_conversion_pct") or 0) >= 75 and m["lead_games"] >= 15:
            add(strengths, "Converts material advantages", f"{m['lead_conversion_pct']}% over {m['lead_games']} games")
        if (m.get("short_game_share_pct") or 0) >= 25 and (m.get("short_game_score_pct") or 100) < 50:
            add(weaknesses, "Loses too many short games (opening/early tactical trouble)",
                f"{m['short_game_share_pct']}% of games end by move 20, scoring {m['short_game_score_pct']}%")
        if (m.get("lost_on_time_share_of_losses_pct") or 0) >= 20:
            add(weaknesses, "Time management costs games", f"{m['lost_on_time_share_of_losses_pct']}% of losses are on time")
        if (m.get("lost_cause_rescue_pct") or 100) < 20 and m["behind_games"] >= 15:
            add(weaknesses, "Rarely rescues worse positions", f"{m['lost_cause_rescue_pct']}% over {m['behind_games']} games down 3+ points of material")
        if (m.get("lead_conversion_pct") or 100) < 65 and m["lead_games"] >= 15:
            add(weaknesses, "Fails to convert material leads", f"{m['lead_conversion_pct']}% over {m['lead_games']} games")
    if engine_summary and engine_summary.get("games"):
        e = engine_summary
        if e.get("acpl_vs_band") == "above":
            add(weaknesses, "Error rate above typical for rating (engine)", f"ACPL {e['avg_acpl']} vs band {e['band']['acpl_range']}")
        tm = e.get("time_management") or {}
        tp_pct = tm.get("serious_errors_in_time_pressure_pct")
        if tm.get("games") and tp_pct is not None and tp_pct >= 35 and tm["overall"]["serious_errors"] >= 10:
            add(weaknesses, "Many mistakes come from time pressure (engine + clocks)",
                f"{tp_pct}% of mistakes/blunders made in time pressure, {tm['overall']['serious_errors']} serious errors")
        if e.get("worst_phase"):
            add(weaknesses, f"Most mistakes happen in the {e['worst_phase']}", f"error share by phase: {e['errors_by_phase']}")
    return {"metrics": m, "axes": axes, "archetype": archetype(axes), "strengths": strengths, "weaknesses": weaknesses}


def improvement_plan(profile: dict, engine_summary: dict | None, stats: dict) -> list[dict]:
    """Rule-based recommendations mapped to findings. The agent refines these in context."""
    plan = []
    axes, m = profile.get("axes", {}), profile.get("metrics", {})
    if engine_summary and engine_summary.get("errors_by_phase"):
        ph = engine_summary["errors_by_phase"]
        worst = max(ph, key=ph.get)
        advice = {
            "opening": "Reduce early errors: fewer, better-understood openings; study the first 10 moves of your top 3 lines with an engine check.",
            "middlegame": "Build a blunder check habit: before each move list opponent checks, captures and threats (CCT). Do 15 min/day of tactics under time.",
            "endgame": "Study basic endgames (rook endings, king+pawn, Lucena/Philidor) and play slower in simplified positions.",
        }
        plan.append({"focus": f"{worst} errors", "action": advice.get(worst, ""), "why": f"largest share of errors: {ph}"})
    plan += (engine_summary or {}).get("time_management", {}).get("advice", [])
    if axes.get("time_pressure_prone", 0) >= 45 and not any(p["focus"].startswith(("time pressure", "frequent time")) for p in plan):
        plan.append({"focus": "clock management", "action": "Set a per-move budget; play the first 10 moves from preparation within ~15% of the clock.", "why": f"time-pressure axis {axes['time_pressure_prone']}/100"})
    if (m.get("short_game_share_pct") or 0) >= 25 and (m.get("short_game_score_pct") or 100) < 50:
        plan.append({"focus": "early-game safety", "action": "Review every loss of 20 moves or fewer; classify as opening theory, tactic or plan error.", "why": f"{m['short_game_share_pct']}% short games at {m['short_game_score_pct']}%"})
    if (m.get("lead_conversion_pct") or 100) < 65:
        plan.append({"focus": "converting advantages", "action": "Practice 'trade when ahead' technique and winning-position drills from engine-evaluated positions.", "why": f"conversion {m['lead_conversion_pct']}%"})
    bad = [r for r in stats.get("openings", {}).get("white_family", []) + stats.get("openings", {}).get("black_family", [])
           if r.get("evidence") == "significantly_below_50"]
    for r in bad[:3]:
        plan.append({"focus": f"opening problem: {r['key']}", "action": "Review these games with the engine and decide: fix the line or replace it.",
                     "why": f"{r['score_pct']}% over {r['games']} games, CI {r['ci95']}"})
    return plan
