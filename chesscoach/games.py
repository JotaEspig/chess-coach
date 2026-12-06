"""Load PGN sources (files, directories, zips) into normalized per-player game records."""

from __future__ import annotations

import io
import json
import re
import zipfile
from pathlib import Path
from typing import Iterable, Iterator

import chess
import chess.pgn

PIECE_VALUES = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9}
_FAMILY_END = {"defense", "opening", "gambit", "attack", "game", "system", "variation", "countergambit"}


def time_category(tc: str) -> str:
    """Classify a PGN TimeControl tag ('180+2', '600', '1/86400') like Chess.com/Lichess do."""
    if not tc or tc == "-":
        return "unknown"
    if tc.startswith("1/"):
        return "daily"
    try:
        base, _, inc = tc.partition("+")
        total = int(base) + 40 * int(inc or 0)
    except ValueError:
        return "unknown"
    if total < 180:
        return "bullet"
    if total < 480:
        return "blitz"
    if total < 1500:
        return "rapid"
    return "classical"


def base_seconds(tc: str) -> int | None:
    try:
        return int(tc.split("+")[0])
    except (ValueError, AttributeError):
        return None


def opening_name(headers: chess.pgn.Headers) -> str:
    """Opening name from Opening tag, else the Chess.com ECOUrl slug (move list stripped)."""
    name = headers.get("Opening")
    if name:
        return name
    url = headers.get("ECOUrl", "")
    if not url:
        return "Unknown"
    slug = url.rsplit("/", 1)[-1]
    slug = re.sub(r"-?\d+\..*$", "", slug)
    return slug.replace("-", " ").strip() or "Unknown"


def opening_family(name: str) -> str:
    """Coarse family: tokens up to the first Defense/Opening/Gambit/Attack/Game/System."""
    toks = name.replace(":", "").split()
    for i, t in enumerate(toks):
        if t.lower() in _FAMILY_END:
            return " ".join(toks[: i + 1])
    return " ".join(toks[:2]) if toks else "Unknown"


def termination_kind(term: str, result: str, my_result: str) -> str:
    t = (term or "").lower()
    if "checkmate" in t:
        return "mate"
    if "time" in t and "insufficient" not in t:
        return "time"
    if "resign" in t:
        return "resign"
    if "abandon" in t:
        return "abandoned"
    if "stalemate" in t or "repetition" in t or "agreement" in t or "insufficient" in t or "50" in t:
        return "draw"
    if result == "1/2-1/2":
        return "draw"
    return "other"


def _material(board: chess.Board) -> tuple[int, int]:
    w = sum(PIECE_VALUES[p.piece_type] for p in board.piece_map().values() if p.color and p.piece_type in PIECE_VALUES)
    b = sum(PIECE_VALUES[p.piece_type] for p in board.piece_map().values() if not p.color and p.piece_type in PIECE_VALUES)
    return w, b


def _nonpawn(board: chess.Board) -> int:
    return sum(
        PIECE_VALUES[p.piece_type] for p in board.piece_map().values() if p.piece_type not in (chess.PAWN, chess.KING)
    )


def extract_features(game: chess.pgn.Game, my_color: bool, base: int | None) -> dict:
    """One pass over the game collecting style/phase features (from my point of view)."""
    board = game.board()
    diffs: list[int] = []
    my_clocks: list[float] = []
    queens_off = None
    endgame_ply = None
    castle_ply = None
    castle_side = None
    my_captures = 0
    my_moves = 0
    my_pawn_moves_first10 = 0
    first_capture_ply = None
    ply = 0
    for node in game.mainline():
        mv = node.move
        mover = board.turn
        piece = board.piece_at(mv.from_square)
        if mover == my_color:
            my_moves += 1
            if board.is_capture(mv):
                my_captures += 1
            if piece and piece.piece_type == chess.PAWN and my_moves <= 10:
                my_pawn_moves_first10 += 1
            if board.is_castling(mv) and castle_ply is None:
                castle_ply = ply + 1
                castle_side = "short" if chess.square_file(mv.to_square) > 4 else "long"
            clk = node.clock()
            if clk is not None:
                my_clocks.append(clk)
        if board.is_capture(mv) and first_capture_ply is None:
            first_capture_ply = ply + 1
        board.push(mv)
        ply += 1
        w, b = _material(board)
        diffs.append((w - b) if my_color else (b - w))
        if queens_off is None and not board.pieces(chess.QUEEN, True) and not board.pieces(chess.QUEEN, False):
            queens_off = ply
        if endgame_ply is None and _nonpawn(board) <= 24:
            endgame_ply = ply
    f: dict = {
        "plies": ply,
        "queens_off_ply": queens_off,
        "endgame_ply": endgame_ply,
        "castle_ply": castle_ply,
        "castle_side": castle_side,
        "first_capture_ply": first_capture_ply,
        "my_capture_rate": round(my_captures / my_moves, 3) if my_moves else None,
        "max_deficit": -min(diffs) if diffs and min(diffs) < 0 else 0,
        "max_lead": max(diffs) if diffs and max(diffs) > 0 else 0,
        "final_diff": diffs[-1] if diffs else 0,
        "pawn_moves_first10": my_pawn_moves_first10,
    }
    # sustained material deficit >= 2 for >= 6 consecutive plies (sacrifice / gambit proxy)
    run = best = 0
    for d in diffs:
        run = run + 1 if d <= -2 else 0
        best = max(best, run)
    f["sac_run_plies"] = best
    # sustained lead >= 2 for >= 6 plies (a position worth converting)
    run = best = 0
    for d in diffs:
        run = run + 1 if d >= 2 else 0
        best = max(best, run)
    f["lead_run_plies"] = best
    if my_clocks:
        f["min_clock"] = round(min(my_clocks), 1)
        f["final_clock"] = round(my_clocks[-1], 1)
        if base:
            f["final_clock_frac"] = round(my_clocks[-1] / base, 3)
            low = next((i for i, c in enumerate(my_clocks) if c < 0.15 * base), None)
            f["time_trouble_move"] = (low + 1) if low is not None else None
    return f


