"""
Layer 1: detailed scouting.

Builds real per-90 player profiles (not just raw totals, which unfairly
penalize players with fewer minutes) from SPADL actions + xT ratings, adds
positional context (so a center-back isn't compared to a winger), and
supports similarity search ("find me a player like X").

Also builds pressure-resistance, footedness, and build-up-involvement
profiles by joining SPADL actions back to StatsBomb's raw event stream
(SPADL drops the `under_pressure` flag during conversion, but every action
carries `original_event_id`, which links back to it at ~97% match rate).

Works across the multi-competition women's football corpus built in
src/analytics/spadl_actions.py:load_spadl_for_competitions -- so a scouting
report can search across WSL, Serie A Women, Frauen-Bundesliga, Liga F,
NWSL, and international tournaments simultaneously, not just one league.
"""
from __future__ import annotations
import pandas as pd
import numpy as np
from socceraction.data.statsbomb import StatsBombLoader

PASS_TYPES = {0, 1, 3, 4, 5, 6}
SHOT_TYPES = {11, 12, 13}
DEFENSIVE_ACTIONS = {9, 10}       # tackle, interception
DRIBBLE_TYPES = {7, 21}           # take_on, dribble
CROSS_TYPES = {1}                 # cross (subset of PASS_TYPES, tracked separately for delivery stats)

# Opponent penalty box, in SPADL's 105x68 pitch convention (attacking left-to-right,
# opponent goal at x=105): StatsBomb/SPADL box coordinates are roughly x in [88.5, 105],
# y in [13.6, 54.4] -- an 18-yard box scaled to the 105x68 pitch.
BOX_X_MIN, BOX_Y_MIN, BOX_Y_MAX = 88.5, 13.6, 54.4
# Confirmed against this environment's installed socceraction version via
# socceraction.spadl.config.bodyparts_df() -- don't assume, this mapping is
# version-sensitive and has changed between socceraction releases.
LEFT_FOOT = 4
RIGHT_FOOT = 5
GENERIC_FOOT = 0   # foot used but side not specified in the source data
FOOT_BODYPARTS = {LEFT_FOOT, RIGHT_FOOT, GENERIC_FOOT}


def load_player_minutes(match_ids: list[int]) -> pd.DataFrame:
    """Real minutes played per player per match — needed so scouting stats
    are per-90, not raw totals that favor players who simply played more."""
    loader = StatsBombLoader(getter="remote")
    all_players = []
    for match_id in match_ids:
        try:
            p = loader.players(match_id)
            all_players.append(p)
        except Exception as e:
            print(f"  skipped match {match_id}: {e}")
    return pd.concat(all_players, ignore_index=True)


def join_pressure_flag(actions: pd.DataFrame, match_ids: list[int]) -> pd.DataFrame:
    """
    SPADL conversion drops StatsBomb's `under_pressure` flag. This rejoins
    it from the raw event stream via `original_event_id` (~97% match rate
    in practice -- a handful of derived/synthetic SPADL actions, like some
    dribbles, don't map 1:1 back to a single raw event).

    Also rejoins `position_name` (the position the player was actually
    playing AT THE MOMENT of that specific action) -- this fixes a real data
    quirk: StatsBomb's lineup data tags a player's starting_position as
    literally "Substitute" if they came off the bench, which is useless for
    position-based scouting comparisons. Using the mode of per-action
    position_name instead gives their actual on-pitch role.

    Adds `under_pressure` (bool) and `position_name` columns. Unmatched
    actions get under_pressure=False (conservative default).
    """
    loader = StatsBombLoader(getter="remote")
    event_frames = []
    for match_id in match_ids:
        try:
            events = loader.events(match_id)
            event_frames.append(events[["event_id", "under_pressure", "position_name"]])
        except Exception as e:
            print(f"  skipped pressure/position lookup for match {match_id}: {e}")
    event_lookup = pd.concat(event_frames, ignore_index=True)

    merged = actions.merge(
        event_lookup, left_on="original_event_id", right_on="event_id", how="left"
    )
    merged["under_pressure"] = merged["under_pressure"].fillna(False)
    return merged.drop(columns=["event_id"])


def get_actual_positions(actions_with_position: pd.DataFrame) -> pd.DataFrame:
    """
    Actual on-pitch position per player, from the mode of their per-action
    position_name (via join_pressure_flag) -- fixes StatsBomb lineup data
    tagging substitutes' starting_position as literally "Substitute".
    """
    valid = actions_with_position[actions_with_position.position_name.notna()]
    modes = (valid.groupby("player_id").position_name
             .agg(lambda x: x.mode().iloc[0] if len(x.mode()) else None)
             .reset_index().rename(columns={"position_name": "actual_position"}))
    return modes


