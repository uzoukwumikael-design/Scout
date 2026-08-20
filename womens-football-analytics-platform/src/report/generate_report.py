"""
Ties Layer 1 together: pull a match -> compute SPADL + xT -> render charts ->
assemble a single HTML report. This is the "first concrete deliverable" --
runs against StatsBomb open data today, and the exact same function will run
against the club's own matches once src/video/ produces events in the same
SPADL shape.

Usage:
    python -m src.report.generate_report --match_id 3857271
"""
from __future__ import annotations
import argparse
import base64
import io
import matplotlib
matplotlib.use("Agg")

from src.analytics.spadl_actions import load_spadl_for_match, fit_and_cache_xt_model_multi, rate_actions
from src.analytics.tactical import pass_network, ppda
from src.analytics.scouting import build_full_scouting_report
from src.data.womens_leagues import WOMENS_COMPETITIONS
from src.viz.pitch_plots import pass_map, xt_heatmap, draw_pass_network


def _fig_to_base64(fig) -> str:
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=110, bbox_inches="tight")
    buf.seek(0)
    return base64.b64encode(buf.read()).decode("utf-8")


def build_report(match_id: int, competition_id: int, season_id: int,
                  out_path: str = "match_report.html") -> str:
    """
    competition_id/season_id identify which match to pull. The xT model
    itself is always fit on the FULL women's football registry (see
    src/data/womens_leagues.py) rather than just this match's competition
    -- same model used everywhere in this platform, cached after the first
    run, not refit per report.
    """
    actions = load_spadl_for_match(match_id)
    all_comps = [(c[0], c[1]) for c in WOMENS_COMPETITIONS]
    xt_model = fit_and_cache_xt_model_multi(all_comps, "womens_full_v2")
    rated = rate_actions(actions, xt_model)
    scouting = build_full_scouting_report(actions, rated, [match_id])

    team_ids = actions.team_id.unique().tolist()
    sections = []
    for team_id in team_ids:
        opponent_id = [t for t in team_ids if t != team_id][0]
        pm_fig = pass_map(actions, team_id, title=f"Passes — team {team_id}")
        xt_fig = xt_heatmap(rated, team_id, title=f"xT generation — team {team_id}")
        net_fig = draw_pass_network(pass_network(actions, team_id), title=f"Pass network — team {team_id}")
        top_actions = (rated[rated.team_id == team_id]
                       .sort_values("xt_value", ascending=False)
                       .head(5)[["player_id", "type_id", "xt_value"]])
        team_ppda = ppda(actions, defending_team_id=team_id, attacking_team_id=opponent_id)

        team_players = scouting[scouting.player_id.isin(actions[actions.team_id == team_id].player_id.unique())]
        detail_table = team_players[[
            "player_name", "position", "minutes_played", "xt_p90",
            "pass_completion_open_pct", "pass_completion_under_pressure_pct", "pressure_resistance_delta",
            "dominant_foot", "dominant_foot_pass_completion_under_pressure_pct",
            "weak_foot_pass_completion_under_pressure_pct",
            "buildup_passes_p90", "progressive_carries_p90", "turnovers_under_pressure_p90",
        ]].sort_values("xt_p90", ascending=False)

        sections.append(f"""
        <div class="team-section">
          <h2>Team {team_id}</h2>
          <div class="charts">
            <img src="data:image/png;base64,{_fig_to_base64(pm_fig)}" />
            <img src="data:image/png;base64,{_fig_to_base64(xt_fig)}" />
            <img src="data:image/png;base64,{_fig_to_base64(net_fig)}" />
          </div>
          <p><b>PPDA (pressing intensity, lower = more aggressive):</b> {team_ppda:.2f}</p>
          <h3>Top 5 highest-value actions (by xT)</h3>
          {top_actions.to_html(index=False)}
          <h3>Detailed scouting profile — pressure resistance, footedness, build-up involvement</h3>
          <p class="note">"Pressure resistance delta" = open-play pass completion minus under-pressure
          pass completion. Smaller/negative is better (holds up under a press). Dominant foot is
          <i>inferred</i> from which foot appears more often in the data, not an official field —
          treat as a proxy, especially for players with few recorded foot-specific actions.</p>
          {detail_table.to_html(index=False)}
        </div>
        """)

    html = f"""
    <html><head><title>Match Report — {match_id}</title>
    <style>
      body {{ font-family: -apple-system, sans-serif; background: #121212; color: #eee; padding: 2rem; }}
      .charts {{ display: flex; gap: 1rem; flex-wrap: wrap; }}
      .charts img {{ max-width: 480px; border-radius: 8px; }}
      table {{ border-collapse: collapse; margin-top: .5rem; }}
      td, th {{ border: 1px solid #444; padding: 4px 10px; }}
      .team-section {{ margin-bottom: 3rem; }}
      .note {{ color: #999; font-size: 0.85rem; max-width: 700px; }}
    </style></head>
    <body>
      <h1>Automated Match Report</h1>
      <p>Source: StatsBomb open data · match_id {match_id} · {len(actions)} actions analyzed
      · xT model fit on the full 1,310-match women's football registry (WSL, Liga F,
      Frauen-Bundesliga, Serie A Women, NWSL, World Cups, Euros), not this single match</p>
      {''.join(sections)}
    </body></html>
    """
    with open(out_path, "w") as f:
        f.write(html)
    return out_path


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--match_id", type=int, required=True,
                         help="StatsBomb open-data match_id, e.g. 3893834")
    parser.add_argument("--competition_id", type=int, required=True,
                         help="Competition id the match belongs to, e.g. 72 (Women's World Cup)")
    parser.add_argument("--season_id", type=int, required=True,
                         help="Season id, e.g. 107 (2023)")
    parser.add_argument("--out", default="match_report.html")
    args = parser.parse_args()
    path = build_report(args.match_id, args.competition_id, args.season_id, args.out)
    print(f"Report written to {path}")