def parse_games(pgn_text: str, players: Iterable[str]) -> Iterator[dict]:
    """Yield normalized records for games involving any of `players` (case-insensitive)."""
    names = {p.lower() for p in players}
    stream = io.StringIO(pgn_text)
    while True:
        try:
            game = chess.pgn.read_game(stream)
        except Exception:
            yield {"_error": "unparseable game"}
            continue
        if game is None:
            return
        h = game.headers
        if h.get("Variant", "Standard").lower() not in ("standard", "chess") or h.get("SetUp") == "1":
            yield {"_skipped": "variant_or_setup"}
            continue
        white, black = h.get("White", ""), h.get("Black", "")
        if white.lower() in names:
            color = chess.WHITE
        elif black.lower() in names:
            color = chess.BLACK
        else:
            yield {"_skipped": "player_not_in_game"}
            continue
        res = h.get("Result", "*")
        if res == "*":
            yield {"_skipped": "unfinished"}
            continue
        mine = {"1-0": chess.WHITE, "0-1": chess.BLACK}.get(res)
        my_result = "D" if res == "1/2-1/2" else ("W" if mine == color else "L")

        def elo(tag: str) -> int | None:
            try:
                return int(h.get(tag, ""))
            except ValueError:
                return None

        tc = h.get("TimeControl", "-")
        try:
            moves = [n.move.uci() for n in game.mainline()]
            feats = extract_features(game, color, base_seconds(tc))
        except Exception:
            yield {"_error": "illegal or broken movetext"}
            continue
        if not moves:
            yield {"_skipped": "no_moves"}
            continue
        exporter = chess.pgn.StringExporter(headers=True, variations=False, comments=True)
        name = opening_name(h)
        yield {
            "id": h.get("Link") or f"{white}-{black}-{h.get('UTCDate', h.get('Date', ''))}-{h.get('UTCTime', '')}-{len(moves)}",
            "date": (h.get("UTCDate") or h.get("Date") or "????.??.??").replace(".", "-"),
            "time": h.get("UTCTime", ""),
            "color": "white" if color == chess.WHITE else "black",
            "result": my_result,
            "my_elo": elo("WhiteElo" if color == chess.WHITE else "BlackElo"),
            "opp_elo": elo("BlackElo" if color == chess.WHITE else "WhiteElo"),
            "opponent": black if color == chess.WHITE else white,
            "time_control": tc,
            "category": time_category(tc),
            "eco": h.get("ECO", "?"),
            "opening": name,
            "family": opening_family(name),
            "first_move": moves[0],
            "termination": termination_kind(h.get("Termination", ""), res, my_result),
            "plies": len(moves),
            "moves_uci": moves,
            "features": feats,
            "pgn": game.accept(exporter),
        }


def read_sources(paths: Iterable[Path]) -> Iterator[tuple[str, str]]:
    """Yield (label, pgn_text) from .pgn files, directories (recursive) and .zip archives.

    Zip members are read in memory and never extracted to disk (no path traversal risk).
    Content is treated strictly as data.
    """
    for p in paths:
        p = Path(p)
        if p.is_dir():
            for f in sorted(p.rglob("*.pgn")):
                yield str(f), f.read_text(encoding="utf-8", errors="replace")
        elif p.suffix.lower() == ".zip":
            with zipfile.ZipFile(p) as z:
                for info in z.infolist():
                    if info.filename.lower().endswith(".pgn") and not info.is_dir():
                        if info.file_size > 500 * 1024 * 1024:
                            continue
                        yield f"{p}!{info.filename}", z.read(info).decode("utf-8", errors="replace")
        elif p.suffix.lower() == ".pgn":
            yield str(p), p.read_text(encoding="utf-8", errors="replace")


def import_games(paths: Iterable[Path], players: Iterable[str]) -> tuple[list[dict], dict]:
    """Parse sources, de-duplicate, and return (games, validation report)."""
    games: dict[str, dict] = {}
    report = {"files": 0, "parsed": 0, "duplicates": 0, "errors": 0, "skipped": {}}
    for _label, text in read_sources(paths):
        report["files"] += 1
        for rec in parse_games(text, players):
            if "_error" in rec:
                report["errors"] += 1
            elif "_skipped" in rec:
                report["skipped"][rec["_skipped"]] = report["skipped"].get(rec["_skipped"], 0) + 1
            elif rec["id"] in games:
                report["duplicates"] += 1
            else:
                games[rec["id"]] = rec
                report["parsed"] += 1
    out = sorted(games.values(), key=lambda g: (g["date"], g["time"]))
    if out:
        report["date_range"] = [out[0]["date"], out[-1]["date"]]
        report["categories"] = {}
        for g in out:
            report["categories"][g["category"]] = report["categories"].get(g["category"], 0) + 1
    return out, report


def save_games(path: Path, games: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as fh:
        for g in games:
            fh.write(json.dumps(g, ensure_ascii=False) + "\n")


def load_games(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8") as fh:
        return [json.loads(line) for line in fh if line.strip()]
