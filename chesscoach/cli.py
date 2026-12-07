"""Command line entry point: python -m chesscoach <command> ..."""

from __future__ import annotations

import argparse
import datetime as dt
import sys
from collections import Counter
from pathlib import Path

from . import engine as eng
from . import database, fetch, scid, store
from .engine_summary import summarize_engine
from .games import import_games, load_games, save_games
from .paths import PlayerDir
from .report import render
from .stats import compute_stats
from .style import build_profile


def _games_for(pd: PlayerDir, category: str | None, since: str | None):
    games = load_games(pd.games_jsonl)
    if not games:
        sys.exit(f"No games for {pd.username}. Run `fetch` or `import` first.")
    if category == "auto":
        category = Counter(g["category"] for g in games).most_common(1)[0][0]
    if category and category != "all":
        games = [g for g in games if g["category"] == category]
    if since:
        games = [g for g in games if g["date"] >= since]
    if not games:
        sys.exit("No games left after filters.")
    return games, {"category": category or "all", "since": since}


def cmd_init(a):
    pd = PlayerDir(a.player)
    store.init_player(pd, a.platform, a.alias or None)
    print(f"Initialized {pd.base}")


def cmd_doctor(a):
    import chess
    sf, sc = eng.find_stockfish(), scid.find_scid()
    print(f"python-chess : {chess.__version__}")
    print(f"Stockfish    : {sf or 'MISSING'}")
    print(f"SCID vs. PC  : {sc['gui'] or 'not found (optional)'}  pgnscid: {sc['pgnscid'] or 'not found (optional)'}")
    if not sf:
        print("\n" + eng.missing_message())
    if not sc["pgnscid"]:
        print("\n(optional) " + scid.missing_message())
    sys.exit(0 if sf else 2)


def _ingest(pd: PlayerDir, sources: list[Path], merge: bool = True):
    new, rep = import_games(sources, store.aliases(pd))
    old = {g["id"]: g for g in load_games(pd.games_jsonl)} if merge else {}
    before = len(old)
    for g in new:
        old[g["id"]] = g
    allg = sorted(old.values(), key=lambda g: (g["date"], g["time"]))
    save_games(pd.games_jsonl, allg)
    print(f"Validation: {rep}")
    print(f"Stored {len(allg)} games total ({len(allg) - before} new). Categories: {dict(Counter(g['category'] for g in allg))}")


def cmd_fetch(a):
    pd = PlayerDir(a.player)
    store.init_player(pd)
    files = fetch.fetch_chesscom(a.player, pd.raw_dir, a.months)
    print(f"Downloaded {len(files)} monthly archives to {pd.raw_dir}")
    _ingest(pd, [pd.raw_dir])


def cmd_import(a):
    pd = PlayerDir(a.player)
    store.init_player(pd)
    _ingest(pd, [Path(p) for p in a.paths])


def _load_engine_summary(pd: PlayerDir):
    return store.read_json(pd.games_dir / "engine_summary.json")


def cmd_engine(a):
    pd = PlayerDir(a.player)
    games, scope = _games_for(pd, a.category, a.since)
    try:
        res, ver, settings = eng.run_analysis(games, pd.engine_cache, a.engine_path, a.depth, a.movetime, a.max_games)
    except eng.EngineMissing as e:
        sys.exit(str(e))
    summ = summarize_engine(res, {g["id"]: g for g in games}, ver, settings)
    summ["scope"] = scope
    store.write_json(pd.games_dir / "engine_summary.json", summ)
    print(f"Engine summary saved. ACPL {summ['avg_acpl']} over {summ['games']} games ({summ['acpl_vs_band']} typical range).")


def cmd_analyze(a):
    pd = PlayerDir(a.player)
    store.init_player(pd)
    games, scope = _games_for(pd, a.category, a.since)
    stats = compute_stats(games, a.min_games)
    summ = _load_engine_summary(pd)
    profile = build_profile(games, summ)
    scope["games"] = len(games)
    store.snapshot(pd, stats, profile, summ, scope)
    store.update_observed_repertoire(pd, stats)
    pd.reports_dir.mkdir(parents=True, exist_ok=True)
    out = pd.reports_dir / f"{dt.date.today().isoformat()}_analysis.md"
    out.write_text(render(pd.username, stats, profile, summ, scope), encoding="utf-8")
    print(f"Report: {out}\nStats : {pd.stats_json}\nArchetype: {profile['archetype']['name']}")
    if not summ:
        print("Note: no engine data. Run `engine` (requires Stockfish) for error-level analysis.")


