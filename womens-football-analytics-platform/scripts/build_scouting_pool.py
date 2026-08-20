"""
Builds the full-season detailed scouting pool for WSL 2023/24 (132 matches,
265 players with >=90 minutes) -- pressure resistance, footedness, build-up
involvement, everything from src/analytics/scouting.py, computed across a
real full season rather than a handful of matches.

This is what produced the cached wsl_full_season_scouting_pool.parquet
shipped in data/cache/. Re-run to rebuild from scratch, or swap the
competition/season below to build the same kind of pool for any other
league in src/data/womens_leagues.py (Liga F, Frauen-Bundesliga, Serie A
Women, NWSL, etc).

Usage:
    python3 scripts/build_wsl_scouting_pool.py
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pandas as pd
from src.analytics.spadl_actions import load_spadl_for_competition, fit_and_cache_xt_model_multi, rate_actions
from src.analytics.scouting import build_full_scouting_report
from src.data.womens_leagues import WOMENS_COMPETITIONS

# Change these two (and LEAGUE_NAME for the output filename) to build another
# league's pool. See src/data/womens_leagues.py for all available options.
COMPETITION_ID, SEASON_ID = 37, 281  # WSL 2023/24
LEAGUE_NAME = "wsl"

if __name__ == "__main__":
    t0 = time.time()
    actions = load_spadl_for_competition(COMPETITION_ID, SEASON_ID)
    match_ids = actions.source_match_id.unique().tolist()
    print(f"{len(match_ids)} matches, {len(actions)} actions", flush=True)

    all_comps = [(c[0], c[1]) for c in WOMENS_COMPETITIONS]
    xt = fit_and_cache_xt_model_multi(all_comps, cache_key="womens_full_v2")  # reuses cached model
    rated = rate_actions(actions, xt)

    profiles = build_full_scouting_report(actions, rated, match_ids)
    out_path = f"data/cache/{LEAGUE_NAME}_full_season_scouting_pool.parquet"
    profiles.to_parquet(out_path)
    print(f"DONE in {time.time() - t0:.0f}s -- {len(profiles)} players -> {out_path}", flush=True)
