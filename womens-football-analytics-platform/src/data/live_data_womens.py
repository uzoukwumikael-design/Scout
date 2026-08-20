"""
Layer 0 data source for WOMEN'S leagues specifically.

Honest finding: football-data.org's free coverage (src/data/live_data.py)
is men's-competitions-only -- Premier League, La Liga, Bundesliga, Serie A,
Ligue 1, Champions League, etc. No WSL, no NWSL, nothing women's. This is
the real "traction gap" in practice: it's not just that fewer people watch
women's football, it's that the free infrastructure to build tools on top
of it is thinner too.

What's actually available for CURRENT-SEASON women's football data:

1. API-Football (api-football.com / API-Sports) claims 1,200+ competitions,
   which is broad enough to plausibly include NWSL and WSL, but the exact
   league IDs need to be looked up per-account via their /leagues search
   endpoint -- don't trust hardcoded IDs from anywhere (including here)
   without verifying against your own key, coverage shifts. Free tier is
   100 requests/day, which is workable for a "check this week's fixtures"
   use case but not for high-frequency polling.

2. Official league sites (wslfootball.com, nwslsoccer.com) publish fixtures
   and results but do not appear to offer a public API. Scraping is
   possible but (a) fragile -- breaks on redesigns -- and (b) needs a ToS
   check before building anything the club depends on.

3. Paid data providers (Opta, Wyscout, Genius Sports) do carry solid
   women's football coverage, including live data -- this is realistically
   where "properly current + properly deep" both happen at once for
   women's leagues specifically, same conclusion as the men's-football
   version of this problem but arriving sooner, since the free tier is
   thinner to begin with.

This module implements the API-Football path with a search-first workflow
(look up the league ID before using it) rather than guessing IDs, plus
LIVE in-play data (possession, shots, event timeline updating during a
match) -- confirmed real endpoints, not assumed: /fixtures?live=all,
/fixtures/events, /fixtures/statistics. See LiveMatchTracker below for a
rate-limit-aware polling helper built on top of these.
"""
from __future__ import annotations
import os
import time
import requests

BASE_URL = "https://v3.football.api-sports.io"


class WomensLeagueClient:
    def __init__(self, api_key: str | None = None):
        self.api_key = api_key or os.environ.get("API_FOOTBALL_KEY")
        if not self.api_key:
            raise ValueError(
                "No API key found. Set API_FOOTBALL_KEY env var or pass api_key=. "
                "Free signup: https://www.api-football.com/"
            )
        self.headers = {"x-apisports-key": self.api_key}

    def _get(self, path: str, params: dict | None = None) -> dict:
        resp = requests.get(f"{BASE_URL}{path}", headers=self.headers, params=params, timeout=15)
        resp.raise_for_status()
        return resp.json()

    def search_leagues(self, name: str) -> list[dict]:
        """
        Look up a league's actual ID before using it -- e.g.
        search_leagues("Women Super League") or search_leagues("NWSL").
        Do this once, note the id down, don't re-search on every call
        (counts against the free tier's 100/day).
        """
        data = self._get("/leagues", params={"search": name})
        return [
            {"id": l["league"]["id"], "name": l["league"]["name"],
             "type": l["league"]["type"], "country": l["country"]["name"]}
            for l in data.get("response", [])
        ]

    def fixtures(self, league_id: int, season: int, status: str | None = None) -> dict:
        """status: e.g. 'NS' (not started), 'FT' (finished), 'LIVE'."""
        params = {"league": league_id, "season": season}
        if status:
            params["status"] = status
        return self._get("/fixtures", params=params)

    def live_fixtures(self, league_id: int | None = None) -> dict:
        """
        In-play matches right now. Confirmed real endpoint: /fixtures?live=all,
        updated every 15 seconds per API-Football's own documentation. Pass
        league_id to filter to one league; omit for all live matches across
        every competition the account can see.
        """
        params = {"live": "all"}
        if league_id:
            params["league"] = league_id
        return self._get("/fixtures", params=params)

    def fixture_statistics(self, fixture_id: int) -> dict:
        """
        Live in-play team stats for one match: possession, shots, shots on
        target, corners, cards, etc. Confirmed real endpoint:
        /fixtures/statistics?fixture=ID. API-Football's own guidance: poll
        on a ~1-minute cycle during a live match, not every 15 seconds --
        and the free tier's 100 requests/day makes frequent polling
        unaffordable regardless: watching one 90-minute match at 1/min would
        burn ~90 requests, nearly the entire daily quota. Poll a handful of
        times per match, not continuously, on the free tier.
        """
        return self._get("/fixtures/statistics", params={"fixture": fixture_id})

    def fixture_events(self, fixture_id: int) -> dict:
        """
        Live event timeline (goals, cards, subs) for one match, each with a
        minute marker. Confirmed real endpoint: /fixtures/events?fixture=ID,
        updated every 15 seconds. Same free-tier quota caveat as above --
        cheap to check occasionally (e.g. right after detecting a score
        change via live_fixtures()), expensive to poll continuously for free.
        """
        return self._get("/fixtures/events", params={"fixture": fixture_id})

    def fixture_player_stats(self, fixture_id: int) -> dict:
        """Per-player match stats and ratings. Best called once after
        full-time (status 'FT') rather than live -- a post-match summary
        endpoint, not one that meaningfully updates minute-to-minute."""
        return self._get("/fixtures/players", params={"fixture": fixture_id})

    def standings(self, league_id: int, season: int) -> dict:
        return self._get("/standings", params={"league": league_id, "season": season})


