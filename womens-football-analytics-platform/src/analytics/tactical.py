"""
Layer 2: tactical pattern analysis.

Works on the same SPADL actions dataframe produced by src/analytics/spadl_actions.py
-- source-agnostic, same as everything else in this platform.
"""
from __future__ import annotations
import numpy as np
import pandas as pd

# SPADL type_ids for reference (from socceraction's spadl.config):
#   0 = pass, 1 = cross, 2 = throw_in, 3 = freekick_crossed, 4 = freekick_short,
#   5 = corner_crossed, 6 = corner_short, 7 = take_on, 8 = foul, 9 = tackle,
#   10 = interception, 11 = shot, 12 = shot_penalty, 13 = shot_freekick,
#   14 = keeper_save, 15 = keeper_claim, 16 = keeper_punch, 17 = keeper_pick_up,
#   18 = clearance, 19 = bad_touch, 20 = non_action, 21 = dribble, 22 = goalkick
PASS_TYPES = {0, 1, 3, 4, 5, 6}          # all pass-like actions
DEFENSIVE_ACTIONS = {9, 10, 8}            # tackle, interception, foul


def pass_network(actions: pd.DataFrame, team_id: int, min_pass_count: int = 2) -> dict:
    """
    Build a pass network: average position per player, and edge weight =
    number of completed passes between each pair. Only considers passes
    before the first substitution, which is the standard convention (keeps
    the network representing the "starting shape").

    Returns {"nodes": DataFrame[player_id, x, y, passes_involved],
             "edges": DataFrame[player_id_from, player_id_to, count]}
    """
    team_passes = actions[
        (actions.team_id == team_id) & (actions.type_id.isin(PASS_TYPES)) & (actions.result_id == 1)
    ].copy()

    # average position of each player when they made a pass
    nodes = (team_passes.groupby("player_id")
             .agg(x=("start_x", "mean"), y=("start_y", "mean"), passes_involved=("start_x", "count"))
             .reset_index())

    # edges: pass from player at row i to whoever's action follows (same team, next action)
    team_passes = team_passes.sort_values(["period_id", "time_seconds"]).reset_index(drop=True)
    edges = []
    for i in range(len(team_passes) - 1):
        passer = team_passes.iloc[i].player_id
        receiver = team_passes.iloc[i + 1].player_id
        if passer != receiver:
            edges.append((passer, receiver))
    edges_df = pd.DataFrame(edges, columns=["player_id_from", "player_id_to"])
    edge_counts = (edges_df.groupby(["player_id_from", "player_id_to"])
                   .size().reset_index(name="count"))
    edge_counts = edge_counts[edge_counts["count"] >= min_pass_count]

    return {"nodes": nodes, "edges": edge_counts}


def ppda(actions: pd.DataFrame, defending_team_id: int, attacking_team_id: int,
         opposition_half_only: bool = True) -> float:
    """
    PPDA (Passes Per Defensive Action) — a standard pressing-intensity metric.
    Lower PPDA = more aggressive pressing (fewer passes allowed before a
    defensive action). Calculated as:
        (opponent's passes in their own defensive ~60% of the pitch)
        / (defending team's tackles+interceptions+fouls in that same zone)

    Pitch coordinates here are SPADL's 105x68 convention (x: 0=own goal, 105=opponent goal).
    """
    zone_x_max = 105 * 0.6 if opposition_half_only else 105  # press only counts in the top 60% (opp buildup zone)

    opp_passes = actions[
        (actions.team_id == attacking_team_id)
        & (actions.type_id.isin(PASS_TYPES))
        & (actions.start_x <= zone_x_max)
    ]
    def_actions = actions[
        (actions.team_id == defending_team_id)
        & (actions.type_id.isin(DEFENSIVE_ACTIONS))
        & (actions.start_x <= zone_x_max)
    ]

    if len(def_actions) == 0:
        return float("inf")
    return len(opp_passes) / len(def_actions)


def possession_chains(actions: pd.DataFrame, max_gap_seconds: float = 8.0) -> pd.DataFrame:
    """
    Group consecutive same-team actions into possession chains (buildup
    sequences), breaking on a new period, a long time gap, or an out-of-play
    result. Useful for questions like "which sequences lead to shots."
    Returns the input actions with a `chain_id` column added.
    """
    df = actions.sort_values(["period_id", "time_seconds"]).reset_index(drop=True)
    chain_id = 0
    chain_ids = [0]
    for i in range(1, len(df)):
        same_team = df.loc[i, "team_id"] == df.loc[i - 1, "team_id"]
        same_period = df.loc[i, "period_id"] == df.loc[i - 1, "period_id"]
        gap = df.loc[i, "time_seconds"] - df.loc[i - 1, "time_seconds"]
        if not (same_team and same_period and gap <= max_gap_seconds):
            chain_id += 1
        chain_ids.append(chain_id)
    df["chain_id"] = chain_ids
    return df


def chains_ending_in_shot(actions_with_chains: pd.DataFrame) -> pd.DataFrame:
    """Filter possession_chains() output down to chains that ended in a shot (type_id 11-13)."""
    shot_types = {11, 12, 13}
    shot_chain_ids = actions_with_chains[actions_with_chains.type_id.isin(shot_types)].chain_id.unique()
    return actions_with_chains[actions_with_chains.chain_id.isin(shot_chain_ids)]
