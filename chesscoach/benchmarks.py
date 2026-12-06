"""Rough, EDITABLE reference values by rating band.

These are heuristic rules of thumb, not measured data: average centipawn loss (ACPL) depends on
engine, depth, time control and platform. Use them only to put a player's numbers in context,
and always present them as approximate. Adjust freely.
"""

# (low, high, expected ACPL range, expected blunders-per-game range at engine depth ~12)
BANDS = [
    (0, 1000, (90, 150), (2.5, 5.0)),
    (1000, 1400, (65, 100), (1.8, 3.5)),
    (1400, 1800, (45, 75), (1.0, 2.5)),
    (1800, 2200, (30, 55), (0.5, 1.5)),
    (2200, 4000, (18, 40), (0.2, 0.8)),
]


def band_for(rating: float | None) -> dict | None:
    if not rating:
        return None
    for lo, hi, acpl, blunders in BANDS:
        if lo <= rating < hi:
            return {"band": f"{lo}-{hi}", "acpl_range": acpl, "blunders_per_game_range": blunders,
                    "note": "approximate heuristic; see chesscoach/benchmarks.py"}
    return None
