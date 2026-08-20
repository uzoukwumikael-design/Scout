"""
Fits the xT model across the FULL women's football registry (all 13
competition/season combos in src/data/womens_leagues.py -- WSL x4 seasons,
Liga F, Frauen-Bundesliga, Serie A Women, NWSL x2 seasons, both World Cups,
both Euros).

This is what actually produced the cached xt_model_womens_full_v2.pkl
shipped in data/cache/ -- run it again if you want to refit from scratch
(e.g. after StatsBomb adds more data) rather than reuse the cached model.

Real runtime: ~1,310 matches, ~2.55M actions, ~26 minutes. Run it
detached if running remotely:
    setsid nohup python3 scripts/fit_full_corpus.py > fit.log 2>&1 &

Usage:
    python3 scripts/fit_full_corpus.py
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.analytics.spadl_actions import fit_and_cache_xt_model_multi
from src.data.womens_leagues import WOMENS_COMPETITIONS

if __name__ == "__main__":
    comps = [(c[0], c[1]) for c in WOMENS_COMPETITIONS]
    print(f"Fitting across {len(comps)} competitions: {comps}", flush=True)
    t0 = time.time()
    fit_and_cache_xt_model_multi(comps, cache_key="womens_full_v2", force_refit=True)
    print(f"DONE in {time.time() - t0:.0f}s", flush=True)
