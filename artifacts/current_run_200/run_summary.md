# Current Run Summary

## Status
- Run succeeded: yes
- Base input folder: `/Users/amanoni/Desktop/BOSSONFLProg/outputs/draft_mvp_20260419`
- Extension input folder: `/Users/amanoni/Desktop/BOSSONFLProg/outputs/draft_mvp_extension_20260419`
- Artifact folder: `/Users/amanoni/Desktop/BOSSONFLProg/artifacts/current_run_200`
- Execution timestamp (UTC naive): `2026-04-20 16:56:40`

## Entrypoints Used
- Player ingestion: ad hoc CSV load from the two dataset folders into the existing `players` schema expected by `backend.app.board_builder.build_final_board`.
- Analytics/base score computation: adapted the two analytics CSVs into `analytical_scores`, then consumed by `backend.app.board_builder.build_final_board`.
- Scout report aggregation: `backend.app.scout_scoring.aggregate_scout_reports`.
- Final board generation: `backend.app.board_builder.build_final_board`.
- Stage 4 output generation: `backend.app.output_generation.build_top_n_board_output` and `backend.app.output_generation.build_position_sliced_output`.

## Row Counts
- Input base players.csv rows: 100
- Input base analytics_inputs.csv rows: 100
- Input base scout_reports.csv rows: 200
- Input extension new_players.csv rows: 100
- Input extension new_analytics_inputs.csv rows: 100
- Input extension new_scout_reports.csv rows: 200
- Combined input players rows: 200
- Combined input analytics rows: 200
- Combined input scout reports rows: 400
- Adapted players rows: 200
- Adapted analytical_scores rows: 200
- Aggregated scouts rows: 200
- Output final_board.csv rows: 200
- Output top_100_board.csv rows: 100
- Output position_slices.json positions: 10

## Validation Checks
- All three combined datasets joined cleanly on player_id: yes
- Adapted datasets joined cleanly on canonical player_id: yes
- final_score = base_score + scout_adjustment for every row: yes
- final_rank strictly ordered ascending: yes
- Stage 4 position_rank contiguous and valid within each exact position slice: yes
- Players missing scout data: 0
- Duplicate source player_ids in combined players inputs: 0
- Duplicate source player_ids in combined analytics inputs: 0
- Duplicate source report_ids in combined scout inputs: 0
- Duplicate final board player_ids: 0
- Duplicate final ranks: 0

## Pipeline Flags
- Scout aggregation applied: yes
- Stage 4 outputs generated: yes

## Top 10 Players By Final Rank
- 1. Fernando Mendoza (QB, Indiana) final_score=100.826, base_rank=1, delta=+0
- 2. Arvell Reese (EDGE, Ohio State) final_score=99.802, base_rank=2, delta=+0
- 3. Jeremiyah Love (RB, Notre Dame) final_score=98.973, base_rank=3, delta=+0
- 4. Caleb Downs (S, Ohio State) final_score=97.783, base_rank=4, delta=+0
- 5. Sonny Styles (LB, Ohio State) final_score=96.970, base_rank=5, delta=+0
- 6. Rueben Bain Jr. (EDGE, Miami) final_score=95.732, base_rank=6, delta=+0
- 7. Francis Mauigoa (OT, Miami) final_score=94.791, base_rank=7, delta=+0
- 8. David Bailey (EDGE, Texas Tech) final_score=93.665, base_rank=8, delta=+0
- 9. Mansoor Delane (CB, LSU) final_score=92.676, base_rank=9, delta=+0
- 10. Carnell Tate (WR, Ohio State) final_score=91.704, base_rank=10, delta=+0

## Biggest Risers Vs Base Rank
- 148. Nick Barrett (DT, South Carolina) final_score=60.474, base_rank=150, delta=+2
- 33. Trey Zuhn III (OT, Texas A&M) final_score=79.338, base_rank=34, delta=+1
- 35. Emmett Johnson (RB, Nebraska) final_score=78.983, base_rank=36, delta=+1
- 38. Kayden McDonald (DT, Ohio State) final_score=78.486, base_rank=39, delta=+1
- 43. Lee Hunter (DT, Texas Tech) final_score=77.649, base_rank=44, delta=+1

## Biggest Fallers Vs Base Rank
- 117. Jaishawn Barham (EDGE, Michigan) final_score=65.505, base_rank=115, delta=-2
- 34. Cashius Howell (EDGE, Texas A&M) final_score=79.281, base_rank=33, delta=-1
- 36. D'Angelo Ponds (CB, Indiana) final_score=78.921, base_rank=35, delta=-1
- 39. Julian Neal (CB, Arkansas) final_score=78.447, base_rank=38, delta=-1
- 44. Will Lee III (CB, Texas A&M) final_score=77.629, base_rank=43, delta=-1

## Warnings / Schema Mismatches / Null Handling
- Analytics input had missing size fields: height_inches nulls=153, weight_lbs nulls=153; optional downstream fields were left null and missing_feature_count/has_imputed_features were set.

## Assumptions / Tiny Adapters
- The 200-player run combined the base files from outputs/draft_mvp_20260419 with the extension files from outputs/draft_mvp_extension_20260419.
- Source player_id values were normalized to the schema-required deterministic canonical ID format for in-memory execution only; the source CSVs were not modified.
- Source positions OL and DL were mapped to canonical OT and DT respectively because the simplified dataset does not distinguish OT vs IOL or DT vs other DL subtypes.
- Source position_group values offense/defense were replaced with the schema-required canonical groups (QB, SKILL, OL, DL, LB, DB).
- Simplified analytics rows were expanded into analytical_scores rows by using base_score_proxy as base_score, deriving analytical base_rank/position_rank from sorted base_score, and filling missing optional model fields with null/default values.
- Simplified scout grades on a 0-100 scale were linearly rescaled to the pipeline contract ranges: overall_grade -> 1-7 and trait grades -> 1-5.
- The simplified scout feed exposed three trait grades; slots 4 and 5 were filled with the mean of the first three traits so the existing three-trait average was preserved when passed through the five-slot scorer.
- scout_name was mapped to scout_id, confidence_1_3 was set to the neutral value 2 for all reports, and missing narrative fields were populated from the provided summary/strengths/concerns text.
