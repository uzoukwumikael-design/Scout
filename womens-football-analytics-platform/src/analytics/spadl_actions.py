"""
Layer 1: action-value modeling.

Converts raw event data (any source, once loaded via kloppy/statsbombpy) into
SPADL format (a standardized "one row per on-the-ball action" schema) and
scores each action with Expected Threat (xT) -- how much the action increased
the team's probability of scoring shortly after.

This is source-agnostic: run it against StatsBomb open-data today, and the
exact same function runs against your own video-pipeline output later,
once src/video/ is producing tracking-derived events in the same shape.

IMPORTANT: fit the xT model on a full competition, not a single match.
A one-match fit overfits to that game's specific patterns (e.g. one team's
unusual buildup) rather than learning general pitch-value structure. Fit
once, cache the result, and reuse it -- see fit_and_cache_xt_model().
"""
from __future__ import annotations
import pickle
from pathlib import Path
import pandas as pd
from socceraction.data.statsbomb import StatsBombLoader
from socceraction.spadl import statsbomb as sb_spadl
from socceraction.xthreat import ExpectedThreat

CACHE_DIR = Path(__file__).resolve().parent.parent.parent / "data" / "cache"
CACHE_DIR.mkdir(parents=True, exist_ok=True)


def load_spadl_for_match(match_id: int) -> pd.DataFrame:
    """Pull one match's events straight from StatsBomb open data as SPADL actions."""
    loader = StatsBombLoader(getter="remote")
    events = loader.events(match_id)
    home_team_id, _ = _get_teams(loader, match_id)
    actions = sb_spadl.convert_to_actions(events, home_team_id=home_team_id)
    return actions


def _get_teams(loader: StatsBombLoader, match_id: int):
    games = loader.games(competition_id=None, season_id=None) if False else None
    # Simpler: pull home team directly from the match's events metadata
    events = loader.events(match_id)
    home_id = events.loc[events.type_name == "starting_xi"].team_id.min()
    away_id = events.loc[events.type_name == "starting_xi"].team_id.max()
    return home_id, away_id


def load_spadl_for_competition(competition_id: int, season_id: int,
                                cache: bool = True, max_matches: int | None = None) -> pd.DataFrame:
    """
    Load and concatenate SPADL actions for every match in a competition/season.
    Cached to parquet on disk since a full competition is dozens+ of API calls
    and shouldn't be re-fetched every run.
    """
    cache_path = CACHE_DIR / f"spadl_comp{competition_id}_season{season_id}.parquet"
    if cache and cache_path.exists():
        return pd.read_parquet(cache_path)

    loader = StatsBombLoader(getter="remote")
    games = loader.games(competition_id, season_id)
    match_ids = games.game_id.tolist()
    if max_matches:
        match_ids = match_ids[:max_matches]

    all_actions = []
    for i, match_id in enumerate(match_ids):
        try:
            actions = load_spadl_for_match(match_id)
            actions["source_match_id"] = match_id
            all_actions.append(actions)
        except Exception as e:
            print(f"  [{i+1}/{len(match_ids)}] skipped match {match_id}: {e}")
            continue
        print(f"  [{i+1}/{len(match_ids)}] loaded match {match_id} ({len(actions)} actions)")

    combined = pd.concat(all_actions, ignore_index=True)
    if cache:
        combined.to_parquet(cache_path)
    return combined


def fit_xt_model(actions_by_match: list[pd.DataFrame]) -> ExpectedThreat:
    """
    Train an Expected Threat grid model on a set of matches' SPADL actions.
    Prefer fit_and_cache_xt_model() for real use -- fitting on one match
    overfits to that game.
    """
    all_actions = pd.concat(actions_by_match, ignore_index=True)
    xt = ExpectedThreat(l=16, w=12)  # 16x12 pitch grid, standard resolution
    xt.fit(all_actions)
    return xt


def fit_and_cache_xt_model(competition_id: int, season_id: int,
                            force_refit: bool = False) -> ExpectedThreat:
    """
    Fit xT on a FULL competition/season and cache the fitted model to disk.
    This is the function real usage should call -- fitting once on e.g. a
    64-match tournament gives a far more general xT surface than fitting
    on a single game, and caching means you don't refit on every report.
    """
    model_path = CACHE_DIR / f"xt_model_comp{competition_id}_season{season_id}.pkl"
    if model_path.exists() and not force_refit:
        with open(model_path, "rb") as f:
            return pickle.load(f)

    actions = load_spadl_for_competition(competition_id, season_id)
    xt = ExpectedThreat(l=16, w=12)
    xt.fit(actions)

    with open(model_path, "wb") as f:
        pickle.dump(xt, f)
    return xt


def rate_actions(actions: pd.DataFrame, xt_model: ExpectedThreat) -> pd.DataFrame:
    """Attach an xT value to every pass/carry in a match's action log."""
    rated = actions.copy()
    rated["xt_value"] = xt_model.rate(actions)
    return rated


def load_spadl_for_competitions(competitions: list[tuple[int, int]], cache_key: str,
                                 cache: bool = True) -> pd.DataFrame:
    """
    Load and concatenate SPADL actions across MULTIPLE competitions/seasons
    -- e.g. several women's domestic leagues at once, so a fitted model
    reflects general patterns across leagues rather than one competition's
    quirks. cache_key names the parquet cache file (e.g. "womens_corpus_v1").
    """
    cache_path = CACHE_DIR / f"spadl_{cache_key}.parquet"
    if cache and cache_path.exists():
        return pd.read_parquet(cache_path)

    all_dfs = []
    for comp_id, season_id in competitions:
        print(f"Loading competition {comp_id}, season {season_id}...")
        df = load_spadl_for_competition(comp_id, season_id, cache=cache)
        df["source_competition_id"] = comp_id
        df["source_season_id"] = season_id
        all_dfs.append(df)

    combined = pd.concat(all_dfs, ignore_index=True)
    if cache:
        combined.to_parquet(cache_path)
    return combined


def fit_and_cache_xt_model_multi(competitions: list[tuple[int, int]], cache_key: str,
                                  force_refit: bool = False) -> ExpectedThreat:
    """
    Fit xT across MULTIPLE competitions and cache under cache_key. Use this
    for e.g. a "women's football" xT model fit across several domestic
    leagues + international tournaments, rather than a men's-football model
    reused on women's data -- playing patterns (pace, pressing structures,
    buildup tempo) differ enough that a shared model is the wrong default.
    """
    model_path = CACHE_DIR / f"xt_model_{cache_key}.pkl"
    if model_path.exists() and not force_refit:
        with open(model_path, "rb") as f:
            return pickle.load(f)

    actions = load_spadl_for_competitions(competitions, cache_key)
    xt = ExpectedThreat(l=16, w=12)
    xt.fit(actions)

    with open(model_path, "wb") as f:
        pickle.dump(xt, f)
    return xt


if __name__ == "__main__":
    print("Example usage:")
    print("  actions = load_spadl_for_match(3788741)  # any StatsBomb open-data match_id")
    print("  xt = fit_xt_model([actions])              # fit on one or many matches")
    print("  rated = rate_actions(actions, xt)          # per-action xT score")
