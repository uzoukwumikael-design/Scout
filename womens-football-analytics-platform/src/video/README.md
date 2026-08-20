# Layer 3 — Video / tracking pipeline (not yet built)

This is the layer that eventually removes the free-data ceiling entirely:
once it works, you generate your own deep, current, event-level data on the
club's own matches instead of depending on any third party's release
schedule or free tier.

## Don't start from zero

`roboflow/sports` (github.com/roboflow/sports, MIT-licensed analytics code)
already implements most of the hard parts for broadcast-camera soccer video:

- **Player/ball/referee/keeper detection** — YOLOv8, trained on the
  Roboflow "football-players-detection" dataset (DFL Bundesliga Data
  Shootout footage)
- **Multi-object tracking** — ByteTrack, via the `supervision` library, to
  keep consistent IDs across frames
- **Team classification without manual jersey rules** — SigLIP embeddings
  of player crops, reduced with UMAP, clustered with KMeans. Notably more
  robust than color-thresholding, which breaks on kit clashes/lighting.
- **Pitch keypoint detection + homography** — maps broadcast pixel
  coordinates onto a real 2D pitch, which is the step that turns raw
  video into StatsBomb-style (x, y) tracking data
- **"Radar" view** — the 2D top-down representation coaches actually want
  to look at

Note: the `ultralytics` (YOLO) dependency in that repo is AGPL-3.0
licensed — fine for internal club tooling, but worth knowing before any
commercial redistribution.

## Planned build order for this layer

1. Fork/vendor `roboflow/sports`' soccer example as a starting point rather
   than rebuilding detection+tracking+homography from scratch.
2. Validate against **SoccerNet** (soccer-net.org) — open broadcast footage
   with tracking/re-identification benchmarks — before pointing the
   pipeline at the club's own footage. This tells you your accuracy
   numbers against a known standard, not just "it looks right on our tape."
3. Add jersey-number OCR for firm player identity (SigLIP clustering gets
   you team, not identity) — this is flagged as an open problem in the
   `roboflow/sports` repo itself, so budget real time for it.
4. Output tracking frames in the same schema `kloppy` expects, so
   everything in `src/analytics/` and `src/viz/` works unmodified against
   your own footage.
5. Only then: real-time/near-real-time processing, if the club wants
   during-match dashboards rather than post-match reports.

## Prototyping without your own footage yet

Metrica Sports publishes free sample tracking + event data
(github search: "metrica-sports sample-data") — useful for building and
testing pitch-control / Voronoi-space models in `src/analytics/` before
Layer 3 exists at all.
