# Youth scouting — research findings

## The data reality: no free deep-event dataset exists

Checked directly against StatsBomb open data: the only youth competition in
the entire catalog is the 1979 men's U20 World Cup — no women's youth
competitions at all, and nothing recent enough to be useful even if gender
matched. This isn't a gap to configure around; StatsBomb (and every other
free source checked for this platform) simply doesn't publish event-level
data for youth women's football.

What **does** exist publicly:

- **FIFA Training Centre** publishes aggregate research reports after each
  U-17 and U-20 Women's World Cup — squad composition, relative age effect,
  club-vs-academy pathways, percentage of players with youth-national-team
  caps, etc. This is genuinely useful for *cohort-level* talent-pathway
  context (e.g., "how much of this age group's best talent comes through
  professional academies vs. school systems in a given country"), but it's
  FIFA's own published analysis, not a raw event dataset — there's nothing
  to pull programmatically for individual match/player event data.
- Wikipedia and similar sources have squad lists, results, and basic
  tournament stats for U-17/U-20 Women's World Cups — enough to know who
  played, not enough to build the kind of per-90/pressure-resistance
  profiles this platform builds for senior leagues.

**What would actually close this gap**: the same paid providers already
identified for current-season senior data — Wyscout, InStat, and similar —
explicitly market youth/academy coverage, and this is genuinely where the
industry gets youth event data from. Same conclusion as the senior-football
data gap, just arriving even sooner here since there's no free tier at all
for youth women's football specifically.

## Why this platform doesn't build a youth module the same way

Beyond the pure data-availability gap, extending the *same* approach used
for senior players — named individual profiles, pressure-resistance
breakdowns, cross-league similarity search — onto minors (players under 18,
which is most of the U-17 field and much of the U-20 field) is a different
kind of task with real professional obligations attached, not just a
smaller dataset:

- **Data protection law treats minors' data differently.** GDPR (Article 8)
  and equivalent regimes elsewhere impose stricter consent and processing
  requirements for under-18s' personal data than adults'. A detailed,
  named, individually-searchable performance dossier on a 15-year-old is a
  meaningfully different data-protection situation than the same dossier on
  a 25-year-old professional.
- **This is standard practice inside real academies, not a novel concern.**
  Professional clubs' youth departments already handle this under
  safeguarding policies — guardian consent, data minimization, restricted
  internal access rather than anything public-facing or broadly shared.
  A platform built for external/public use shouldn't casually replicate
  that without the same controls.

**Recommendation if you want to extend this platform to youth**: build
cohort/aggregate-level analysis (e.g., squad-level or age-group-level
patterns, similar to what FIFA itself publishes) rather than named,
individually detailed dossiers, unless this is being built for use inside
an actual club's youth department that already has the guardian consent
and safeguarding infrastructure in place for individual player data. That's
a scoping and access-control decision, not a data-engineering one — happy
to help design the aggregate-level version if useful.
