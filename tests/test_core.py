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