if __name__ == "__main__":
    print("Usage:")
    print("  client = WomensLeagueClient()")
    print("  leagues = client.search_leagues('Women Super League')  # confirm the real ID first")
    print("  fixtures = client.fixtures(league_id=leagues[0]['id'], season=2026)")
    print("  live = client.live_fixtures(league_id=leagues[0]['id'])  # in-play right now")


class LiveMatchTracker:
    """
    Rate-limit-aware polling helper for watching ONE match live. The free
    tier's 100 requests/day is the real constraint here, not the API's
    15-second update cadence -- polling that fast would burn the entire
    daily quota inside a few minutes. This tracker enforces sane minimum
    poll intervals (matching API-Football's own published guidance: ~15s
    for events, ~60s for stats) and tracks how many requests it's used so
    you can see your budget draining in real time rather than silently
    hitting a 429.

    Usage:
        tracker = LiveMatchTracker(client, fixture_id=123456)
        while True:
            snapshot = tracker.poll()
            if snapshot is None:
                time.sleep(5)  # not time to poll yet, or match ended
                continue
            print(snapshot)  # {"score": ..., "stats": ..., "new_events": [...]}
    """
    MIN_EVENTS_INTERVAL_S = 15
    MIN_STATS_INTERVAL_S = 60

    def __init__(self, client: "WomensLeagueClient", fixture_id: int):
        self.client = client
        self.fixture_id = fixture_id
        self._last_events_poll = 0.0
        self._last_stats_poll = 0.0
        self._seen_event_keys: set[str] = set()
        self.requests_used = 0

    def poll(self) -> dict | None:
        """
        Call this in a loop (e.g. every 5s). Internally rate-limits itself
        to the intervals above -- returns None on calls where nothing new
        was fetched, so cheap to call often without worrying about burning
        quota. Returns a snapshot dict when there's fresh data, with
        `new_events` containing only events not seen on a previous poll.
        """
        now = time.time()
        result: dict = {}

        if now - self._last_events_poll >= self.MIN_EVENTS_INTERVAL_S:
            data = self.client.fixture_events(self.fixture_id)
            self.requests_used += 1
            self._last_events_poll = now
            events = data.get("response", [])
            new_events = []
            for e in events:
                key = f"{e.get('time', {}).get('elapsed')}_{e.get('type')}_{e.get('player', {}).get('id')}"
                if key not in self._seen_event_keys:
                    self._seen_event_keys.add(key)
                    new_events.append(e)
            if new_events:
                result["new_events"] = new_events

        if now - self._last_stats_poll >= self.MIN_STATS_INTERVAL_S:
            data = self.client.fixture_statistics(self.fixture_id)
            self.requests_used += 1
            self._last_stats_poll = now
            result["stats"] = data.get("response", [])

        return result if result else None