def infer_dominant_foot(actions_with_pressure: pd.DataFrame) -> pd.DataFrame:
    """
    StatsBomb open data doesn't publish an official 'preferred foot' field,
    so this INFERS it empirically: whichever foot a player uses more often
    across pass/shot/dribble actions is treated as their dominant foot.
    This is a proxy, not ground truth -- flag it as such in any report,
    especially for players with few foot-specific actions recorded.
    Returns one row per player_id with dominant_foot ('left'/'right'/'unclear').
    """
    foot_actions = actions_with_pressure[
        actions_with_pressure.bodypart_id.isin([LEFT_FOOT, RIGHT_FOOT])
    ]
    counts = foot_actions.groupby(["player_id", "bodypart_id"]).size().unstack(fill_value=0)
    for col in [LEFT_FOOT, RIGHT_FOOT]:
        if col not in counts.columns:
            counts[col] = 0

    result = counts.reset_index()
    total = result[LEFT_FOOT] + result[RIGHT_FOOT]
    result["dominant_foot"] = np.where(
        total < 5, "unclear",  # too few foot-specific actions to infer reliably
        np.where(result[RIGHT_FOOT] > result[LEFT_FOOT], "right", "left")
    )
    result["foot_split_pct_right"] = (100 * result[RIGHT_FOOT] / total.replace(0, np.nan)).round(1)
    return result[["player_id", "dominant_foot", "foot_split_pct_right"]]


def build_pressure_footedness_buildup_profile(
    actions_with_pressure: pd.DataFrame, dominant_foot: pd.DataFrame, player_minutes: pd.DataFrame
) -> pd.DataFrame:
    """
    The detailed layer on top of build_player_profiles(): pressure resistance,
    dominant-vs-weak-foot performance under pressure specifically, and
    build-up involvement.

    Columns:
      - pass_completion_under_pressure_pct / pass_completion_open_pct:
        the core "can they play under a press" number
      - pressure_resistance_delta: open-play completion minus under-pressure
        completion -- smaller (closer to 0) means the player's passing
        holds up when pressed; large positive means they wilt under pressure
      - dominant_foot / dominant_foot_pass_completion_under_pressure_pct /
        weak_foot_pass_completion_under_pressure_pct: whether a player's
        technique under pressure specifically depends on which foot they use
      - turnovers_under_pressure_p90: miscontrols/failed actions while
        under pressure -- a concrete "loses the ball when pressed" signal
      - buildup_passes_p90: passes attempted inside the player's own defensive
        third (start_x < 35 in the 105-length SPADL pitch) -- deep
        involvement in starting attacks, distinct from final-third creativity
      - progressive_carries_p90: dribble/carry actions that advance the ball
        >=10m upfield -- ball-carrying progression, separate from passing
    """
    df = actions_with_pressure.copy()
    passes = df[df.type_id.isin(PASS_TYPES)]

    def _completion_pct(sub):
        if len(sub) == 0:
            return np.nan
        return round(100 * (sub.result_id == 1).mean(), 1)

    pressure_stats = []
    for player_id, g in passes.groupby("player_id"):
        under = g[g.under_pressure]
        open_play = g[~g.under_pressure]
        pressure_stats.append({
            "player_id": player_id,
            "pass_completion_under_pressure_pct": _completion_pct(under),
            "pass_completion_open_pct": _completion_pct(open_play),
            "passes_under_pressure": len(under),
        })
    pressure_df = pd.DataFrame(pressure_stats)
    pressure_df["pressure_resistance_delta"] = (
        pressure_df.pass_completion_open_pct - pressure_df.pass_completion_under_pressure_pct
    ).round(1)

    # dominant vs weak foot, specifically restricted to under-pressure passes
    foot_under_pressure = []
    passes_up = passes[passes.under_pressure].merge(dominant_foot, on="player_id", how="left")
    for player_id, g in passes_up.groupby("player_id"):
        dom_foot_id = LEFT_FOOT if (g.dominant_foot.iloc[0] == "left") else RIGHT_FOOT
        weak_foot_id = RIGHT_FOOT if dom_foot_id == LEFT_FOOT else LEFT_FOOT
        dom_passes = g[g.bodypart_id == dom_foot_id]
        weak_passes = g[g.bodypart_id == weak_foot_id]
        foot_under_pressure.append({
            "player_id": player_id,
            "dominant_foot_pass_completion_under_pressure_pct": _completion_pct(dom_passes),
            "weak_foot_pass_completion_under_pressure_pct": _completion_pct(weak_passes),
        })
    foot_df = pd.DataFrame(foot_under_pressure)

    # turnovers under pressure: failed pass/dribble/take-on while under_pressure
    turnover_types = PASS_TYPES | DRIBBLE_TYPES | {19}  # 19 = bad_touch
    turnovers = df[
        df.under_pressure & df.type_id.isin(turnover_types) & (df.result_id != 1)
    ].groupby("player_id").size().reset_index(name="turnovers_under_pressure")

    # build-up: passes attempted inside own defensive third
    buildup = passes[passes.start_x < 35].groupby("player_id").size().reset_index(name="buildup_passes")

    # progressive carries: dribble/carry-type actions advancing >=10m
    carries = df[df.type_id.isin(DRIBBLE_TYPES)].copy()
    carries["progressive"] = (carries.end_x - carries.start_x) >= 10
    prog_carries = carries.groupby("player_id").progressive.sum().reset_index(name="progressive_carries")

    minutes = player_minutes.groupby("player_id").minutes_played.sum().reset_index()

    profile = minutes
    for d in [pressure_df, foot_df, turnovers, buildup, prog_carries, dominant_foot]:
        profile = profile.merge(d, on="player_id", how="left")
    profile = profile.fillna(0)

    p90 = profile.minutes_played.clip(lower=1) / 90
    profile["turnovers_under_pressure_p90"] = (profile.turnovers_under_pressure / p90).round(2)
    profile["buildup_passes_p90"] = (profile.buildup_passes / p90).round(2)
    profile["progressive_carries_p90"] = (profile.progressive_carries / p90).round(2)

    return profile.drop(columns=["turnovers_under_pressure", "buildup_passes", "progressive_carries"])


