"""
Single dashboard, two tabs:
  - "This Week"  -> Layer 0, football-data.org, needs FOOTBALL_DATA_API_TOKEN
  - "Match Report" -> Layer 1, StatsBomb open data, no key needed

Run with:  streamlit run app/dashboard.py
"""
import os
import sys
import streamlit as st

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.data.statsbomb_loader import list_competitions, list_matches
from src.data.womens_leagues import WOMENS_COMPETITIONS

WOMENS_COMPETITIONS_XY = [(c[0], c[1]) for c in WOMENS_COMPETITIONS]  # (competition_id, season_id) pairs
from src.analytics.spadl_actions import load_spadl_for_match, fit_and_cache_xt_model_multi, rate_actions
from src.analytics.tactical import pass_network, ppda
from src.analytics.scouting import (
    load_player_minutes, build_player_profiles, find_similar_players,
    build_full_scouting_report, DETAILED_SIMILARITY_FEATURES,
)
from src.viz.pitch_plots import pass_map, xt_heatmap, draw_pass_network

st.set_page_config(page_title="Women's Football Analytics", layout="wide")
st.title("⚽ Women's Football Analytics Platform")

tab_live, tab_report, tab_tactical, tab_scouting = st.tabs(
    ["This Week (live)", "Match Report (xT)", "Tactical", "Scouting"]
)

with tab_live:
    st.subheader("Current-season monitoring — Layer 0 (women's leagues)")
    st.caption(
        "football-data.org (the general men's-football free source) doesn't cover "
        "women's leagues at all. This uses TheSportsDB instead, which has confirmed, "
        "verified-live coverage of NWSL, WSL, and Frauen-Bundesliga."
    )
    from src.data.womens_thesportsdb import WomensSportsDBClient, WOMENS_LEAGUE_IDS

    client = WomensSportsDBClient()  # uses free public key by default
    league = st.selectbox("League", list(WOMENS_LEAGUE_IDS.keys()))
    mode = st.radio("View", ["Recent results", "Upcoming fixtures"], horizontal=True)
    try:
        events = client.recent_results(league) if mode == "Recent results" else client.next_fixtures(league)
        rows = [{
            "Date": e.get("dateEvent"), "Home": e.get("strHomeTeam"), "Away": e.get("strAwayTeam"),
            "Score": f"{e.get('intHomeScore','-')}-{e.get('intAwayScore','-')}" if mode == "Recent results" else "",
        } for e in events]
        st.dataframe(rows)
    except Exception as e:
        st.error(f"Couldn't fetch data: {e}")

    st.markdown("---")
    st.markdown("### 🔴 Live in-play stats")
    st.caption(
        "TheSportsDB above is fixtures/results, not in-progress match stats. This section "
        "uses API-Football's live endpoints (confirmed: /fixtures?live=all, /fixtures/events, "
        "/fixtures/statistics) for genuinely live possession/shots/events while a match is "
        "actually being played."
    )
    api_key = os.environ.get("API_FOOTBALL_KEY")
    if not api_key:
        st.info(
            "No API_FOOTBALL_KEY set — get a free key at api-football.com to see live "
            "in-play stats here (100 requests/day free tier)."
        )
    else:
        from src.data.live_data_womens import WomensLeagueClient
        wl_client = WomensLeagueClient(api_key=api_key)
        st.caption(
            "⚠️ Free tier is 100 requests/day — true 15-second continuous polling would burn "
            "the whole quota in a few minutes. This checks on-demand (button below) rather "
            "than auto-polling, so you control how much quota each check uses."
        )
        if st.button("Check for live women's matches right now"):
            try:
                live = wl_client.live_fixtures()
                matches = live.get("response", [])
                if not matches:
                    st.info("No live matches found across API-Football's covered leagues right now.")
                else:
                    for m in matches[:10]:
                        home = m["teams"]["home"]["name"]
                        away = m["teams"]["away"]["name"]
                        score = f"{m['goals']['home']}-{m['goals']['away']}"
                        elapsed = m["fixture"]["status"]["elapsed"]
                        st.write(f"**{home} {score} {away}** — {elapsed}' ({m['league']['name']})")
                        if st.button(f"Show live stats", key=f"stats_{m['fixture']['id']}"):
                            stats = wl_client.fixture_statistics(m["fixture"]["id"])
                            st.json(stats.get("response", []))
            except Exception as e:
                st.error(f"Couldn't fetch live data: {e}")

