# chess-coach

Analyze your chess games, find out how you really play, and get a concrete plan. A Python toolkit plus a Claude Code agent (`chess-coach`) with persistent per-player memory.

## What it does
- Ingests games from Chess.com (public API) or any PGN/zip (Lichess, SCID vs. PC exports).
- Rating-aware statistics: score vs Elo-expected, results by rating gap, color, time control, game length, how games end, per-opening tables with Wilson 95% intervals and evidence labels.
- Stockfish analysis (optional but recommended): ACPL vs a rating-band reference, errors by phase and by time pressure, opening quality independent of results (eval after move 10), worst blunders with FENs.
- Style "personality" profile (behavioral axes, archetype, strengths/weaknesses with evidence) and a prioritized improvement plan.
- Persistent local memory in `player_info/<username>/` (git-ignored, never pushed): current repertoire and next-step repertoire, curated insights, stats history to track progress.
- SCID vs. PC bridge: export filtered games as PGN and build `.si4` databases with `pgnscid`.

## Setup
```bash
python -m venv .venv && .venv/bin/pip install -e ".[dev]"
python -m chesscoach doctor     # checks Stockfish / SCID vs. PC and prints install commands
```
Stockfish is required for engine analysis; SCID vs. PC is optional. Neither is installed for you.

## Usage
With Claude Code in this folder: ask the `chess-coach` agent, e.g. "analyze my games, username `foo`". Or by hand:
```bash
python -m chesscoach fetch foo --months 6
python -m chesscoach engine foo --category blitz --since 2026-01-01 --max-games 40
python -m chesscoach analyze foo --category blitz --since 2026-01-01
python -m chesscoach scid foo --color black --family Sicilian --convert
```
Outputs: `player_info/foo/reports/<date>_analysis.md`, `stats.json`, `repertoire.md`, `insights.md`.

## Limits
Style axes are behavioral inferences from game features, not psychology. Benchmark values in `chesscoach/benchmarks.py` are rough heuristics. Small samples are flagged, not hidden.