def build_shot_creation_and_box_threat_profile(
    actions: pd.DataFrame, player_minutes: pd.DataFrame
) -> pd.DataFrame:
    """
    The metrics real scouting reports lead with (per industry sources: key
    passes p90, passes into the penalty area, and their completion rate are
    consistently the headline creativity numbers scouts and recruitment
    analysts cite -- e.g. "Key Passes per 90" and "Passes into the Penalty
    Area" are explicitly weighted categories in professional scouting
    frameworks). Computed here as:

      - key_passes_p90: completed passes immediately followed (within the
        same possession chain) by a shot from a teammate -- SPADL doesn't
        tag "shot-assists" directly, so this is derived from possession
        chains (see src.analytics.tactical.possession_chains)
      - passes_into_box_p90 / passes_into_box_completion_pct: passes ending
        inside the opponent's penalty box, regardless of who shoots after
      - crosses_p90 / cross_completion_pct: delivery from wide areas
    """
    from src.analytics.tactical import possession_chains

    chained = possession_chains(actions)
    shot_types = {11, 12, 13}

    key_pass_ids = set()
    for chain_id, g in chained.groupby("chain_id"):
        g = g.sort_values("time_seconds")
        shot_rows = g[g.type_id.isin(shot_types)]
        if shot_rows.empty:
            continue
        for shot_idx in shot_rows.index:
            pos = g.index.get_loc(shot_idx)
            if pos > 0:
                prev = g.iloc[pos - 1]
                if prev.type_id in PASS_TYPES and prev.player_id != g.loc[shot_idx].player_id:
                    key_pass_ids.add(prev.name)

    passes = actions[actions.type_id.isin(PASS_TYPES)].copy()
    passes["is_key_pass"] = passes.index.isin(key_pass_ids)
    passes["into_box"] = (
        (passes.end_x >= BOX_X_MIN) & (passes.end_y >= BOX_Y_MIN) & (passes.end_y <= BOX_Y_MAX)
    )
    passes["is_cross"] = passes.type_id.isin(CROSS_TYPES)

    stats = passes.groupby("player_id").agg(
        key_passes=("is_key_pass", "sum"),
        passes_into_box=("into_box", "sum"),
        passes_into_box_completed=("into_box", lambda x: (x & (passes.loc[x.index, "result_id"] == 1)).sum()),
        crosses=("is_cross", "sum"),
        crosses_completed=("is_cross", lambda x: (x & (passes.loc[x.index, "result_id"] == 1)).sum()),
    ).reset_index()

    minutes = player_minutes.groupby("player_id").minutes_played.sum().reset_index()
    stats = minutes.merge(stats, on="player_id", how="left").fillna(0)

    p90 = stats.minutes_played.clip(lower=1) / 90
    stats["key_passes_p90"] = (stats.key_passes / p90).round(2)
    stats["passes_into_box_p90"] = (stats.passes_into_box / p90).round(2)
    stats["passes_into_box_completion_pct"] = (
        100 * stats.passes_into_box_completed / stats.passes_into_box.replace(0, np.nan)
    ).round(1)
    stats["crosses_p90"] = (stats.crosses / p90).round(2)
    stats["cross_completion_pct"] = (
        100 * stats.crosses_completed / stats.crosses.replace(0, np.nan)
    ).round(1)

    return stats[["player_id", "key_passes_p90", "passes_into_box_p90",
                   "passes_into_box_completion_pct", "crosses_p90", "cross_completion_pct"]]


