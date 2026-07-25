# v2 Draft Analytics Data Dictionary

## Dataset Overview

- `players_v2.csv`: identity-anchored prospect table keyed by `player_id`. NFL.com draft tracker is the primary identity source.
- `analytics_inputs_v2.csv`: model-ready analytical inputs that combine verified measurables, latest-season production, ranking context, and engineered score fields.
- `position_stats_v2.csv`: raw latest-season position-aware stat slots. These are not universally comparable across positions.
- `source_manifest_v2.csv`: provenance ledger for identity, ranking context, measurables, and stats sources used for each player.

## Field Notes

### `players_v2.csv`

- `player_id`: stable snake_case identifier derived from player name, normalized position, and school.
- `position`: locked vocabulary: `QB`, `RB`, `WR`, `TE`, `OT`, `IOL`, `EDGE`, `DT`, `LB`, `CB`, `S`, `K`, `P`, `LS`.
- `position_group`: locked vocabulary: `offense`, `defense`, `special_teams`.
- `class_year`: NFL.com tracker class label when present.
- `nfl_com_grade`: raw NFL.com tracker grade.
- `source_name_identity` / `source_url_identity`: primary identity provenance, anchored to NFL.com draft tracker pages.

### `analytics_inputs_v2.csv`

- `games_played`: latest-season game count from ESPN game logs when the public page exposed it.
- `height_inches`, `weight_lbs`: verified public measurables from ESPN player pages.
- `experience_score`: engineered 0-100 proxy using class year, number of seasons with public stat rows, and latest-season games played when available.
- `production_score_v2`: engineered 0-100 position-aware latest-season production proxy. It uses different stat families by position and stays `NULL` when public production data is too thin to support it.
- `athleticism_score_v2`: engineered 0-100 measurable proxy based on verified height/weight only. This is a conservative size-profile score, not a combine-testing score.
- `consensus_rank_proxy_v2`: 0-100 board-strength proxy derived from the NFL.com top-200 prospect pool order used for this dataset.
- `nfl_com_grade_normalized`: NFL.com grade rescaled from a 5.0-7.5 tracker band into 0-100 and clipped.
- `base_score_inputs_completeness`: percent of key analytical inputs present across games played, measurables, engineered scores, and ranking fields.
- `source_name_primary` / `source_url_primary`: primary non-identity analytical provenance for the row, usually the ESPN stats page when resolved.

### `position_stats_v2.csv`

- `stat_*_name` / `stat_*_value`: raw latest-season position-aware stat slots.
- These fields are position-specific and should not be treated as universally comparable across positions.
- For OL and sparse positions, measurable or availability fields may be used in place of richer production stats when that is all the public record supports.
- `source_name_stats` / `source_url_stats`: provenance for the raw stat slot row.

### `source_manifest_v2.csv`

- `source_type`: one of `identity`, `ranking_context`, `measurables`, `stats`.
- `notes`: short audit note describing how the source contributed to the row.

## Raw vs Engineered Fields

- Raw fields: player identity, class year, NFL.com grade, games played, height, weight, and all `position_stats_v2` stat slots.
- Engineered fields: `experience_score`, `production_score_v2`, `athleticism_score_v2`, `consensus_rank_proxy_v2`, `nfl_com_grade_normalized`, `base_score_inputs_completeness`.

## Comparability

- Broadly comparable across positions: `experience_score`, `athleticism_score_v2`, `consensus_rank_proxy_v2`, `nfl_com_grade_normalized`, `base_score_inputs_completeness`.
- Position-aware only: `production_score_v2` and every field in `position_stats_v2`.
