# Archived source adapters

This directory contains source adapters that were removed from the live
ingestion pipeline during the 2026 rebuild (see branch
`rebuild/nflverse-fidelity`), but kept around for a planned future feature.

## `espn_source.py`

ESPN hidden-API adapter. Originally used to bridge the gap when nflverse
appeared to be missing 2025 data. It's since been verified that nflverse
has full 2025 coverage for everything except injuries, so ESPN is no longer
needed for batch ingestion.

**Why we kept it**: planned 2026 feature where we pull realtime in-game PBP
from ESPN's `/plays` endpoint during live games, since nflverse only publishes
its nightly build ~15 minutes after each game ends. When that feature ships,
this adapter (plus the archived `id_resolver.py`) provides the ESPN↔gsis ID
mapping needed to join live plays back to nflverse historical data.

**Not imported by the main pipeline.** Do not re-add to `scripts/ingest.py`
without discussion — ESPN data has structural gaps (no EPA, no CPOE, no
snap counts) that make it unsuitable as an analytics source.