def cmd_scid(a):
    pd = PlayerDir(a.player)
    games, _ = _games_for(pd, a.category, None)
    dest = Path(a.out) if a.out else pd.games_dir / "scid" / f"{pd.username}.pgn"
    n = scid.export_pgn(games, dest, a.color, a.family)
    print(f"Exported {n} games to {dest}")
    if a.convert:
        try:
            print(f"SCID database: {scid.convert_to_scid(dest)}")
        except FileNotFoundError as e:
            sys.exit(str(e))


def cmd_status(a):
    pd = PlayerDir(a.player)
    games = load_games(pd.games_jsonl)
    print(f"{pd.username}: {len(games)} games stored")
    for f in (pd.profile_json, pd.stats_json, pd.repertoire_md, pd.insights_md):
        print(f"  {'ok ' if f.exists() else 'MISSING'} {f.relative_to(pd.base.parent.parent)}")


def cmd_db(a):
    if a.action == "list":
        for name, meta in database.CATALOG.items():
            print(f"{name:18} {database.status(name):28} {meta['desc']}")
        return
    if not a.name:
        sys.exit("Usage: db get <name> | db path <name> | db list")
    try:
        if a.action == "path":
            print(database.target_path(a.name))
            return
        def prog(done, total):
            print(f"\r  {done / 1e6:.0f}/{total / 1e6:.0f} MB", end="", flush=True)
        dest = database.download(a.name, force=a.force, progress=prog)
    except ValueError as e:
        sys.exit(str(e))
    print(f"\nSaved {dest} (git-ignored). Zips are read in memory, never extracted.")


def main(argv=None):
    p = argparse.ArgumentParser(prog="chesscoach")
    sub = p.add_subparsers(dest="cmd", required=True)

    def add(name, fn, help_):
        sp = sub.add_parser(name, help=help_)
        sp.set_defaults(fn=fn)
        return sp

    sp = add("init", cmd_init, "create player_info/<player>/ with templates")
    sp.add_argument("player"); sp.add_argument("--platform", default="chess.com"); sp.add_argument("--alias", action="append")
    add("doctor", cmd_doctor, "check Stockfish / SCID availability")
    sp = add("fetch", cmd_fetch, "download games from Chess.com and ingest")
    sp.add_argument("player"); sp.add_argument("--months", type=int, default=6)
    sp = add("import", cmd_import, "ingest PGN files / directories / zips (SCID exports, Lichess, etc.)")
    sp.add_argument("player"); sp.add_argument("paths", nargs="+")
    for name, fn, h in (("analyze", cmd_analyze, "stats + style profile + report + persistence"),
                        ("engine", cmd_engine, "Stockfish per-move analysis (needs Stockfish)")):
        sp = add(name, fn, h)
        sp.add_argument("player")
        sp.add_argument("--category", default="auto", help="bullet|blitz|rapid|classical|daily|all|auto (most played)")
        sp.add_argument("--since", help="YYYY-MM-DD lower bound")
        if name == "analyze":
            sp.add_argument("--min-games", type=int, default=5)
        else:
            sp.add_argument("--depth", type=int, default=12); sp.add_argument("--movetime", type=float)
            sp.add_argument("--max-games", type=int, default=40); sp.add_argument("--engine-path")
    sp = add("scid", cmd_scid, "export games as PGN for SCID vs. PC (optionally convert with pgnscid)")
    sp.add_argument("player"); sp.add_argument("--category", default="all"); sp.add_argument("--color", choices=["white", "black"])
    sp.add_argument("--family"); sp.add_argument("--out"); sp.add_argument("--convert", action="store_true")
    sp = add("db", cmd_db, "list / download free reference game databases into databases/ (git-ignored)")
    sp.add_argument("action", choices=["list", "get", "path"]); sp.add_argument("name", nargs="?"); sp.add_argument("--force", action="store_true")
    sp = add("status", cmd_status, "show what is stored for a player")
    sp.add_argument("player")
    a = p.parse_args(argv)
    a.fn(a)


if __name__ == "__main__":
    main()