with tab_report:
    st.subheader("Deep match analysis — Layer 1 (women's football, StatsBomb open data)")
    st.caption(
        "StatsBomb's open data covers five full women's domestic leagues (WSL, Serie A "
        "Women, Frauen-Bundesliga, Liga F, NWSL) plus both World Cups and both Euros — "
        "frozen/historical, but genuinely deep. xT model is fit across this women's "
        "corpus specifically, not reused from a men's-football model."
    )

    comp_label = st.selectbox(
        "Competition / season",
        [f"{label}" for _, _, label in WOMENS_COMPETITIONS],
    )
    comp_id, season_id, _ = next(c for c in WOMENS_COMPETITIONS if c[2] == comp_label)

    matches = list_matches(comp_id, season_id)
    match_label = st.selectbox(
        "Match",
        matches.apply(lambda r: f"{r.home_team} {r.home_score}-{r.away_score} {r.away_team}", axis=1).tolist(),
    )
    match_row = matches.iloc[matches.apply(
        lambda r: f"{r.home_team} {r.home_score}-{r.away_score} {r.away_team}", axis=1).tolist().index(match_label)]

    if st.button("Generate report"):
        with st.spinner("Converting events to SPADL and scoring with xT (women's-football-specific model)..."):
            actions = load_spadl_for_match(int(match_row.match_id))
            xt_model = fit_and_cache_xt_model_multi(WOMENS_COMPETITIONS_XY, "womens_full_v2")
            rated = rate_actions(actions, xt_model)

        st.session_state["actions"] = actions
        st.session_state["match_ids"] = [int(match_row.match_id)]
        for team_id in actions.team_id.unique():
            st.markdown(f"### Team {team_id}")
            col1, col2 = st.columns(2)
            with col1:
                st.pyplot(pass_map(actions, team_id))
            with col2:
                st.pyplot(xt_heatmap(rated, team_id))

with tab_tactical:
    st.subheader("Pass networks & pressing intensity — Layer 2")
    if "actions" not in st.session_state:
        st.info("Generate a report in the 'Match Report' tab first — this tab reuses that match.")
    else:
        actions = st.session_state["actions"]
        team_ids = actions.team_id.unique().tolist()
        t1, t2 = team_ids[0], team_ids[1]

        col1, col2 = st.columns(2)
        with col1:
            st.pyplot(draw_pass_network(pass_network(actions, t1), title=f"Team {t1}"))
        with col2:
            st.pyplot(draw_pass_network(pass_network(actions, t2), title=f"Team {t2}"))

        st.markdown("### PPDA (pressing intensity — lower = more aggressive press)")
        st.write(f"Team {t1} pressing Team {t2}: **{ppda(actions, t1, t2):.2f}**")
        st.write(f"Team {t2} pressing Team {t1}: **{ppda(actions, t2, t1):.2f}**")

with tab_scouting:
    st.subheader("Detailed scouting — per-90 profiles, pressure resistance, footedness, build-up")
    st.caption(
        "Search a single league's full season, or all 5 leagues combined "
        "(1,393 players) for cross-league scouting comparisons."
    )
    pool_choice = st.selectbox(
        "Player pool",
        ["All leagues combined", "WSL", "Liga F", "Frauen-Bundesliga", "Serie A Women", "NWSL"],
    )
    pool_files = {
        "All leagues combined": "all_leagues_combined_scouting_pool.parquet",
        "WSL": "wsl_full_season_scouting_pool.parquet",
        "Liga F": "ligaf_full_season_scouting_pool.parquet",
        "Frauen-Bundesliga": "frauenbundesliga_full_season_scouting_pool.parquet",
        "Serie A Women": "seriea_women_full_season_scouting_pool.parquet",
        "NWSL": "nwsl_full_season_scouting_pool.parquet",
    }
    import pandas as pd
    profiles = pd.read_parquet(f"data/cache/{pool_files[pool_choice]}")

    st.markdown("#### Core per-90 stats + positional percentiles")
    st.caption("Percentiles are computed within each player's own position group.")
    cols = ["player_name", "position", "minutes_played", "xt_p90", "xt_p90_percentile",
            "progressive_passes_p90", "dribble_success_pct", "defensive_actions_p90"]
    if "league" in profiles.columns:
        cols.insert(2, "league")
    st.dataframe(profiles[cols])

    st.markdown("#### Shot creation & box threat")
    st.caption("Key passes = completed pass immediately preceding a teammate's shot in the same possession chain.")
    st.dataframe(profiles[["player_name", "key_passes_p90", "passes_into_box_p90",
                            "passes_into_box_completion_pct", "crosses_p90", "cross_completion_pct"]])

    st.markdown("#### Pressure resistance & footedness")
    st.caption(
        "Dominant foot is *inferred* from which foot appears more often in the data, "
        "not an official field. Pressure resistance delta = open-play completion minus "
        "under-pressure completion; smaller/negative means passing holds up under a press."
    )
    st.dataframe(profiles[["player_name", "pass_completion_open_pct",
                            "pass_completion_under_pressure_pct", "pressure_resistance_delta",
                            "dominant_foot", "dominant_foot_pass_completion_under_pressure_pct",
                            "weak_foot_pass_completion_under_pressure_pct"]])

    st.markdown("#### Build-up involvement & ball progression")
    st.dataframe(profiles[["player_name", "buildup_passes_p90", "progressive_carries_p90",
                            "turnovers_under_pressure_p90"]])

    st.markdown("### Find similar players")
    use_detailed = st.checkbox(
        "Include pressure resistance / build-up in similarity (not just volume stats)", value=True
    )
    player_name = st.selectbox("Player", profiles.player_name.tolist())
    player_id = int(profiles[profiles.player_name == player_name].iloc[0].player_id)
    feats = DETAILED_SIMILARITY_FEATURES if use_detailed else None
    similar = find_similar_players(profiles, player_id, position_filter=True, top_n=8, features=feats)
    if similar.empty:
        st.info("No other players at the same position in the current pool.")
    else:
        sim_cols = ["player_name", "position", "similarity", "xt_p90", "pressure_resistance_delta"]
        if "league" in similar.columns:
            sim_cols.insert(2, "league")
        st.dataframe(similar[sim_cols])
