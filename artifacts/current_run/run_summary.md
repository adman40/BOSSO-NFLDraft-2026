# Current Run Summary

## Status
- Run succeeded: yes
- Input folder: `/Users/amanoni/Desktop/BOSSONFLProg/outputs/draft_mvp_20260419`
- Artifact folder: `/Users/amanoni/Desktop/BOSSONFLProg/artifacts/current_run`
- Execution timestamp (UTC naive): `2026-04-19 21:26:40`

## Entrypoints Used
- Player ingestion: ad hoc CSV load from `outputs/draft_mvp_20260419/players.csv` into the existing `players` schema expected by `backend.app.board_builder.build_final_board`.
- Analytics/base score computation: adapted `analytics_inputs.csv` into `analytical_scores`, then consumed by `backend.app.board_builder.build_final_board`.
- Scout report aggregation: `backend.app.scout_scoring.aggregate_scout_reports`.
- Final board generation: `backend.app.board_builder.build_final_board`.
- Stage 4 output generation: `backend.app.output_generation.build_top_n_board_output` and `backend.app.output_generation.build_position_sliced_output`.

## Row Counts
- Input players.csv rows: 100
- Input analytics_inputs.csv rows: 100
- Input scout_reports.csv rows: 200
- Adapted players rows: 100
- Adapted analytical_scores rows: 100
- Aggregated scouts rows: 100
- Output final_board.csv rows: 100
- Output top_100_board.csv rows: 100
- Output position_slices.json positions: 10

## Validation Checks
- Raw datasets joined cleanly on player_id: yes
- Adapted datasets joined cleanly on canonical player_id: yes
- final_score = base_score + scout_adjustment for every row: yes
- final_rank strictly ordered ascending: yes
- Stage 4 position_rank contiguous and valid within each exact position slice: yes
- Players missing scout data: 0
- Duplicate source player_ids in players.csv: 0
- Duplicate source player_ids in analytics_inputs.csv: 0
- Duplicate source report_ids in scout_reports.csv: 0
- Duplicate final board player_ids: 0
- Duplicate final ranks: 0

## Pipeline Flags
- Scout aggregation applied: yes
- Stage 4 outputs generated: yes

## Top 10 Players By Final Rank
- 1. Fernando Mendoza (QB, Indiana) final_score=100.661, base_rank=1, delta=+0
- 2. Arvell Reese (EDGE, Ohio State) final_score=99.652, base_rank=2, delta=+0
- 3. Jeremiyah Love (RB, Notre Dame) final_score=98.609, base_rank=3, delta=+0
- 4. Caleb Downs (S, Ohio State) final_score=97.666, base_rank=4, delta=+0
- 5. Sonny Styles (LB, Ohio State) final_score=96.628, base_rank=5, delta=+0
- 6. Rueben Bain Jr. (EDGE, Miami) final_score=95.583, base_rank=6, delta=+0
- 7. Francis Mauigoa (OT, Miami) final_score=94.571, base_rank=7, delta=+0
- 8. David Bailey (EDGE, Texas Tech) final_score=93.516, base_rank=8, delta=+0
- 9. Mansoor Delane (CB, LSU) final_score=92.515, base_rank=9, delta=+0
- 10. Carnell Tate (WR, Ohio State) final_score=91.580, base_rank=10, delta=+0

## Biggest Risers Vs Base Rank
- 79. Michael Trigg (TE, Baylor) final_score=65.421, base_rank=80, delta=+1
- 85. Zakee Wheatley (S, Penn State) final_score=64.121, base_rank=86, delta=+1
- 1. Fernando Mendoza (QB, Indiana) final_score=100.661, base_rank=1, delta=+0
- 2. Arvell Reese (EDGE, Ohio State) final_score=99.652, base_rank=2, delta=+0
- 3. Jeremiyah Love (RB, Notre Dame) final_score=98.609, base_rank=3, delta=+0

## Biggest Fallers Vs Base Rank
- 80. Jaishawn Barham (EDGE, Michigan) final_score=65.356, base_rank=79, delta=-1
- 86. LT Overton (EDGE, Alabama) final_score=64.105, base_rank=85, delta=-1
- 1. Fernando Mendoza (QB, Indiana) final_score=100.661, base_rank=1, delta=+0
- 2. Arvell Reese (EDGE, Ohio State) final_score=99.652, base_rank=2, delta=+0
- 3. Jeremiyah Love (RB, Notre Dame) final_score=98.609, base_rank=3, delta=+0

## Warnings / Schema Mismatches / Null Handling
- Analytics input had missing size fields: height_inches nulls=53, weight_lbs nulls=53; optional downstream fields were left null and missing_feature_count/has_imputed_features were set.

## Assumptions / Tiny Adapters
- Source player_id values were normalized to the schema-required deterministic canonical ID format for in-memory execution only; the source CSVs were not modified.
- Source positions OL and DL were mapped to canonical OT and DT respectively because the current dataset does not distinguish OT vs IOL or DT vs other DL subtypes.
- Source position_group values offense/defense were replaced with the schema-required canonical groups (QB, SKILL, OL, DL, LB, DB).
- Simplified analytics rows were expanded into analytical_scores rows by using base_score_proxy as base_score, deriving analytical base_rank/position_rank from sorted base_score, and filling missing optional model fields with null/default values.
- Simplified scout grades on a 0-100 scale were linearly rescaled to the pipeline contract ranges: overall_grade -> 1-7 and trait grades -> 1-5.
- The simplified scout feed exposed three trait grades; slots 4 and 5 were filled with the mean of the first three traits so the existing three-trait average was preserved when passed through the five-slot scorer.
- scout_name was mapped to scout_id, confidence_1_3 was set to the neutral value 2 for all reports, and missing narrative fields were populated from the provided summary/strengths/concerns text.
