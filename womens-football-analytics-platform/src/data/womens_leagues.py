"""
Registry of women's football competitions in StatsBomb open data, and
helpers to pull a full multi-competition corpus for model fitting.

StatsBomb has specifically prioritized women's football in their open-data
releases -- as of their mid-2026 release, five complete domestic women's
leagues are free and open (771 matches, 62 teams, 1500 players), plus both
Women's World Cups and both Women's Euros. This is a genuinely strong base
for Layer 1/2 model-building -- comparable in depth to, and in some ways
more complete than, the men's open-data coverage.

IMPORTANT: this is all frozen/historical, same caveat as everywhere else in
this platform. See src/data/live_data_womens.py for the current-season gap
this doesn't fill.
"""
from __future__ import annotations
import pandas as pd
from statsbombpy import sb

# (competition_id, season_id, human label)
WOMENS_COMPETITIONS = [
    (37, 281, "FA Women's Super League 2023/24"),
    (37, 90, "FA Women's Super League 2020/21"),
    (37, 42, "FA Women's Super League 2019/20"),
    (37, 4, "FA Women's Super League 2018/19"),
    (131, 281, "Serie A Women 2023/24"),
    (135, 281, "Frauen-Bundesliga 2023/24"),
    (182, 281, "Liga F 2023/24"),
    (49, 107, "NWSL 2023"),
    (49, 3, "NWSL 2018"),
    (72, 107, "Women's World Cup 2023"),
    (72, 30, "Women's World Cup 2019"),
    (53, 315, "UEFA Women's Euro 2025"),
    (53, 106, "UEFA Women's Euro 2022"),
]


def list_womens_competitions() -> pd.DataFrame:
    """Cross-check the registry above against what's actually live in StatsBomb open data."""
    comps = sb.competitions()
    women = comps[comps.competition_gender == "female"]
    return women[["competition_id", "season_id", "competition_name", "season_name", "country_name"]]


def match_counts(competitions: list[tuple[int, int, str]] = WOMENS_COMPETITIONS) -> pd.DataFrame:
    """How many matches are available per competition/season -- useful for planning
    how large a corpus you can realistically fit models on in one run."""
    rows = []
    for comp_id, season_id, label in competitions:
        try:
            n = len(sb.matches(competition_id=comp_id, season_id=season_id))
        except Exception:
            n = None
        rows.append({"competition_id": comp_id, "season_id": season_id, "label": label, "matches": n})
    return pd.DataFrame(rows)


if __name__ == "__main__":
    df = match_counts()
    print(df.to_string(index=False))
    print(f"\nTotal matches across registry: {df['matches'].sum()}")
