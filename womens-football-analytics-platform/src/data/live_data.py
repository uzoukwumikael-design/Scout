"""
Layer 0 data source: current-season monitoring.

StatsBomb open data (statsbomb_loader.py) is frozen/historical -- it will
NEVER show you last weekend's match, and it will NEVER contain 2026/27
season data at all. This module fills that gap using football-data.org,
which is free-forever for 12 major competitions and actually updates
fixture-by-fixture.

Trade-off vs StatsBomb: shallow. You get fixtures, results, standings,
lineups/subs -- NOT shot locations, xG, or event-level detail. That depth
only comes back once the video/tracking pipeline (src/video/) is generating
your own event data on the club's matches.

2026/27 SEASON COVERAGE — checked Aug 2026:
football-data.org's endpoints resolve to "the current season" automatically
once a competition's season has actually started, so no code change is
needed on kickoff day itself -- but season start dates vary by league, and
during preseason (July/most of August) `current_season` can still point at
2025/26 until a competition's governing body flips it over. Known 2026/27
start dates so you're not surprised by empty results:
  - Premier League: 21 Aug 2026
  - Other top-5 leagues: typically mid-to-late August 2026
  - Some smaller leagues (e.g. Azerbaijan) already underway from 14 Aug 2026
The `matches()` method below accepts an explicit season year so you can
force 2026/27 rather than relying on the API's current-season default
during this transition window -- see `season` param.

Get a free API token at https://www.football-data.org/client/register
"""
from __future__ import annotations
import os
import requests

BASE_URL = "https://api.football-data.org/v4"


class LiveDataClient:
    def __init__(self, api_token: str | None = None):
        self.api_token = api_token or os.environ.get("FOOTBALL_DATA_API_TOKEN")
        if not self.api_token:
            raise ValueError(
                "No API token found. Set FOOTBALL_DATA_API_TOKEN env var or "
                "pass api_token=. Free token: https://www.football-data.org/client/register"
            )
        self.headers = {"X-Auth-Token": self.api_token}

    def _get(self, path: str, params: dict | None = None) -> dict:
        resp = requests.get(f"{BASE_URL}{path}", headers=self.headers, params=params, timeout=15)
        resp.raise_for_status()
        return resp.json()

    def competitions(self) -> dict:
        return self._get("/competitions")

    def standings(self, competition_code: str, season: int | None = None) -> dict:
        """
        e.g. competition_code='PL', 'PD' (La Liga), 'BL1' (Bundesliga).
        Pass season=2026 explicitly during the Jul-Aug transition window if
        the API's "current season" default hasn't flipped to 2026/27 yet
        for that competition.
        """
        params = {"season": season} if season else None
        return self._get(f"/competitions/{competition_code}/standings", params=params)

    def matches(self, competition_code: str, date_from: str | None = None,
                date_to: str | None = None, status: str | None = None,
                season: int | None = None) -> dict:
        """
        status: SCHEDULED | LIVE | IN_PLAY | PAUSED | FINISHED | ...
        season: e.g. 2026 for the 2026/27 season. Pass explicitly if you want
        to guarantee 2026/27 fixtures rather than relying on the API's
        current-season default during preseason.
        """
        params = {k: v for k, v in {
            "dateFrom": date_from, "dateTo": date_to, "status": status, "season": season
        }.items() if v}
        return self._get(f"/competitions/{competition_code}/matches", params=params)

    def upcoming_fixtures(self, competition_code: str, days_ahead: int = 14,
                           season: int | None = None) -> dict:
        """Convenience wrapper: SCHEDULED matches in the next N days. Useful
        for a preseason/season-opener view before FINISHED results exist yet."""
        from datetime import date, timedelta
        today = date.today()
        return self.matches(
            competition_code,
            date_from=today.isoformat(),
            date_to=(today + timedelta(days=days_ahead)).isoformat(),
            status="SCHEDULED",
            season=season,
        )

    def match(self, match_id: int) -> dict:
        """Single match detail: score, lineups, subs, cards, referees."""
        return self._get(f"/matches/{match_id}")

    def team_matches(self, team_id: int, status: str | None = None) -> dict:
        params = {"status": status} if status else None
        return self._get(f"/teams/{team_id}/matches", params=params)


if __name__ == "__main__":
    print("This module needs a free API token to run live.")
    print("Register at https://www.football-data.org/client/register")
    print("Then: export FOOTBALL_DATA_API_TOKEN=your_token_here")
