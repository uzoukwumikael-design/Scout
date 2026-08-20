"""
Layer 1/2 data source: StatsBomb open data.

This is FROZEN historical data (fixed set of competitions: FA WSL, 2023 WWC,
selected Champions League / La Liga seasons, etc). It does NOT update after
new matches are played. Use it for:
  - building/validating analytics models (xT, VAEP, pressing metrics)
  - prototyping the report pipeline before pointing it at live/own data

Do NOT use this as a "what happened this week" source -- see live_data.py
and, eventually, src/video/ for that.
"""
from __future__ import annotations
import pandas as pd
from statsbombpy import sb


def list_competitions() -> pd.DataFrame:
    """All competitions/seasons available in the open-data release."""
    return sb.competitions()


def list_matches(competition_id: int, season_id: int) -> pd.DataFrame:
    return sb.matches(competition_id=competition_id, season_id=season_id)


def get_events(match_id: int) -> pd.DataFrame:
    """Raw event dataframe for a single match (flattened, one row per event)."""
    return sb.events(match_id=match_id)


def get_lineups(match_id: int) -> dict:
    return sb.lineups(match_id=match_id)


if __name__ == "__main__":
    comps = list_competitions()
    print(f"{len(comps)} competition/season combinations available in open data")
    print(comps[["competition_name", "season_name", "country_name"]].head(10))
