# chess-coach

Analyze your chess games, find out how you really play, and get a concrete plan. A Python toolkit plus a Claude Code agent (`chess-coach`) with persistent per-player memory.

## What it does
- Ingests games from Chess.com (public API) or any PGN/zip (Lichess, SCID vs. PC exports).
- Rating-aware statistics: score vs Elo-expected, results by rating gap, color, time control, game length, how games end, per-opening tables with Wilson 95% intervals and evidence labels.
- Stockfish analysis (optional but recommended): ACPL vs a rating-band reference, errors by phase and by time pressure, opening quality independent of results (eval after move 10), worst blunders with FENs.
- Style "personality" profile (behavioral axes, archetype, strengths/weaknesses with evidence) and a prioritized improvement plan.
- Persistent local memory in `player_info/<username>/` (git-ignored, never pushed): current repertoire and next-step repertoire, curated insights, stats history to track progress.
- Optional reference database (`db` command): downloads a free master-game database (KingBase 2019) into the git-ignored `databases/` folder for opening study. Ask the agent: "download the KingBase database".
- SCID vs. PC bridge: export filtered games as PGN and build `.si4` databases with `pgnscid`.

## Setup
```bash
python -m venv .venv && .venv/bin/pip install -e ".[dev]"
python -m chesscoach doctor     # checks Stockfish / SCID vs. PC and prints install commands
```
Stockfish is required for engine analysis; SCID vs. PC is optional. Neither is installed for you.

## Using the agent
1. Install [Claude Code](https://claude.com/claude-code), clone this repo and `cd` into it (the agent lives in `.claude/agents/chess-coach.md` and is picked up automatically).
2. Run the setup above, and install Stockfish if `doctor` says it is missing.
3. Start `claude` in the repo root and talk to the agent, either by naming it or by just describing the task:

```text
> Use the chess-coach agent to analyze my Chess.com games. My username is foo, I play mostly blitz.
```
You can also type `@` and pick `chess-coach (agent)`, or start a whole session as the agent with `claude --agent chess-coach`.

What happens: the agent creates `player_info/foo/`, downloads and validates your games (count, time controls, date range, duplicates), runs Stockfish if available, and replies with your strengths, weaknesses, problem openings, when you tend to err, your playing-style profile and a prioritized improvement plan. Everything is saved, so next session it starts from your previous insights and shows your progress.

More prompts to try:
```text
> Re-analyze foo using only games since 2026-06-01 and compare with last time.
> Which of my openings as Black are actually costing me points? Check with the engine.
> Design a new repertoire for me. I like imbalanced positions and can study 30 min per session.
> Import this Lichess export (~/Downloads/lichess_foo.pgn.zip) and merge it with my games.
> Export my Sicilian games to SCID vs. PC.
```
Stockfish missing? The agent will ask you to install it and continue without engine claims until you do.

## Usage (CLI only)
You can also run the toolkit by hand, without the agent:
```bash
python -m chesscoach fetch foo --months 6
python -m chesscoach engine foo --category blitz --since 2026-01-01 --max-games 40
python -m chesscoach analyze foo --category blitz --since 2026-01-01
python -m chesscoach scid foo --color black --family Sicilian --convert
python -m chesscoach db list              # available reference databases and download status
python -m chesscoach db get kingbase2019  # ~459 MB zip into databases/ (git-ignored)
```
Outputs: `player_info/foo/reports/<date>_analysis.md`, `stats.json`, `repertoire.md`, `insights.md`.

## Limits
Style axes are behavioral inferences from game features, not psychology. Benchmark values in `chesscoach/benchmarks.py` are rough heuristics. Small samples are flagged, not hidden.