PERCENTILE_METRICS = [
    # volume / progression
    "xt_p90", "passes_p90", "progressive_passes_p90", "dribbles_p90",
    "defensive_actions_p90", "shots_p90", "buildup_passes_p90", "progressive_carries_p90",
    # shot creation / box threat
    "key_passes_p90", "passes_into_box_p90", "crosses_p90",
    # quality / reliability
    "pass_completion_pct", "dribble_success_pct", "cross_completion_pct",
    "passes_into_box_completion_pct",
    # pressure resistance (lower turnovers/delta is BETTER -- see note in add_positional_percentiles)
    "pass_completion_under_pressure_pct", "pressure_resistance_delta", "turnovers_under_pressure_p90",
]

# Metrics where a LOWER raw value is the better outcome -- percentile should
# be flipped so "high percentile" always means "good", consistent with every
# other column. Without this, e.g. a 95th-percentile pressure_resistance_delta
# would mean "one of the worst under pressure," which is backwards from how
# every other percentile in this table reads.
LOWER_IS_BETTER_METRICS = {"pressure_resistance_delta", "turnovers_under_pressure_p90"}


def add_positional_percentiles(profiles: pd.DataFrame) -> pd.DataFrame:
    """
    The format real scouting reports actually use: not raw numbers, but
    "88th percentile for progressive carries among centre-backs" -- a
    number is meaningless without knowing how it compares to positional
    peers. Adds one `{metric}_percentile` column per metric in
    PERCENTILE_METRICS, computed within each player's own position group.

    For metrics in LOWER_IS_BETTER_METRICS (e.g. turnovers under pressure,
    where fewer is better), the percentile is flipped so a high percentile
    always means "good" across every column consistently -- otherwise a
    player ranked 95th percentile for turnovers would actually be one of
    the worst players in the pool at holding onto the ball, which reads
    backwards next to every other percentile column.
    """
    result = profiles.copy()
    for metric in PERCENTILE_METRICS:
        if metric not in result.columns:
            continue
        pct = result.groupby("position")[metric].rank(pct=True) * 100
        if metric in LOWER_IS_BETTER_METRICS:
            pct = 100 - pct
        result[f"{metric}_percentile"] = pct.round(0)
    return result


def build_full_scouting_report(actions: pd.DataFrame, rated_actions: pd.DataFrame,
                                match_ids: list[int]) -> pd.DataFrame:
    """
    One-call convenience wrapper: combines the base per-90 profile, the
    pressure/footedness/buildup layer, shot-creation/box-threat stats, and
    positional percentile rankings into a single detailed scouting table.
    Also fixes the "Substitute" position placeholder using actual on-pitch
    position from touches -- see get_actual_positions().
    """
    player_minutes = load_player_minutes(match_ids)
    base = build_player_profiles(actions, rated_actions, player_minutes)

    actions_wp = join_pressure_flag(actions, match_ids)
    actual_positions = get_actual_positions(actions_wp)
    base = base.merge(actual_positions, on="player_id", how="left")
    base["position"] = np.where(
        base.position.isin([None, "Substitute"]) & base.actual_position.notna(),
        base.actual_position, base.position,
    )
    base = base.drop(columns=["actual_position"])

    dom_foot = infer_dominant_foot(actions_wp)
    detail = build_pressure_footedness_buildup_profile(actions_wp, dom_foot, player_minutes)
    detail_cols = [c for c in detail.columns if c not in ("minutes_played",)]
    base = base.merge(detail[detail_cols], on="player_id", how="left")

    creation = build_shot_creation_and_box_threat_profile(actions, player_minutes)
    base = base.merge(creation, on="player_id", how="left")

    return add_positional_percentiles(base)


