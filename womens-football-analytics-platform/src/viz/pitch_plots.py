"""
Reusable pitch visualizations, built on mplsoccer. Source-agnostic: feed it
a dataframe with x/y columns (SPADL or StatsBomb-scaled coordinates) and it
draws the chart. Works the same whether the data came from StatsBomb open
data or your own video-tracking pipeline later.
"""
from __future__ import annotations
import matplotlib.pyplot as plt
from mplsoccer import Pitch


def pass_map(actions_df, team_id: int, player_id: int | None = None, title: str = ""):
    """Arrows for every pass by a team (optionally filtered to one player)."""
    passes = actions_df[(actions_df.team_id == team_id) & (actions_df.type_id == 0)]
    if player_id is not None:
        passes = passes[passes.player_id == player_id]

    pitch = Pitch(pitch_type="custom", pitch_length=105, pitch_width=68,
                   pitch_color="grass", line_color="white")
    fig, ax = pitch.draw(figsize=(10, 7))
    pitch.arrows(passes.start_x, passes.start_y, passes.end_x, passes.end_y,
                 ax=ax, color="white", width=2, headwidth=6)
    ax.set_title(title or f"Passes — team {team_id}", color="white", fontsize=14)
    fig.patch.set_facecolor("#22312b")
    return fig


def xt_heatmap(rated_actions_df, team_id: int, title: str = ""):
    """Where a team generates Expected Threat from, as a heatmap."""
    team_actions = rated_actions_df[rated_actions_df.team_id == team_id]
    pitch = Pitch(pitch_type="custom", pitch_length=105, pitch_width=68,
                   pitch_color="#22312b", line_color="white")
    fig, ax = pitch.draw(figsize=(10, 7))
    bin_stat = pitch.bin_statistic(team_actions.start_x, team_actions.start_y,
                                    values=team_actions.xt_value, statistic="sum", bins=(12, 8))
    pitch.heatmap(bin_stat, ax=ax, cmap="hot")
    ax.set_title(title or f"xT generation — team {team_id}", color="white", fontsize=14)
    fig.patch.set_facecolor("#22312b")
    return fig


def draw_pass_network(network: dict, title: str = ""):
    """network is the dict returned by src.analytics.tactical.pass_network()."""
    pitch = Pitch(pitch_type="custom", pitch_length=105, pitch_width=68,
                   pitch_color="#22312b", line_color="white")
    fig, ax = pitch.draw(figsize=(10, 7))

    nodes, edges = network["nodes"], network["edges"]
    node_pos = nodes.set_index("player_id")[["x", "y"]].to_dict("index")

    for _, e in edges.iterrows():
        if e.player_id_from in node_pos and e.player_id_to in node_pos:
            p1, p2 = node_pos[e.player_id_from], node_pos[e.player_id_to]
            ax.plot([p1["x"], p2["x"]], [p1["y"], p2["y"]],
                    color="white", alpha=min(0.15 + e["count"] * 0.03, 0.9),
                    linewidth=min(0.5 + e["count"] * 0.3, 5), zorder=1)

    pitch.scatter(nodes.x, nodes.y, s=nodes.passes_involved * 8 + 100,
                  color="#e63946", edgecolors="white", linewidth=1.5, ax=ax, zorder=2)
    for _, n in nodes.iterrows():
        ax.annotate(str(int(n.player_id)), (n.x, n.y), color="white",
                    ha="center", va="center", fontsize=8, zorder=3)

    ax.set_title(title or "Pass network", color="white", fontsize=14)
    fig.patch.set_facecolor("#22312b")
    return fig


def player_radar(player_stats: dict, title: str = ""):
    """
    Simple radar comparing one player's per-90 stats (already computed,
    e.g. from socceraction VAEP output) against 0-1 normalized values.
    player_stats: {"Passing": 0.8, "Pressing": 0.6, ...}
    """
    from mplsoccer import Radar
    import numpy as np
    params = list(player_stats.keys())
    values = list(player_stats.values())
    radar = Radar(params, min_range=[0] * len(params), max_range=[1] * len(params))
    fig, ax = radar.setup_axis(figsize=(8, 8))
    radar.draw_circles(ax=ax, facecolor="#28252c")
    radar.draw_radar(values, ax=ax, kwargs_radar={"facecolor": "#aa65b2"})
    radar.draw_range_labels(ax=ax, fontsize=10, color="white")
    radar.draw_param_labels(ax=ax, fontsize=11, color="white")
    ax.set_title(title, color="white", fontsize=14)
    fig.patch.set_facecolor("#121212")
    return fig
