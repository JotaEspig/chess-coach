"""Markdown report generation (English; the agent translates/narrates for the user)."""

from __future__ import annotations

import datetime as dt

from .style import improvement_plan


def _table(rows, cols, heads):
    out = ["| " + " | ".join(heads) + " |", "|" + "|".join("---" for _ in heads) + "|"]
    for r in rows:
        out.append("| " + " | ".join(str(r.get(c, "")) for c in cols) + " |")
    return "\n".join(out)


def _ci(r):
    return f"{r['ci95'][0]}-{r['ci95'][1]}"


def _time_section(t: dict | None) -> list[str]:
    if not t:
        return []
    if not t.get("games"):
        return ["### Time management", f"_{t.get('note', 'No clock data.')}_", ""]
    o = t["overall"]
    L = ["### Time management (probable time-related errors)",
         f"- Games with clock data: {t['games']} ({t['games_without_clock']} without); sample confidence: {o['confidence']} ({o['serious_errors']} mistakes+blunders)",
         f"- Serious-error rate per move: **{o['rate_in_time_pressure_pct']}%** in time pressure vs **{o['rate_comfortable_pct']}%** with a comfortable clock "
         f"(rushed moves: {o['rate_rushed_pct']}%, normal: {o['rate_normal_pct']}%)",
         f"- Mistakes+blunders by probable cause: time pressure {t['serious_errors_in_time_pressure_pct']}%, rushed {t['serious_errors_rushed_pct']}%",
         f"- Games reaching time pressure: {t['games_reaching_time_pressure_pct']}% (avg move: {t['avg_move_entering_time_pressure']}); "
         f"time spent in first 10 moves: {t['avg_opening_time_pct_of_base']}% of base",
         "", "| Time control | Moves | Serious errors | In time pressure | Rate TP % | Rate other % | Moves in TP % | Confidence |", "|---|---:|---:|---:|---:|---:|---:|---|"]
    for c, b in t["by_category"].items():
        L.append(f"| {c} | {b['moves']} | {b['serious_errors']} | {b['serious_in_time_pressure']} | {b['rate_in_time_pressure_pct']} | "
                 f"{b['rate_comfortable_pct']} | {b['share_moves_in_time_pressure_pct']} | {b['confidence']} |")
    L += ["", f"_{t['thresholds_note']} {t['caveat']}_", ""]
    if t["advice"]:
        L += ["Time-management coaching:"] + [f"- **{a['focus']}**: {a['action']} _(why: {a['why']})_" for a in t["advice"]] + [""]
    return L


def render(user: str, stats: dict, profile: dict, engine: dict | None, scope: dict) -> str:
    o = stats["overall"]
    L = [f"# Analysis - {user} ({dt.date.today().isoformat()})", ""]
    L += ["## Scope and data quality",
          f"- Games analyzed: **{o['games']}** ({scope.get('category', 'all categories')}), {stats['date_range'][0]} to {stats['date_range'][1]}",
          f"- Average rating {o['avg_my_elo']} vs opponents {o['avg_opp_elo']}",
          f"- Overall score {o['score_pct']}% (95% CI {_ci(o)}); expected from ratings {o.get('expected_pct')}%, over/under expected {o.get('over_expected_pct')} pts",
          "- Score = wins + 0.5 x draws. Intervals are Wilson 95%. Rows marked `anecdotal` have fewer than 15 games.", ""]
    for c, s in stats["by_color"].items():
        if s["games"]:
            L.append(f"- As {c}: {s['games']} games, {s['score_pct']}% (CI {_ci(s)})")
    L += ["", "## By time control", _table(stats["by_category"], ["key", "games", "score_pct", "avg_opp_elo"], ["Category", "Games", "Score %", "Avg opp"]), ""]
    L += ["## Results by rating gap", _table(stats["by_rating_gap"], ["key", "games", "score_pct", "evidence"], ["Gap", "Games", "Score %", "Evidence"]), ""]
    L += ["## Game length", _table(stats["by_game_length_moves"], ["key", "games", "score_pct"], ["Moves", "Games", "Score %"]), ""]
    t = stats["by_termination"]
    L += ["## How games end", f"- Losses ({t['losses']}): {t['loss_by']}", f"- Wins ({t['wins']}): {t['win_by']}", ""]
    cols, heads = ["key", "games", "win", "draw", "loss", "score_pct", "ci", "avg_opp_elo", "over_expected_pct", "evidence"], \
        ["Opening", "Games", "W", "D", "L", "Score %", "95% CI", "Avg opp", "vs expected", "Evidence"]
    for title, k in (("White - by family", "white_family"), ("Black - by first move faced", "black_vs_first_move"), ("Black - by defense family", "black_family")):
        rows = [dict(r, ci=_ci(r)) for r in stats["openings"][k][:15]]
        L += [f"## Openings: {title}", _table(rows, cols, heads), ""]
    L += ["_Win rate is not opening quality: weigh sample size, opponent strength and, when available, the engine eval after the opening._", ""]
    if engine and engine.get("games"):
        L += ["## Engine analysis", f"- {engine['games']} games with {engine['engine']} ({engine['settings']})",
              f"- Average centipawn loss: **{engine['avg_acpl']}**; rating band reference: {engine['band']} -> **{engine['acpl_vs_band']}** the typical range",
              f"- Blunders per game: {engine['blunders_per_game']}; errors: {engine['errors_by_kind']}",
              f"- Share of mistakes+blunders by phase: {engine['errors_by_phase']}",
              f"- Serious errors made in time pressure (threshold scaled to each time control): {engine['serious_errors_with_low_clock_pct']}%", ""]
        L += _time_section(engine.get("time_management"))
        if engine["opening_eval_move10"]:
            rows = engine["opening_eval_move10"]
            L += ["### Opening quality independent of results (eval after move 10, your POV, centipawns)",
                  _table(rows, ["color", "family", "games", "avg_eval_move10_cp"], ["Color", "Family", "Games", "Avg cp"]), ""]
        L += ["### Worst blunders (verify these positions)",
              _table(engine["worst_blunders"][:10], ["game", "move_no", "san", "phase", "cpl", "fen"], ["Game", "Move", "Played", "Phase", "CP lost", "FEN"]), ""]
    else:
        L += ["## Engine analysis", "_Not run. Install Stockfish and run `python -m chesscoach engine <user>`; until then error-type claims are unverified._", ""]
    a = profile["archetype"]
    L += ["## Player profile", f"**{a['name']}** - {a['description']}", f"_{a['caveat']}_", "",
          "| Axis | 0-100 |", "|---|---:|"] + [f"| {k} | {v} |" for k, v in profile["axes"].items()]
    L += ["", "### Strengths"] + ([f"- {s['text']} ({s['evidence']})" for s in profile["strengths"]] or ["- none established with enough evidence"])
    L += ["", "### Weaknesses"] + ([f"- {s['text']} ({s['evidence']})" for s in profile["weaknesses"]] or ["- none established with enough evidence"])
    L += ["", "## Improvement plan (rule-based draft)"]
    for p in improvement_plan(profile, engine, stats):
        L.append(f"- **{p['focus']}**: {p['action']} _(why: {p['why']})_")
    return "\n".join(L) + "\n"
