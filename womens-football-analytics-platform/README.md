# Women's Football Analytics Platform

Scouting + tactical analysis + (eventually) video tracking, built
specifically for women's football. Free/open data for women's football is
real — StatsBomb in particular has prioritized it — but "current season"
and "youth" both have real, structural gaps that this README explains
honestly rather than papering over.

## The four layers

| Layer | Purpose | Data source | Status |
|---|---|---|---|
| **0 — Monitoring** | live fixtures, results, standings | TheSportsDB (free, verified) | ✅ built, confirmed real current data |
| **1 — Scouting analytics** | xT, detailed per-90 profiles, similarity search | StatsBomb open data (free) | ✅ built, **all 5 domestic leagues, cross-league search** |
| **2 — Tactical patterns** | pass networks, PPDA (pressing) | same as Layer 1 | ✅ built, tested end-to-end |
| **3 — Video/tracking** | your own deep + current data | Club's own match video | 🔲 scaffolded, plan written |

## Why current/upcoming seasons aren't in the deep data — and what actually fills that gap

**StatsBomb's open data is a fixed, periodic release, not a live feed.**
Checked directly: the newest domestic-league season in the catalog is
2023/24 for all five leagues; the newest thing overall is Women's Euro
2025. There is nothing from the current 2025/26 season, and the 2026/27
season (kicking off across Europe this August) will never appear — not
because of a bug or missing config, but because StatsBomb releases
historical seasons periodically as a community/research contribution, and
selling *current* deep data is their actual paid product. This is standard
industry structure, confirmed independently: professional scouts report
using "Wyscout for video and basic data, StatsBomb for advanced metrics"
— i.e., even working scouts split current-season and deep-analysis needs
across different tools, because no single free source does both. (Also
worth knowing: FBref, long a free fallback for advanced stats, lost its
Opta data license in January 2026 and is no longer reliable for this.)

**What actually fills the current-season gap in this platform**:
`src/data/womens_thesportsdb.py` (Layer 0) — verified directly against
real fixtures/results for NWSL, WSL, and Frauen-Bundesliga. It's shallow
(scores, fixtures, standings — no event data), which is the honest
trade-off: current + deep simultaneously is what the paid providers
(Wyscout, Opta, InStat) sell, and is the realistic upgrade path once this
free prototype proves value.

## What scouts and analysts actually look for — researched, then built

Rather than guessing at "detailed," I looked at what real scouting
frameworks and recruitment-analyst workflows actually prioritize:

- **Percentile rankings against positional peers**, not raw numbers — e.g.
  "88th percentile for progressive carries among center-backs" is the
  standard format real scouting reports use, because a raw number is
  meaningless without knowing the distribution. → `add_positional_percentiles()`
- **Key passes and passes into the penalty area** are explicitly weighted
  categories in professional scouting frameworks (creativity/chance
  creation). → `build_shot_creation_and_box_threat_profile()`: key passes
  p90 (derived from possession chains, since SPADL doesn't tag shot-assists
  directly), passes into the box + completion %, crosses + completion %
- **Progressive carries/runs** as a distinct signal from passing —
  ball-progression ability specifically. Already built; now percentile-ranked.
- Scouts explicitly blend data with observation/video rather than trusting
  numbers alone — a real constraint this platform can't and shouldn't
  pretend to solve; it's built to support that process (numeric signal +
  percentile context), not replace the human judgment part.

## Detailed scouting — what's actually in the profiles now

**Base per-90 stats**: passes, pass completion %, progressive passes,
dribbles, dribble success %, defensive actions, shots, **xT p90**.

**Shot creation & box threat** (new): key passes p90, passes into the box
p90 + completion %, crosses p90 + completion %.

**Pressure resistance** (rejoined from StatsBomb's raw event stream — SPADL
drops this field, ~97% match rate via `original_event_id`):
`pass_completion_open_pct` vs `pass_completion_under_pressure_pct`,
`pressure_resistance_delta`, `turnovers_under_pressure_p90`.

**Footedness under pressure**: dominant foot is *inferred* (no official
field in the data) from which foot appears more often across a player's
actions — flagged as a proxy, not ground truth. Then
`dominant_foot_pass_completion_under_pressure_pct` vs
`weak_foot_pass_completion_under_pressure_pct`.

**Build-up involvement**: `buildup_passes_p90` (own defensive third),
`progressive_carries_p90` (dribbles/carries advancing ≥10m).

**Positional percentiles** (expanded): every core metric now has a
`{metric}_percentile` column, computed within the player's own position
group — 18 metrics total, covering volume/progression, shot creation, pass
quality, and pressure resistance. Metrics where *lower is better* (turnovers
under pressure, pressure-resistance delta) have their percentile flipped so
a high percentile always means "good" consistently across every column —
otherwise a 95th-percentile turnover rate would actually mean one of the
*worst* players in the pool at holding the ball, which reads backwards.

