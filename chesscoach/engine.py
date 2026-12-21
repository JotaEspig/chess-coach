"""Stockfish integration over UCI (via python-chess). Never installs anything silently."""

from __future__ import annotations

import json
import platform
import shutil
from pathlib import Path

import chess
import chess.engine
import chess.pgn

from .games import PIECE_VALUES
from .timemgmt import parse_tc

# Bump when the per-game result layout changes; older cached results are re-analyzed.
RESULT_VERSION = 2

INSTALL_HINTS = {
    "Linux": "Arch: `sudo pacman -S stockfish` | Debian/Ubuntu: `sudo apt install stockfish` | Fedora: `sudo dnf install stockfish`",
    "Darwin": "`brew install stockfish`",
    "Windows": "Download from https://stockfishchess.org/download/ and add stockfish.exe to PATH (or set STOCKFISH_PATH).",
}


class EngineMissing(RuntimeError):
    pass


def find_stockfish(explicit: str | None = None) -> str | None:
    import os

    for cand in (explicit, os.environ.get("STOCKFISH_PATH")):
        if cand and Path(cand).exists():
            return cand
    for name in ("stockfish", "stockfish-ubuntu-x86-64-avx2", "stockfish_x64_avx2"):
        p = shutil.which(name)
        if p:
            return p
    for p in ("/usr/games/stockfish", "/usr/local/bin/stockfish", "/opt/homebrew/bin/stockfish"):
        if Path(p).exists():
            return p
    return None


def missing_message() -> str:
    hint = INSTALL_HINTS.get(platform.system(), "See https://stockfishchess.org/download/")
    return f"Stockfish was not found. Please install it and re-run (or set STOCKFISH_PATH).\n  {hint}"


def win_pct(cp: float) -> float:
    """Lichess-style winning chances (0-100) from a centipawn score."""
    return 50 + 50 * (2 / (1 + 2.718281828 ** (-0.00368208 * cp)) - 1)


def classify(wp_loss: float) -> str | None:
    if wp_loss >= 20:
        return "blunder"
    if wp_loss >= 10:
        return "mistake"
    if wp_loss >= 5:
        return "inaccuracy"
    return None


def phase_of(board: chess.Board) -> str:
    if board.fullmove_number <= 10:
        return "opening"
    nonpawn = sum(PIECE_VALUES[p.piece_type] for p in board.piece_map().values() if p.piece_type not in (chess.PAWN, chess.KING))
    return "endgame" if nonpawn <= 24 else "middlegame"


def analyze_game(engine: chess.engine.SimpleEngine, g: dict, limit: chess.engine.Limit) -> dict:
    """Evaluate every position once; derive per-move loss for the player's own moves only."""
    game = chess.pgn.read_game(__import__("io").StringIO(g["pgn"]))
    me = chess.WHITE if g["color"] == "white" else chess.BLACK
    board = game.board()
    nodes = list(game.mainline())
    boards = [board.copy()]
    for n in nodes:
        board.push(n.move)
        boards.append(board.copy())
    evals: list[int] = []  # centipawns, side-to-move POV
    for b in boards:
        if b.is_game_over():
            evals.append(0 if not b.is_checkmate() else -1000)
            continue
        info = engine.analyse(b, limit)
        evals.append(info["score"].relative.score(mate_score=1000))
    moves, cpls, errors, timing = 0, [], [], []
    tc = parse_tc(g.get("time_control"))
    base, inc = tc if tc else (None, 0)
    prev_clock = float(base) if base else None  # my clock before my next move
    for i, n in enumerate(nodes):
        b = boards[i]
        if b.turn != me:
            continue
        before = max(-1000, min(1000, evals[i]))
        after = max(-1000, min(1000, -evals[i + 1]))
        cpl = max(0, before - after)
        wl = max(0.0, win_pct(before) - win_pct(after))
        moves += 1
        cpls.append(min(cpl, 500))
        kind = classify(wl)
        clk = n.clock()
        spent = round(max(0.0, prev_clock - clk + inc), 1) if clk is not None and prev_clock is not None else None
        prev_clock = clk if clk is not None else prev_clock
        timing.append([b.fullmove_number, clk, spent, kind])
        if kind:
            errors.append({
                "move_no": b.fullmove_number, "san": b.san(n.move), "fen": b.fen(), "kind": kind,
                "phase": phase_of(b), "cpl": cpl, "eval_before_cp": before,
                "clock": clk, "spent": spent,
            })
    # eval at the end of the opening (after move 10 of each side), from my point of view
    idx = min(20, len(boards) - 1)
    ev10 = evals[idx] if boards[idx].turn == me else -evals[idx]
    return {
        "id": g["id"], "moves": moves,
        "acpl": round(sum(cpls) / len(cpls), 1) if cpls else None,
        "eval_move10_cp": max(-1000, min(1000, ev10)),
        "errors": errors,
        "timing": timing,
        "version": RESULT_VERSION,
    }


def load_cache(path: Path) -> dict:
    cache = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                r = json.loads(line)
                cache[(r["id"], r["settings"])] = r
    return cache


def run_analysis(games: list[dict], cache_path: Path, engine_path: str | None = None,
                 depth: int | None = 12, movetime: float | None = None, max_games: int = 40,
                 progress=print) -> tuple[list[dict], str, str]:
    path = find_stockfish(engine_path)
    if not path:
        raise EngineMissing(missing_message())
    limit = chess.engine.Limit(depth=depth) if movetime is None else chess.engine.Limit(time=movetime)
    settings = f"depth={depth}" if movetime is None else f"time={movetime}"
    cache = load_cache(cache_path)
    todo = games[-max_games:]
    results = []
    with chess.engine.SimpleEngine.popen_uci(path) as eng:
        version = eng.id.get("name", "stockfish")
        for i, g in enumerate(todo, 1):
            key = (g["id"], settings)
            if key in cache and cache[key].get("version") == RESULT_VERSION:
                results.append(cache[key])
                continue
            r = analyze_game(eng, g, limit)
            r["settings"] = settings
            results.append(r)
            with cache_path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(r) + "\n")
            progress(f"[{i}/{len(todo)}] analyzed {g['date']} ({r['acpl']} ACPL)")
    return results, version, settings
