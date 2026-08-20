"""
Layer 0 for women's leagues -- confirmed working source.

football-data.org (src/data/live_data.py) doesn't cover women's leagues at
all. API-Football's coverage is broad but its exact women's-league IDs need
per-account verification (src/data/live_data_womens.py covers that path).

TheSportsDB is the one I actually verified end-to-end: it has dedicated,
explicitly-tagged (Gender: Female) pages for NWSL and WSL with real,
current fixtures and results -- checked directly and saw NWSL results from
two days ago and fixtures through next week, not stale data. Confirmed
league IDs (cross-check periodically, TheSportsDB IDs are stable but not
guaranteed forever):

    NWSL              -> 4521
    FA WSL (England)   -> 4849
    Frauen-Bundesliga (Germany) -> 5204

Liga F (Spain) and Serie A Women (Italy) are very likely present too, given
TheSportsDB's coverage pattern, but I haven't individually confirmed their
IDs -- use search_all_leagues() below to find them rather than guessing.

Free tier uses the shared public test key "123" -- fine for prototyping,
but it's rate-limited and shared across everyone using it, so get a
personal key (thesportsdb.com, ~$9/mo) before anything production-facing
depends on this.
"""
from __future__ import annotations
import os
import requests

BASE_URL = "https://www.thesportsdb.com/api/v1/json"

WOMENS_LEAGUE_IDS = {
    "NWSL": 4521,
    "WSL": 4849,              # FA Women's Super League (England)
    "Frauen-Bundesliga": 5204,  # Germany
    # "Liga F": None,          # not yet confirmed -- use search_all_leagues()
    # "Serie A Women": None,   # not yet confirmed -- use search_all_leagues()
}


class WomensSportsDBClient:
    def __init__(self, api_key: str | None = None):
        # "123" is TheSportsDB's public free test key -- works with no signup,
        # but get your own before relying on this for anything real.
        self.api_key = api_key or os.environ.get("THESPORTSDB_API_KEY", "123")

    def _get(self, path: str, params: dict | None = None) -> dict:
        url = f"{BASE_URL}/{self.api_key}{path}"
        resp = requests.get(url, params=params, timeout=15)
        resp.raise_for_status()
        return resp.json()

    def search_all_leagues(self, sport: str = "Soccer") -> list[dict]:
        """Use this to find IDs for leagues not in WOMENS_LEAGUE_IDS above --
        filter the response for strGender == 'Female' yourself."""
        data = self._get("/search_all_leagues.php", params={"s": sport})
        return data.get("countries", []) or []

    def next_fixtures(self, league_name: str) -> list[dict]:
        """Upcoming fixtures for a league in WOMENS_LEAGUE_IDS."""
        league_id = WOMENS_LEAGUE_IDS[league_name]
        data = self._get("/eventsnextleague.php", params={"id": league_id})
        return data.get("events", []) or []

    def recent_results(self, league_name: str) -> list[dict]:
        """Last 15 results for a league in WOMENS_LEAGUE_IDS."""
        league_id = WOMENS_LEAGUE_IDS[league_name]
        data = self._get("/eventspastleague.php", params={"id": league_id})
        return data.get("events", []) or []

    def season_events(self, league_name: str, season: str) -> list[dict]:
        """All fixtures/results for a full season, e.g. season='2026'
        (NWSL, calendar-year seasons) or season='2026-2027' (WSL, split-year)."""
        league_id = WOMENS_LEAGUE_IDS[league_name]
        data = self._get("/eventsseason.php", params={"id": league_id, "s": season})
        return data.get("events", []) or []

    def standings(self, league_name: str, season: str) -> list[dict]:
        league_id = WOMENS_LEAGUE_IDS[league_name]
        data = self._get("/lookuptable.php", params={"l": league_id, "s": season})
        return data.get("table", []) or []


if __name__ == "__main__":
    client = WomensSportsDBClient()
    print("Recent NWSL results:")
    for e in client.recent_results("NWSL")[:5]:
        print(f"  {e['dateEvent']}: {e['strHomeTeam']} {e['intHomeScore']}-{e['intAwayScore']} {e['strAwayTeam']}")
    print("\nUpcoming WSL fixtures:")
    for e in client.next_fixtures("WSL")[:5]:
        print(f"  {e['dateEvent']}: {e['strHomeTeam']} vs {e['strAwayTeam']}")