**Cross-league similarity search**: cosine similarity over normalized
per-90 stats (optionally including pressure/build-up), searchable within
one league or across all 1,393 players in all five combined. Tested: Lauren
Hemp's closest cross-league comps are Linda Caicedo (Liga F, 0.92
similarity), Emilie Haavi (Serie A Women, 0.90), and Klara Bühl
(Frauen-Bundesliga, 0.87) — real, recognizable attacking wide players, not
noise.

**Bug fixed along the way**: StatsBomb tags substitutes' position as
literally `"Substitute"`, corrupting position-filtered comparisons for
roughly a third of any pool. Fixed by deriving actual on-pitch position
from touch locations instead (`get_actual_positions()`).

## Live in-play data — confirmed real, not just fixtures/results

Layer 0 (TheSportsDB) covers pre/post-match fixtures and results, but not
what's happening *during* a live match. Verified a genuinely live source
directly against API-Football's own documentation:

- `/fixtures?live=all` — every match currently in play, any league
- `/fixtures/events?fixture=X` — goal/card/sub timeline, updates every 15s
- `/fixtures/statistics?fixture=X` — live possession, shots, corners, etc.

**The honest constraint**: the free tier is 100 requests/day. True
15-second continuous polling for one 90-minute match alone would burn
~360 requests — over 3x the entire day's quota. `LiveMatchTracker` in
`src/data/live_data_womens.py` is built around that reality: it enforces
API-Football's own recommended minimum poll intervals (15s events, 60s
stats) and tracks requests used so you can see the budget draining rather
than silently hitting a rate limit. The dashboard's Live tab wires this in
as an on-demand "check now" button rather than auto-refresh, so you control
how much quota each check costs — real-time in the sense of "accurate
right now when you ask," not "streaming continuously," on the free tier.

## Every domestic league now has a full-season scouting pool

| League | Season | Matches | Players (90+ min) |
|---|---|---|---|
| WSL | 2023/24 | 132 | 265 |
| Liga F | 2023/24 | 240 | 357 |
| Frauen-Bundesliga | 2023/24 | 132 | 264 |
| Serie A Women | 2023/24 | 130 | 231 |
| NWSL | 2023 | 137 | 276 |
| **Combined** | | **771** | **1,393** |

Plus the xT model itself is fit across **all 13 available competition/
season combinations** (1,310 matches, ~2.55M actions, including both World
Cups and both Euros) — see `data/cache/xt_model_womens_full_v2.pkl`.

## Youth scouting — researched, and honestly scoped

Checked directly: **no free deep-event dataset exists for youth women's
football** — StatsBomb's open data has exactly one youth competition at
all (a 1979 men's U20 World Cup), nothing recent, nothing women's. FIFA
publishes aggregate research (relative age effect, academy pathways) after
each U-17/U-20 Women's World Cup, useful for cohort-level context but not
player-level event data.

Beyond the data gap, there's a real reason this platform doesn't just
extend the same named-individual-dossier approach to minors: data
protection law (GDPR Article 8 and equivalents) treats under-18s' personal
data differently, and real academies handle youth player data under
safeguarding policies — guardian consent, restricted access — not as a
broadly-shared public tool. Full writeup, including what a responsible
youth module would actually look like (cohort/aggregate-level, not
individual dossiers), in `docs/youth_scouting_research.md`.

## Setup

```bash
pip install -r requirements.txt
```

**Layer 1 (deep analysis)** — no credentials needed, cached model included:
```bash
python -m src.report.generate_report --match_id <id> --competition_id 37 --season_id 281
```

**Layer 0 (live monitoring)** — no credentials needed:
```python
from src.data.womens_thesportsdb import WomensSportsDBClient
WomensSportsDBClient().recent_results("NWSL")
```

**Dashboard** (all four layers, one UI, 5-league + combined scouting pools):
```bash
streamlit run app/dashboard.py
```

**Rebuild any league's scouting pool** (edit the two IDs at the top):
```bash
python3 scripts/build_scouting_pool.py
```

## Known rough edges

- `socceraction` needs `pandera==0.17.2` and `multimethod==1.10` specifically.
- Pass networks include substitutes, causing some node overlap.
- Liga F / Serie A Women's TheSportsDB league IDs aren't confirmed —
  use `WomensSportsDBClient.search_all_leagues()`.
- Dominant foot is inferred, not official.
- The raw ~126MB SPADL corpus isn't shipped (only the fitted model +
  scouting pools are) — re-run `scripts/fit_full_corpus.py` if you need
  raw action-level data.
- Key-pass detection uses a simple heuristic (pass immediately preceding a
  teammate's shot in the same possession chain) — this undercounts
  secondary assists and doesn't weight by shot quality.

## Next steps

1. Get a personal TheSportsDB key before relying on the shared free one
2. Confirm Liga F / Serie A Women league IDs on TheSportsDB for Layer 0
3. Filter pass networks to starting-XI-only passes
4. If youth scouting is genuinely needed: scope an aggregate/cohort-level
   module using FIFA's published U-17/U-20 research rather than
   individual dossiers (see `docs/youth_scouting_research.md`)
5. Start Layer 3 (video/tracking) via `src/video/README.md` — worth
   checking whether `roboflow/sports`' detection model (trained on men's
   footage) generalizes to women's broadcast footage or needs fine-tuning
