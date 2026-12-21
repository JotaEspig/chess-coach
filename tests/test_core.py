import chess.engine
from chesscoach.games import parse_games, time_category, opening_family
from chesscoach.stats import compute_stats, wilson

PGN = """[Event "t"]
[White "Me"]
[Black "Opp"]
[Result "1-0"]
[WhiteElo "1500"]
[BlackElo "1450"]
[TimeControl "180+2"]
[ECOUrl "https://www.chess.com/openings/Italian-Game-Giuoco-Piano"]
[Termination "Me won by checkmate"]
[Link "x1"]

1. e4 {[%clk 0:03:00]} e5 2. Qh5 Nc6 3. Bc4 Nf6 4. Qxf7# 1-0
"""


def test_time_category():
    assert time_category("180+2") == "blitz" and time_category("60") == "bullet" and time_category("600") == "rapid"


def test_family():
    assert opening_family("Sicilian Defense Taimanov Variation") == "Sicilian Defense"


def test_parse_and_stats():
    recs = [r for r in parse_games(PGN, ["me"]) if "id" in r]
    assert len(recs) == 1 and recs[0]["color"] == "white" and recs[0]["result"] == "W"
    assert recs[0]["termination"] == "mate"
    s = compute_stats(recs, min_games=1)
    assert s["overall"]["games"] == 1


def test_wilson_bounds():
    lo, hi = wilson(5, 10)
    assert 0 < lo < 0.5 < hi < 1


def test_time_thresholds_scale_with_time_control():
    from chesscoach.timemgmt import parse_tc, low_clock_threshold, classify_move
    assert parse_tc("180+2") == (180, 2) and parse_tc("1/86400") is None and parse_tc("-") is None
    assert low_clock_threshold(60, 0) == 6 and low_clock_threshold(180, 2) == 18 and low_clock_threshold(900, 10) == 90
    # 40s left: panic at 15+10 or 3+2 is not the same as at 1+0
    assert classify_move(40, 20, 30, 900, 10) == "time_pressure"
    assert classify_move(40, 20, 30, 60, 0) == "normal"
    assert classify_move(120, 0.8, 30, 600, 0) == "rushed"
    assert classify_move(120, 0.8, 5, 600, 0) == "normal"  # opening moves are fast by design
    assert classify_move(None, None, 30, 600, 0) == "unknown"


def test_summarize_time_attributes_errors():
    from chesscoach.timemgmt import summarize_time
    # 3+2 blitz: threshold 18s. 40 comfortable moves with 1 error, 10 time-pressure moves with 4 errors
    timing = [[i, 100.0, 6.0, "blunder" if i == 20 else None] for i in range(1, 41)]
    timing += [[i, 10.0, 3.0, "mistake" if i % 3 == 0 else None] for i in range(41, 51)]
    res = [{"id": "a", "timing": timing}]
    s = summarize_time(res, {"a": {"time_control": "180+2", "category": "blitz"}})
    o = s["overall"]
    assert o["moves"] == 50 and o["serious_in_time_pressure"] == 3 and o["serious_normal"] == 1
    assert o["rate_in_time_pressure_pct"] == 30.0 and o["rate_comfortable_pct"] == 2.5
    assert s["serious_errors_in_time_pressure_pct"] == 75.0
    assert s["by_category"]["blitz"]["confidence"] == "anecdotal"
    assert any(a["focus"] == "time pressure is costing you moves" for a in s["advice"])


def test_summarize_time_without_clock_data():
    from chesscoach.timemgmt import summarize_time
    s = summarize_time([{"id": "a", "timing": [[1, None, None, None]]}], {"a": {"time_control": "180+2"}})
    assert s["games"] == 0 and "note" in s


def test_analyze_game_records_timing():
    import chess.engine
    from chesscoach.engine import analyze_game, find_stockfish
    path = find_stockfish()
    if not path:
        import pytest
        pytest.skip("Stockfish not installed")
    rec = next(r for r in parse_games(PGN, ["me"]) if "id" in r)
    with chess.engine.SimpleEngine.popen_uci(path) as eng:
        r = analyze_game(eng, rec, chess.engine.Limit(depth=4))
    assert r["version"] == 2 and r["timing"] and r["timing"][0][0] == 1


def test_database_catalog_and_paths(tmp_path):
    import pytest
    from chesscoach import database
    p = database.target_path("kingbase2019", tmp_path)
    assert p.name == "KingBase2019-pgn.zip" and p.parent == tmp_path
    assert database.status("kingbase2019", tmp_path) == "not downloaded"
    with pytest.raises(ValueError):
        database.target_path("nope", tmp_path)
    p.write_bytes(b"not a zip")
    with pytest.raises(ValueError):
        database.verify("kingbase2019", tmp_path)
    assert "MISMATCH" in database.status("kingbase2019", tmp_path)


def test_database_dir_is_gitignored():
    from pathlib import Path
    assert "databases/" in (Path(__file__).resolve().parent.parent / ".gitignore").read_text().split()
