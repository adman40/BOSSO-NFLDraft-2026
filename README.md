# BOSSO NFL Draft Board

An interactive 2026 NFL Draft board backed by a reproducible Python scoring pipeline. The project combines position-aware analytical signals with structured scouting reports, then presents the resulting Top 100 in a fast, filterable browser interface.

> This is an independent evaluation project, not an official NFL, NFL.com, or ESPN product. Rankings are a historical 2026-cycle snapshot, not live advice or a prediction of draft outcomes.

## What it demonstrates

- A validated data contract for players, scouting reports, analytical scores, and published board rows
- Position-aware scoring with missing-data handling, confidence adjustments, scout reliability, and bounded scouting influence
- Deterministic board construction and explainable player summaries
- 150 unit and pipeline tests covering validation, ranking, scoring, aggregation, and output generation
- A dependency-light static React interface with search, position filters, sortable columns, responsive reports, and accessible keyboard controls

## Product preview

Serve the static frontend from the repository root:

```bash
python3 -m http.server 4173 --directory frontend
```

Then open [http://localhost:4173](http://localhost:4173). Select a player to inspect scores, scouting evidence, role projection, and the most recent available college season.

## Architecture

```text
public source snapshots + scout reports
                |
      scripts/run_scout_aggregation_v2.py
                |
      scripts/run_stage3_v2.py
                |
  validated analytical scores + final board artifacts
                |
           frontend/data/*.js
                |
       static interactive draft board
```

| Area | Responsibility |
| --- | --- |
| `backend/app/schema_contract.py` | Schemas, controlled vocabularies, deterministic player IDs, and validation rules |
| `backend/app/analytical_scoring.py` | Position-aware analytical model and diagnostics |
| `backend/app/scout_scoring.py` | Scout-report normalization and reliability-aware aggregation |
| `backend/app/board_builder.py` | Final score calculation, ranking, and scout-adjustment controls |
| `backend/app/output_*.py` | Board rows, position slices, and presentation enrichment |
| `scripts/` | Data collection and reproducible pipeline entry points |
| `frontend/` | Static React dashboard deployable to Vercel or any static host |

## Run the pipeline

Requires Python 3.11+.

```bash
# Install test tooling
python3 -m pip install -e '.[dev]'

# Aggregate the included scout-report snapshots
python3 scripts/run_scout_aggregation_v2.py

# Normalize inputs, score prospects, validate the run, and write a board artifact
python3 scripts/run_stage3_v2.py

# Run the automated test suite
python3 -m pytest -q
```

`run_stage3_v2.py --dry-run` validates and normalizes inputs without invoking the scorer. Pipeline run artifacts are intentionally excluded from version control because they are reproducible outputs.

## Data and methodology

The included data snapshot contains player identity, position, public measurables, latest-season context, and scouting-report inputs. The analytical layer uses position-aware production, athleticism, and experience signals. It calibrates missing evidence, constrains the effect of scouting adjustments, and emits diagnostics before a board is considered promotable.

- `outputs/draft_analytics_v2_20260420/data_dictionary_v2.md` documents raw fields, engineered fields, and comparability constraints.
- `outputs/draft_analytics_v2_20260420/source_manifest_v2.csv` records row-level public-source provenance.
- Public NFL.com and ESPN data is used as source material. Their names, logos, and player imagery remain the property of their respective owners.

The model is designed for transparency and experimentation, not as a substitute for professional scouting. In particular, the athleticism field is a measurable-based proxy rather than combine testing, and production signals are only comparable within their intended positional context.

## Development notes

The frontend intentionally loads React from a CDN and has no build step, so it can be deployed as a static site. Optional local player-headshot downloads are treated as a cache and are not committed; the application falls back to public remote imagery or generated initials.

No open-source license has been selected for this repository.