def build_player_profiles(actions: pd.DataFrame, rated_actions: pd.DataFrame,
                           player_minutes: pd.DataFrame) -> pd.DataFrame:
    """
    One row per player, per-90 stats:
      - passes_p90, pass_completion_pct
      - progressive_passes_p90 (pass that moves the ball >=10m upfield)
      - dribbles_p90, dribble_success_pct
      - defensive_actions_p90 (tackles + interceptions)
      - shots_p90
      - xt_p90 (Expected Threat generated per 90 minutes -- the single best
        "how much attacking value did this player create" summary number)
    """
    minutes = (player_minutes.groupby("player_id")
               .agg(minutes_played=("minutes_played", "sum"),
                    player_name=("player_name", "first"),
                    position=("starting_position_name", lambda x: x.mode().iloc[0] if len(x.mode()) else None))
               .reset_index())

    passes = actions[actions.type_id.isin(PASS_TYPES)].copy()
    passes["progressive"] = (passes.end_x - passes.start_x) >= 10
    pass_stats = passes.groupby("player_id").agg(
        passes=("type_id", "count"),
        passes_completed=("result_id", lambda x: (x == 1).sum()),
        progressive_passes=("progressive", "sum"),
    ).reset_index()

    dribbles = actions[actions.type_id.isin(DRIBBLE_TYPES)]
    dribble_stats = dribbles.groupby("player_id").agg(
        dribbles=("type_id", "count"),
        dribbles_completed=("result_id", lambda x: (x == 1).sum()),
    ).reset_index()

    defense = actions[actions.type_id.isin(DEFENSIVE_ACTIONS)]
    defense_stats = defense.groupby("player_id").size().reset_index(name="defensive_actions")

    shots = actions[actions.type_id.isin(SHOT_TYPES)]
    shot_stats = shots.groupby("player_id").size().reset_index(name="shots")

    xt_stats = rated_actions.groupby("player_id").xt_value.sum().reset_index(name="total_xt")

    profile = minutes
    for df in [pass_stats, dribble_stats, defense_stats, shot_stats, xt_stats]:
        profile = profile.merge(df, on="player_id", how="left")
    profile = profile.fillna(0)

    p90 = profile.minutes_played.clip(lower=1) / 90
    profile["passes_p90"] = (profile.passes / p90).round(2)
    profile["pass_completion_pct"] = (100 * profile.passes_completed / profile.passes.replace(0, np.nan)).round(1)
    profile["progressive_passes_p90"] = (profile.progressive_passes / p90).round(2)
    profile["dribbles_p90"] = (profile.dribbles / p90).round(2)
    profile["dribble_success_pct"] = (100 * profile.dribbles_completed / profile.dribbles.replace(0, np.nan)).round(1)
    profile["defensive_actions_p90"] = (profile.defensive_actions / p90).round(2)
    profile["shots_p90"] = (profile.shots / p90).round(2)
    profile["xt_p90"] = (profile.total_xt / p90).round(3)

    return profile[profile.minutes_played >= 90].sort_values("xt_p90", ascending=False)


SIMILARITY_FEATURES = [
    "passes_p90", "progressive_passes_p90", "dribbles_p90",
    "defensive_actions_p90", "shots_p90", "xt_p90",
]

DETAILED_SIMILARITY_FEATURES = SIMILARITY_FEATURES + [
    "pressure_resistance_delta", "buildup_passes_p90", "progressive_carries_p90",
    "turnovers_under_pressure_p90",
]


def find_similar_players(profiles: pd.DataFrame, player_id: int, position_filter: bool = True,
                          top_n: int = 5, features: list[str] | None = None) -> pd.DataFrame:
    """
    'Find me a player like X' -- cosine similarity over normalized per-90
    stat vectors. position_filter=True restricts the search to players
    sharing the target's most-common starting position, which matters:
    a center-back and a winger will never look statistically similar in a
    useful way even if their raw numbers happen to align.

    Pass features=DETAILED_SIMILARITY_FEATURES (from this module) to include
    pressure-resistance and build-up involvement in the comparison, not just
    the base passing/dribbling/defending volume stats.
    """
    features = features or SIMILARITY_FEATURES
    target = profiles[profiles.player_id == player_id]
    if target.empty:
        raise ValueError(f"player_id {player_id} not found in profiles")
    target = target.iloc[0]

    pool = profiles[profiles.player_id != player_id]
    if position_filter and target.position:
        pool = pool[pool.position == target.position]
    if pool.empty:
        return pool

    feats = profiles[features].fillna(0)
    normed = (feats - feats.mean()) / feats.std().replace(0, 1)
    target_vec = normed.loc[target.name].values
    pool_normed = normed.loc[pool.index]

    # cosine similarity
    sims = pool_normed.values @ target_vec / (
        np.linalg.norm(pool_normed.values, axis=1) * np.linalg.norm(target_vec) + 1e-9
    )
    pool = pool.copy()
    pool["similarity"] = sims
    return pool.sort_values("similarity", ascending=False).head(top_n)
