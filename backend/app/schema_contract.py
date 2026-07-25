from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, datetime
import math
import re
import unicodedata
from typing import Any, Iterable


POSITION_VALUES = (
    "QB",
    "RB",
    "WR",
    "TE",
    "OT",
    "IOL",
    "EDGE",
    "DT",
    "LB",
    "CB",
    "S",
)

POSITION_GROUP_VALUES = (
    "QB",
    "SKILL",
    "OL",
    "DL",
    "LB",
    "DB",
)

COVERAGE_STATUS_VALUES = (
    "unscouted",
    "partially_scouted",
    "scouted",
)

DISAGREEMENT_LEVEL_VALUES = (
    "low",
    "medium",
    "high",
)

BOARD_TIER_VALUES = (
    "top_10",
    "round_1",
    "top_50",
    "top_100",
    "outside_top_100",
)

BOARD_TIER_RULES = (
    (BOARD_TIER_VALUES[0], 10),
    (BOARD_TIER_VALUES[1], 32),
    (BOARD_TIER_VALUES[2], 50),
    (BOARD_TIER_VALUES[3], 100),
    (BOARD_TIER_VALUES[4], None),
)

ACADEMIC_CLASS_VALUES = (
    "FR",
    "SO",
    "JR",
    "SR",
    "RS_SO",
    "RS_JR",
    "RS_SR",
    "GR",
)

SCOUT_INTERPRETATION_FLAG_VALUES = (
    "high_consensus_upside",
    "high_consensus_floor",
    "volatile_projection",
    "starter_traits_role_questions",
    "early_role_ready",
    "toolsy_but_unrefined",
)

RISER_FALLER_LABEL_VALUES = (
    "riser",
    "faller",
    "steady",
)

TRAIT_SLOT_VALUES = (1, 2, 3, 4, 5)

RAW_SCOUT_NARRATIVE_COLUMNS = (
    "role_projection",
    "strengths",
    "concerns",
    "evidence_notes",
    "early_field_reason",
    "early_field_blockers",
)


@dataclass(frozen=True)
class ColumnSpec:
    dtype: str
    required: bool
    description: str


TABLE_SCHEMAS: dict[str, dict[str, ColumnSpec]] = {
    "players": {
        "player_id": ColumnSpec("string", True, "Deterministic canonical player key."),
        "draft_cycle": ColumnSpec("Int64", True, "Draft class year."),
        "player_name": ColumnSpec("string", True, "Canonical player full name."),
        "first_name": ColumnSpec("string", False, "Given name."),
        "last_name": ColumnSpec("string", False, "Family name."),
        "display_name": ColumnSpec("string", False, "Derived convenience label."),
        "position": ColumnSpec("string", True, "Canonical scouting-rubric position."),
        "position_group": ColumnSpec("string", True, "Broader positional grouping."),
        "school": ColumnSpec("string", True, "Canonical school name."),
        "conference": ColumnSpec("string", False, "Conference name."),
        "academic_class": ColumnSpec("string", False, "Enrollment standing."),
        "height_in": ColumnSpec("Float64", False, "Height in inches."),
        "weight_lbs": ColumnSpec("Float64", False, "Weight in pounds."),
        "arm_length_in": ColumnSpec("Float64", False, "Arm length in inches."),
        "hand_size_in": ColumnSpec("Float64", False, "Hand size in inches."),
        "is_active_player": ColumnSpec("boolean", True, "Active in board pool."),
        "source_player_slug": ColumnSpec("string", False, "Stable upstream slug."),
        "created_at": ColumnSpec("datetime64[ns]", True, "Creation timestamp."),
        "updated_at": ColumnSpec("datetime64[ns]", True, "Update timestamp."),
    },
    "position_trait_map": {
        "position": ColumnSpec("string", True, "Canonical position."),
        "trait_slot": ColumnSpec("Int64", True, "Trait slot number 1-5."),
        "trait_name": ColumnSpec("string", True, "Machine-friendly trait key."),
        "trait_label": ColumnSpec("string", True, "Human-readable trait label."),
        "trait_description": ColumnSpec("string", False, "Trait definition."),
        "is_active": ColumnSpec("boolean", True, "Trait currently active."),
        "created_at": ColumnSpec("datetime64[ns]", False, "Creation timestamp."),
        "updated_at": ColumnSpec("datetime64[ns]", False, "Update timestamp."),
    },
    "analytical_scores": {
        "player_id": ColumnSpec("string", True, "Canonical player key."),
        "model_run_id": ColumnSpec("string", True, "Unique model run identifier."),
        "model_version": ColumnSpec("string", True, "Analytical model version."),
        "feature_set_version": ColumnSpec("string", True, "Feature set version."),
        "input_data_cutoff_date": ColumnSpec("datetime64[ns]", True, "Cutoff date."),
        "base_score": ColumnSpec("Float64", True, "Primary analytical score."),
        "base_rank": ColumnSpec("Int64", True, "Analytical ranking position."),
        "position_rank_analytical": ColumnSpec("Int64", False, "Rank by position."),
        "production_score": ColumnSpec("Float64", False, "Production sub-score."),
        "athleticism_score": ColumnSpec("Float64", False, "Athleticism sub-score."),
        "size_score": ColumnSpec("Float64", False, "Size sub-score."),
        "age_score": ColumnSpec("Float64", False, "Age sub-score."),
        "competition_score": ColumnSpec("Float64", False, "Competition sub-score."),
        "model_uncertainty": ColumnSpec("Float64", False, "Uncertainty estimate."),
        "missing_feature_count": ColumnSpec("Int64", True, "Missing feature count."),
        "has_imputed_features": ColumnSpec("boolean", True, "Imputation flag."),
        "created_at": ColumnSpec("datetime64[ns]", True, "Creation timestamp."),
    },
    "scout_reports": {
        "report_id": ColumnSpec("string", True, "Stable report row identifier."),
        "player_id": ColumnSpec("string", True, "Canonical player key."),
        "scout_id": ColumnSpec("string", True, "Scout identifier."),
        "report_date": ColumnSpec("datetime64[ns]", True, "Report submission date."),
        "draft_cycle": ColumnSpec("Int64", True, "Draft class year."),
        "position": ColumnSpec("string", True, "Canonical position."),
        "overall_grade_1_7": ColumnSpec("Float64", True, "Overall scout grade."),
        "confidence_1_3": ColumnSpec("Int64", True, "Scout confidence input."),
        "trait_1_name": ColumnSpec("string", True, "Trait slot 1 name."),
        "trait_1_grade_1_5": ColumnSpec("Float64", True, "Trait slot 1 grade."),
        "trait_2_name": ColumnSpec("string", True, "Trait slot 2 name."),
        "trait_2_grade_1_5": ColumnSpec("Float64", True, "Trait slot 2 grade."),
        "trait_3_name": ColumnSpec("string", True, "Trait slot 3 name."),
        "trait_3_grade_1_5": ColumnSpec("Float64", True, "Trait slot 3 grade."),
        "trait_4_name": ColumnSpec("string", True, "Trait slot 4 name."),
        "trait_4_grade_1_5": ColumnSpec("Float64", True, "Trait slot 4 grade."),
        "trait_5_name": ColumnSpec("string", True, "Trait slot 5 name."),
        "trait_5_grade_1_5": ColumnSpec("Float64", True, "Trait slot 5 grade."),
        "role_projection": ColumnSpec("string", True, "Projected NFL role."),
        "strengths": ColumnSpec("string", True, "Strengths summary."),
        "concerns": ColumnSpec("string", True, "Concerns summary."),
        "evidence_notes": ColumnSpec("string", False, "Supporting evidence notes."),
        "early_field_reason": ColumnSpec("string", False, "Gets on field early."),
        "early_field_blockers": ColumnSpec("string", False, "Blocks early playing time."),
        "is_complete_report": ColumnSpec("boolean", True, "Completeness flag."),
        "missing_trait_count": ColumnSpec("Int64", True, "Missing trait grades."),
        "created_at": ColumnSpec("datetime64[ns]", True, "Creation timestamp."),
    },
    "aggregated_scouts": {
        "player_id": ColumnSpec("string", True, "Canonical player key."),
        "aggregation_run_id": ColumnSpec("string", True, "Aggregation run id."),
        "aggregation_version": ColumnSpec("string", True, "Aggregation logic version."),
        "draft_cycle": ColumnSpec("Int64", True, "Draft class year."),
        "position": ColumnSpec("string", True, "Canonical position."),
        "created_at": ColumnSpec("datetime64[ns]", True, "Creation timestamp."),
        "has_scout_reports": ColumnSpec("boolean", True, "Coverage flag."),
        "coverage_status": ColumnSpec("string", True, "Coverage enum."),
        "scout_report_count": ColumnSpec("Int64", True, "Input report count."),
        "unique_scout_count": ColumnSpec("Int64", True, "Distinct scout count."),
        "avg_confidence_1_3": ColumnSpec("Float64", False, "Average confidence."),
        "reliability_factor": ColumnSpec("Float64", True, "Shrinkage factor."),
        "scout_mean_score": ColumnSpec("Float64", False, "Weighted mean score."),
        "scout_score_std": ColumnSpec("Float64", False, "Score dispersion."),
        "scout_score_min": ColumnSpec("Float64", False, "Minimum report score."),
        "scout_score_max": ColumnSpec("Float64", False, "Maximum report score."),
        "scout_overall_grade_mean_1_7": ColumnSpec("Float64", False, "Mean overall grade."),
        "scout_overall_grade_std_1_7": ColumnSpec("Float64", False, "Std overall grade."),
        "scout_signal_centered": ColumnSpec("Float64", False, "Position-centered signal."),
        "disagreement_penalty": ColumnSpec("Float64", False, "Penalty for disagreement."),
        "effective_scout_signal": ColumnSpec("Float64", False, "Post-shrinkage signal."),
        "scout_adjustment": ColumnSpec("Float64", False, "Capped board adjustment."),
        "trait_1_name": ColumnSpec("string", False, "Trait slot 1 name."),
        "trait_1_mean_1_5": ColumnSpec("Float64", False, "Trait slot 1 mean."),
        "trait_1_std_1_5": ColumnSpec("Float64", False, "Trait slot 1 std."),
        "trait_2_name": ColumnSpec("string", False, "Trait slot 2 name."),
        "trait_2_mean_1_5": ColumnSpec("Float64", False, "Trait slot 2 mean."),
        "trait_2_std_1_5": ColumnSpec("Float64", False, "Trait slot 2 std."),
        "trait_3_name": ColumnSpec("string", False, "Trait slot 3 name."),
        "trait_3_mean_1_5": ColumnSpec("Float64", False, "Trait slot 3 mean."),
        "trait_3_std_1_5": ColumnSpec("Float64", False, "Trait slot 3 std."),
        "trait_4_name": ColumnSpec("string", False, "Trait slot 4 name."),
        "trait_4_mean_1_5": ColumnSpec("Float64", False, "Trait slot 4 mean."),
        "trait_4_std_1_5": ColumnSpec("Float64", False, "Trait slot 4 std."),
        "trait_5_name": ColumnSpec("string", False, "Trait slot 5 name."),
        "trait_5_mean_1_5": ColumnSpec("Float64", False, "Trait slot 5 mean."),
        "trait_5_std_1_5": ColumnSpec("Float64", False, "Trait slot 5 std."),
        "consensus_role_projection": ColumnSpec("string", False, "Consensus role."),
        "strengths_summary": ColumnSpec("string", False, "Consensus strengths."),
        "concerns_summary": ColumnSpec("string", False, "Consensus concerns."),
        "evidence_summary": ColumnSpec("string", False, "Consensus evidence."),
        "early_field_summary": ColumnSpec("string", False, "Consensus early field path."),
        "early_blockers_summary": ColumnSpec("string", False, "Consensus blockers."),
        "disagreement_level": ColumnSpec("string", False, "Low/medium/high."),
        "scout_interpretation_flag": ColumnSpec("string", False, "Dashboard label."),
    },
    "final_board": {
        "player_id": ColumnSpec("string", True, "Canonical player key."),
        "board_run_id": ColumnSpec("string", True, "Board publication run id."),
        "board_version": ColumnSpec("string", True, "Board scoring version."),
        "draft_cycle": ColumnSpec("Int64", True, "Draft class year."),
        "model_run_id": ColumnSpec("string", True, "Analytical run used."),
        "aggregation_run_id": ColumnSpec("string", False, "Scout aggregation run used."),
        "created_at": ColumnSpec("datetime64[ns]", True, "Publication timestamp."),
        "base_score": ColumnSpec("Float64", True, "Analytical base score."),
        "scout_adjustment": ColumnSpec("Float64", True, "Scout score adjustment."),
        "final_score": ColumnSpec("Float64", True, "Published board score."),
        "base_rank": ColumnSpec("Int64", True, "Analytical ranking."),
        "final_rank": ColumnSpec("Int64", True, "Published ranking."),
        "rank_delta_from_scouting": ColumnSpec("Int64", True, "Rank change from scouting."),
        "score_delta_from_scouting": ColumnSpec("Float64", True, "Score change from scouting."),
        "has_scout_reports": ColumnSpec("boolean", True, "Coverage flag."),
        "scout_report_count": ColumnSpec("Int64", True, "Scout report count."),
        "unique_scout_count": ColumnSpec("Int64", True, "Distinct scout count."),
        "coverage_status": ColumnSpec("string", True, "Coverage enum."),
        "reliability_factor": ColumnSpec("Float64", False, "Reliability factor."),
        "model_uncertainty": ColumnSpec("Float64", False, "Analytical uncertainty."),
        "player_name": ColumnSpec("string", True, "Frozen player name."),
        "position": ColumnSpec("string", True, "Frozen position."),
        "position_group": ColumnSpec("string", False, "Frozen position group."),
        "school": ColumnSpec("string", True, "Frozen school."),
    },
    "board_output_row": {
        "player_id": ColumnSpec("string", True, "Canonical player key."),
        "board_run_id": ColumnSpec("string", True, "Board publication run id."),
        "board_version": ColumnSpec("string", True, "Board scoring version."),
        "draft_cycle": ColumnSpec("Int64", True, "Draft class year."),
        "model_run_id": ColumnSpec("string", True, "Analytical run used."),
        "aggregation_run_id": ColumnSpec("string", False, "Scout aggregation run used."),
        "created_at": ColumnSpec("datetime64[ns]", True, "Publication timestamp."),
        "base_score": ColumnSpec("Float64", True, "Analytical base score."),
        "scout_adjustment": ColumnSpec("Float64", True, "Scout score adjustment."),
        "final_score": ColumnSpec("Float64", True, "Published board score."),
        "base_rank": ColumnSpec("Int64", True, "Analytical ranking."),
        "final_rank": ColumnSpec("Int64", True, "Published ranking."),
        "rank_delta_from_scouting": ColumnSpec("Int64", True, "Rank change from scouting."),
        "score_delta_from_scouting": ColumnSpec("Float64", True, "Score change from scouting."),
        "has_scout_reports": ColumnSpec("boolean", True, "Coverage flag."),
        "scout_report_count": ColumnSpec("Int64", True, "Scout report count."),
        "unique_scout_count": ColumnSpec("Int64", True, "Distinct scout count."),
        "coverage_status": ColumnSpec("string", True, "Coverage enum."),
        "reliability_factor": ColumnSpec("Float64", False, "Reliability factor."),
        "model_uncertainty": ColumnSpec("Float64", False, "Analytical uncertainty."),
        "player_name": ColumnSpec("string", True, "Frozen player name."),
        "position": ColumnSpec("string", True, "Frozen position."),
        "position_group": ColumnSpec("string", False, "Frozen position group."),
        "school": ColumnSpec("string", True, "Frozen school."),
        "board_tier": ColumnSpec("string", True, "Presentation tier derived from final_rank."),
        "position_rank": ColumnSpec("Int64", True, "Rank within exact position."),
    },
    "enriched_board_row": {
        "player_id": ColumnSpec("string", True, "Canonical player key."),
        "board_run_id": ColumnSpec("string", True, "Board publication run id."),
        "board_version": ColumnSpec("string", True, "Board scoring version."),
        "draft_cycle": ColumnSpec("Int64", True, "Draft class year."),
        "model_run_id": ColumnSpec("string", True, "Analytical run used."),
        "aggregation_run_id": ColumnSpec("string", False, "Scout aggregation run used."),
        "created_at": ColumnSpec("datetime64[ns]", True, "Publication timestamp."),
        "base_score": ColumnSpec("Float64", True, "Analytical base score."),
        "scout_adjustment": ColumnSpec("Float64", True, "Scout score adjustment."),
        "final_score": ColumnSpec("Float64", True, "Published board score."),
        "base_rank": ColumnSpec("Int64", True, "Analytical ranking."),
        "final_rank": ColumnSpec("Int64", True, "Published ranking."),
        "rank_delta_from_scouting": ColumnSpec("Int64", True, "Rank change from scouting."),
        "score_delta_from_scouting": ColumnSpec("Float64", True, "Score change from scouting."),
        "has_scout_reports": ColumnSpec("boolean", True, "Coverage flag."),
        "scout_report_count": ColumnSpec("Int64", True, "Scout report count."),
        "unique_scout_count": ColumnSpec("Int64", True, "Distinct scout count."),
        "coverage_status": ColumnSpec("string", True, "Coverage enum."),
        "reliability_factor": ColumnSpec("Float64", False, "Reliability factor."),
        "model_uncertainty": ColumnSpec("Float64", False, "Analytical uncertainty."),
        "player_name": ColumnSpec("string", True, "Frozen player name."),
        "position": ColumnSpec("string", True, "Frozen position."),
        "position_group": ColumnSpec("string", False, "Frozen position group."),
        "school": ColumnSpec("string", True, "Frozen school."),
        "board_tier": ColumnSpec("string", True, "Presentation tier derived from final_rank."),
        "position_rank": ColumnSpec("Int64", True, "Rank within exact position."),
        "explanation_summary": ColumnSpec("string", True, "Deterministic board explanation."),
        "role_projection_summary": ColumnSpec("string", False, "Role projection summary."),
        "strengths_summary": ColumnSpec("string", False, "Strengths summary."),
        "concerns_summary": ColumnSpec("string", False, "Concerns summary."),
        "evidence_summary": ColumnSpec("string", False, "Evidence summary."),
        "scout_disagreement_level": ColumnSpec("string", False, "Scout disagreement level."),
        "disagreement_summary": ColumnSpec("string", False, "Deterministic disagreement explanation."),
        "evaluation_caveat": ColumnSpec("string", False, "Coverage/confidence caveat."),
        "riser_faller_label": ColumnSpec("string", True, "Movement label from rank delta."),
        "riser_faller_reason": ColumnSpec("string", True, "Deterministic movement explanation."),
        "scout_interpretation_flag": ColumnSpec("string", False, "Scout interpretation label."),
    },
    "player_explanation_card": {
        "player_id": ColumnSpec("string", True, "Canonical player key."),
        "board_run_id": ColumnSpec("string", True, "Board publication run id."),
        "board_version": ColumnSpec("string", True, "Board scoring version."),
        "draft_cycle": ColumnSpec("Int64", True, "Draft class year."),
        "model_run_id": ColumnSpec("string", True, "Analytical run used."),
        "aggregation_run_id": ColumnSpec("string", False, "Scout aggregation run used."),
        "created_at": ColumnSpec("datetime64[ns]", True, "Publication timestamp."),
        "base_score": ColumnSpec("Float64", True, "Analytical base score."),
        "scout_adjustment": ColumnSpec("Float64", True, "Scout score adjustment."),
        "final_score": ColumnSpec("Float64", True, "Published board score."),
        "base_rank": ColumnSpec("Int64", True, "Analytical ranking."),
        "final_rank": ColumnSpec("Int64", True, "Published ranking."),
        "rank_delta_from_scouting": ColumnSpec("Int64", True, "Rank change from scouting."),
        "score_delta_from_scouting": ColumnSpec("Float64", True, "Score change from scouting."),
        "has_scout_reports": ColumnSpec("boolean", True, "Coverage flag."),
        "scout_report_count": ColumnSpec("Int64", True, "Scout report count."),
        "unique_scout_count": ColumnSpec("Int64", True, "Distinct scout count."),
        "coverage_status": ColumnSpec("string", True, "Coverage enum."),
        "reliability_factor": ColumnSpec("Float64", False, "Reliability factor."),
        "model_uncertainty": ColumnSpec("Float64", False, "Analytical uncertainty."),
        "player_name": ColumnSpec("string", True, "Frozen player name."),
        "position": ColumnSpec("string", True, "Frozen position."),
        "position_group": ColumnSpec("string", False, "Frozen position group."),
        "school": ColumnSpec("string", True, "Frozen school."),
        "board_tier": ColumnSpec("string", True, "Presentation tier derived from final_rank."),
        "position_rank": ColumnSpec("Int64", True, "Rank within exact position."),
        "explanation_summary": ColumnSpec("string", True, "Deterministic board explanation."),
        "role_projection_summary": ColumnSpec("string", False, "Role projection summary."),
        "strengths_summary": ColumnSpec("string", False, "Strengths summary."),
        "concerns_summary": ColumnSpec("string", False, "Concerns summary."),
        "evidence_summary": ColumnSpec("string", False, "Evidence summary."),
        "scout_disagreement_level": ColumnSpec("string", False, "Scout disagreement level."),
        "disagreement_summary": ColumnSpec("string", False, "Deterministic disagreement explanation."),
        "evaluation_caveat": ColumnSpec("string", False, "Coverage/confidence caveat."),
        "riser_faller_label": ColumnSpec("string", True, "Movement label from rank delta."),
        "riser_faller_reason": ColumnSpec("string", True, "Deterministic movement explanation."),
        "scout_interpretation_flag": ColumnSpec("string", False, "Scout interpretation label."),
        "trait_consensus_summary": ColumnSpec("string", False, "Trait-based card summary."),
        "top_trait_1_name": ColumnSpec("string", False, "Top trait name."),
        "top_trait_1_mean_1_5": ColumnSpec("Float64", False, "Top trait mean."),
        "top_trait_2_name": ColumnSpec("string", False, "Second trait name."),
        "top_trait_2_mean_1_5": ColumnSpec("Float64", False, "Second trait mean."),
        "most_volatile_trait_name": ColumnSpec("string", False, "Most variable trait."),
        "most_volatile_trait_std_1_5": ColumnSpec("Float64", False, "Most variable trait std."),
        "supporting_strengths_note": ColumnSpec("string", False, "Conservative raw strengths note."),
        "supporting_concerns_note": ColumnSpec("string", False, "Conservative raw concerns note."),
        "supporting_evidence_note": ColumnSpec("string", False, "Conservative raw evidence note."),
    },
}


ENUM_RULES = {
    ("players", "position"): POSITION_VALUES,
    ("players", "position_group"): POSITION_GROUP_VALUES,
    ("players", "academic_class"): ACADEMIC_CLASS_VALUES,
    ("position_trait_map", "position"): POSITION_VALUES,
    ("scout_reports", "position"): POSITION_VALUES,
    ("aggregated_scouts", "position"): POSITION_VALUES,
    ("aggregated_scouts", "coverage_status"): COVERAGE_STATUS_VALUES,
    ("aggregated_scouts", "disagreement_level"): DISAGREEMENT_LEVEL_VALUES,
    ("aggregated_scouts", "scout_interpretation_flag"): SCOUT_INTERPRETATION_FLAG_VALUES,
    ("final_board", "position"): POSITION_VALUES,
    ("final_board", "position_group"): POSITION_GROUP_VALUES,
    ("final_board", "coverage_status"): COVERAGE_STATUS_VALUES,
    ("board_output_row", "position"): POSITION_VALUES,
    ("board_output_row", "position_group"): POSITION_GROUP_VALUES,
    ("board_output_row", "coverage_status"): COVERAGE_STATUS_VALUES,
    ("board_output_row", "board_tier"): BOARD_TIER_VALUES,
    ("enriched_board_row", "position"): POSITION_VALUES,
    ("enriched_board_row", "position_group"): POSITION_GROUP_VALUES,
    ("enriched_board_row", "coverage_status"): COVERAGE_STATUS_VALUES,
    ("enriched_board_row", "board_tier"): BOARD_TIER_VALUES,
    ("enriched_board_row", "scout_disagreement_level"): DISAGREEMENT_LEVEL_VALUES,
    ("enriched_board_row", "riser_faller_label"): RISER_FALLER_LABEL_VALUES,
    ("enriched_board_row", "scout_interpretation_flag"): SCOUT_INTERPRETATION_FLAG_VALUES,
    ("player_explanation_card", "position"): POSITION_VALUES,
    ("player_explanation_card", "position_group"): POSITION_GROUP_VALUES,
    ("player_explanation_card", "coverage_status"): COVERAGE_STATUS_VALUES,
    ("player_explanation_card", "board_tier"): BOARD_TIER_VALUES,
    ("player_explanation_card", "scout_disagreement_level"): DISAGREEMENT_LEVEL_VALUES,
    ("player_explanation_card", "riser_faller_label"): RISER_FALLER_LABEL_VALUES,
    ("player_explanation_card", "scout_interpretation_flag"): SCOUT_INTERPRETATION_FLAG_VALUES,
}

NUMERIC_RANGE_RULES = {
    ("scout_reports", "overall_grade_1_7"): (1.0, 7.0),
    ("scout_reports", "confidence_1_3"): (1, 3),
    ("scout_reports", "missing_trait_count"): (0, 5),
    ("scout_reports", "trait_1_grade_1_5"): (1.0, 5.0),
    ("scout_reports", "trait_2_grade_1_5"): (1.0, 5.0),
    ("scout_reports", "trait_3_grade_1_5"): (1.0, 5.0),
    ("scout_reports", "trait_4_grade_1_5"): (1.0, 5.0),
    ("scout_reports", "trait_5_grade_1_5"): (1.0, 5.0),
    ("position_trait_map", "trait_slot"): (1, 5),
    ("analytical_scores", "base_rank"): (1, None),
    ("analytical_scores", "missing_feature_count"): (0, None),
    ("aggregated_scouts", "scout_report_count"): (0, None),
    ("aggregated_scouts", "unique_scout_count"): (0, None),
    ("aggregated_scouts", "avg_confidence_1_3"): (1.0, 3.0),
    ("aggregated_scouts", "reliability_factor"): (0.0, 1.0),
    ("aggregated_scouts", "scout_overall_grade_mean_1_7"): (1.0, 7.0),
    ("aggregated_scouts", "trait_1_mean_1_5"): (1.0, 5.0),
    ("aggregated_scouts", "trait_2_mean_1_5"): (1.0, 5.0),
    ("aggregated_scouts", "trait_3_mean_1_5"): (1.0, 5.0),
    ("aggregated_scouts", "trait_4_mean_1_5"): (1.0, 5.0),
    ("aggregated_scouts", "trait_5_mean_1_5"): (1.0, 5.0),
    ("final_board", "base_rank"): (1, None),
    ("final_board", "final_rank"): (1, None),
    ("final_board", "scout_report_count"): (0, None),
    ("final_board", "unique_scout_count"): (0, None),
    ("final_board", "reliability_factor"): (0.0, 1.0),
    ("final_board", "scout_adjustment"): (-4.0, 4.0),
    ("final_board", "score_delta_from_scouting"): (-4.0, 4.0),
    ("board_output_row", "base_rank"): (1, None),
    ("board_output_row", "final_rank"): (1, None),
    ("board_output_row", "scout_report_count"): (0, None),
    ("board_output_row", "unique_scout_count"): (0, None),
    ("board_output_row", "reliability_factor"): (0.0, 1.0),
    ("board_output_row", "scout_adjustment"): (-4.0, 4.0),
    ("board_output_row", "score_delta_from_scouting"): (-4.0, 4.0),
    ("board_output_row", "position_rank"): (1, None),
    ("enriched_board_row", "base_rank"): (1, None),
    ("enriched_board_row", "final_rank"): (1, None),
    ("enriched_board_row", "scout_report_count"): (0, None),
    ("enriched_board_row", "unique_scout_count"): (0, None),
    ("enriched_board_row", "reliability_factor"): (0.0, 1.0),
    ("enriched_board_row", "scout_adjustment"): (-4.0, 4.0),
    ("enriched_board_row", "score_delta_from_scouting"): (-4.0, 4.0),
    ("enriched_board_row", "position_rank"): (1, None),
    ("player_explanation_card", "base_rank"): (1, None),
    ("player_explanation_card", "final_rank"): (1, None),
    ("player_explanation_card", "scout_report_count"): (0, None),
    ("player_explanation_card", "unique_scout_count"): (0, None),
    ("player_explanation_card", "reliability_factor"): (0.0, 1.0),
    ("player_explanation_card", "scout_adjustment"): (-4.0, 4.0),
    ("player_explanation_card", "score_delta_from_scouting"): (-4.0, 4.0),
    ("player_explanation_card", "position_rank"): (1, None),
    ("player_explanation_card", "top_trait_1_mean_1_5"): (1.0, 5.0),
    ("player_explanation_card", "top_trait_2_mean_1_5"): (1.0, 5.0),
}


def _rows(table: Any) -> list[dict[str, Any]]:
    if hasattr(table, "to_dict"):
        try:
            return [dict(row) for row in table.to_dict(orient="records")]
        except TypeError:
            pass
    return [dict(row) for row in table]


def _is_missing(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, float) and math.isnan(value):
        return True
    if isinstance(value, str) and not value.strip():
        return True
    return False


def _columns(rows: list[dict[str, Any]]) -> set[str]:
    columns: set[str] = set()
    for row in rows:
        columns.update(row.keys())
    return columns


def required_columns(table_name: str) -> list[str]:
    return [name for name, spec in TABLE_SCHEMAS[table_name].items() if spec.required]


def expected_columns(table_name: str) -> list[str]:
    return list(TABLE_SCHEMAS[table_name].keys())


def _ascii_normalize(value: str) -> str:
    normalized = unicodedata.normalize("NFKD", value)
    return normalized.encode("ascii", "ignore").decode("ascii")


def _slugify_component(value: str) -> str:
    ascii_value = _ascii_normalize(value).lower()
    ascii_value = re.sub(r"[.'’,]", "", ascii_value)
    ascii_value = re.sub(r"[^a-z0-9]+", "_", ascii_value)
    return ascii_value.strip("_")


def normalize_player_name_slug(player_name: str) -> str:
    if not player_name or not str(player_name).strip():
        raise ValueError("player_name must be a non-empty string.")
    return _slugify_component(str(player_name))


def normalize_school_slug(school: str) -> str:
    if not school or not str(school).strip():
        raise ValueError("school must be a non-empty string.")
    return _slugify_component(str(school))


def _base_player_id(row: dict[str, Any]) -> str:
    position = row["position"]
    if position not in POSITION_VALUES:
        raise ValueError(f"position must be one of {POSITION_VALUES}.")
    return (
        f"{int(row['draft_cycle'])}_"
        f"{position.lower()}_"
        f"{normalize_player_name_slug(str(row['player_name']))}_"
        f"{normalize_school_slug(str(row['school']))}"
    )


def _source_slug_suffix(row: dict[str, Any]) -> str:
    return _slugify_component(str(row.get("source_player_slug") or ""))


def _collision_sort_key(row: dict[str, Any]) -> tuple[str, str, str, str]:
    return (
        _source_slug_suffix(row),
        normalize_player_name_slug(str(row["player_name"])),
        normalize_school_slug(str(row["school"])),
        str(row["position"]).lower(),
    )


def _candidate_player_ids(base_id: str, source_slug_suffix: str) -> list[str]:
    candidates = [base_id]
    if source_slug_suffix:
        candidates.append(f"{base_id}_{source_slug_suffix}")
    return candidates


def _resolve_player_id_collision(base_id: str, source_slug_suffix: str, used_ids: set[str]) -> str:
    for candidate in _candidate_player_ids(base_id, source_slug_suffix):
        if candidate not in used_ids:
            return candidate

    suffix = 2
    while f"{base_id}_{suffix}" in used_ids:
        suffix += 1
    return f"{base_id}_{suffix}"


def _assign_collision_ids(rows: list[dict[str, Any]]) -> list[str]:
    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        groups[_base_player_id(row)].append(row)

    expected: list[str | None] = [None] * len(rows)
    row_index_lookup = {id(row): index for index, row in enumerate(rows)}
    for base_id, group in groups.items():
        if len(group) == 1:
            expected[row_index_lookup[id(group[0])]] = base_id
            continue

        sorted_group = sorted(group, key=_collision_sort_key)
        if len({_collision_sort_key(row) for row in sorted_group}) != len(sorted_group):
            raise ValueError(
                f"Unresolvable player_id collision for base id '{base_id}'. "
                "Provide distinct source_player_slug values for colliding players."
            )

        used_ids: set[str] = set()
        for row in sorted_group:
            candidate = _resolve_player_id_collision(
                base_id=base_id,
                source_slug_suffix=_source_slug_suffix(row),
                used_ids=used_ids,
            )
            used_ids.add(candidate)
            expected[row_index_lookup[id(row)]] = candidate
    return [value for value in expected if value is not None]


def build_expected_player_ids(players: Any) -> list[str]:
    rows = _rows(players)
    return _assign_collision_ids(rows)


def generate_player_id(
    draft_cycle: int,
    position: str,
    player_name: str,
    school: str,
    existing_ids: Iterable[str] | None = None,
    source_player_slug: str | None = None,
) -> str:
    seed_row = {
        "draft_cycle": draft_cycle,
        "position": position,
        "player_name": player_name,
        "school": school,
    }
    existing = set(existing_ids or [])
    return _resolve_player_id_collision(
        base_id=_base_player_id(seed_row),
        source_slug_suffix=_slugify_component(source_player_slug or ""),
        used_ids=existing,
    )


def _validate_expected_columns(rows: list[dict[str, Any]], table_name: str, strict: bool = True) -> None:
    columns = _columns(rows)
    expected = set(expected_columns(table_name))
    missing = [column for column in required_columns(table_name) if column not in columns]
    if missing:
        raise ValueError(f"{table_name} is missing required columns: {missing}")
    extra = sorted(columns - expected)
    if strict and extra:
        raise ValueError(f"{table_name} contains unexpected columns: {extra}")


def _validate_dtype(value: Any, dtype: str) -> bool:
    if dtype == "string":
        return isinstance(value, str)
    if dtype == "Int64":
        return isinstance(value, int) and not isinstance(value, bool)
    if dtype == "Float64":
        return (isinstance(value, (int, float)) and not isinstance(value, bool))
    if dtype == "boolean":
        return isinstance(value, bool)
    if dtype == "datetime64[ns]":
        return isinstance(value, datetime)
    return True


def _validate_required_fields_and_dtypes(rows: list[dict[str, Any]], table_name: str) -> None:
    schema = TABLE_SCHEMAS[table_name]
    for row_index, row in enumerate(rows):
        for column, spec in schema.items():
            if column not in row:
                continue
            value = row[column]
            if spec.required and _is_missing(value):
                raise ValueError(f"{table_name}[{row_index}] required column '{column}' is null or blank.")
            if not _is_missing(value) and not _validate_dtype(value, spec.dtype):
                raise ValueError(
                    f"{table_name}[{row_index}] column '{column}' expected {spec.dtype}, "
                    f"got {type(value).__name__}."
                )


def validate_table_schema(table: Any, table_name: str, strict: bool = True) -> None:
    rows = _rows(table)
    _validate_expected_columns(rows, table_name, strict=strict)
    _validate_required_fields_and_dtypes(rows, table_name)


def validate_enum_values(table: Any, table_name: str) -> None:
    rows = _rows(table)
    for (rule_table, column), allowed in ENUM_RULES.items():
        if rule_table != table_name:
            continue
        invalid = sorted(
            {
                row[column]
                for row in rows
                if column in row and not _is_missing(row[column]) and row[column] not in allowed
            }
        )
        if invalid:
            raise ValueError(
                f"{table_name}.{column} contains invalid values {invalid}; allowed values are {allowed}"
            )


def _validate_numeric_ranges(table: Any, table_name: str) -> None:
    rows = _rows(table)
    for row_index, row in enumerate(rows):
        for (rule_table, column), bounds in NUMERIC_RANGE_RULES.items():
            if rule_table != table_name or column not in row or _is_missing(row[column]):
                continue
            minimum, maximum = bounds
            value = float(row[column])
            if minimum is not None and value < minimum:
                raise ValueError(
                    f"{table_name}[{row_index}] column '{column}' must be >= {minimum}, got {row[column]}."
                )
            if maximum is not None and value > maximum:
                raise ValueError(
                    f"{table_name}[{row_index}] column '{column}' must be <= {maximum}, got {row[column]}."
                )


def validate_players(table: Any) -> None:
    rows = _rows(table)
    validate_table_schema(rows, "players")
    validate_enum_values(rows, "players")
    ids = [row["player_id"] for row in rows]
    if len(ids) != len(set(ids)):
        raise ValueError("players.player_id must be unique.")
    expected_ids = build_expected_player_ids(rows)
    for row, expected in zip(rows, expected_ids, strict=True):
        if row["player_id"] != expected:
            raise ValueError(
                f"players.player_id '{row['player_id']}' does not match deterministic expected id '{expected}'."
            )


def validate_position_trait_map(table: Any) -> None:
    rows = _rows(table)
    validate_table_schema(rows, "position_trait_map")
    validate_enum_values(rows, "position_trait_map")
    _validate_numeric_ranges(rows, "position_trait_map")

    keys = [(row["position"], row["trait_slot"]) for row in rows]
    if len(keys) != len(set(keys)):
        raise ValueError("position_trait_map requires unique (position, trait_slot).")

    active_rows = [row for row in rows if row["is_active"]]
    active_positions = {row["position"] for row in active_rows}
    missing_positions = sorted(set(POSITION_VALUES) - active_positions)
    if missing_positions:
        raise ValueError(
            f"position_trait_map is missing active trait coverage for positions: {missing_positions}"
        )

    for position in POSITION_VALUES:
        position_rows = [row for row in active_rows if row["position"] == position]
        slots = sorted(int(row["trait_slot"]) for row in position_rows)
        if slots != list(TRAIT_SLOT_VALUES):
            raise ValueError(
                f"position_trait_map position '{position}' must have exactly active trait slots "
                f"{list(TRAIT_SLOT_VALUES)}, got {slots}."
            )
        trait_names = [row["trait_name"] for row in position_rows]
        if len(trait_names) != len(set(trait_names)):
            raise ValueError(f"position_trait_map position '{position}' has duplicate active trait_name values.")


def _active_trait_lookup(position_trait_map: Any) -> dict[tuple[str, int], str]:
    rows = _rows(position_trait_map)
    return {
        (row["position"], int(row["trait_slot"])): row["trait_name"]
        for row in rows
        if row["is_active"]
    }


def _validate_trait_slots_against_map(table: Any, position_trait_map: Any, table_name: str) -> None:
    rows = _rows(table)
    lookup = _active_trait_lookup(position_trait_map)
    for row_index, row in enumerate(rows):
        position = row.get("position")
        for slot in TRAIT_SLOT_VALUES:
            name_col = f"trait_{slot}_name"
            if name_col not in row or _is_missing(row[name_col]):
                continue
            expected_name = lookup.get((position, slot))
            if expected_name is None:
                raise ValueError(
                    f"{table_name}[{row_index}] contains active trait name for position '{position}' "
                    "that is not available in position_trait_map."
                )
            if row[name_col] != expected_name:
                raise ValueError(
                    f"{table_name}[{row_index}] {name_col} expected '{expected_name}' for position "
                    f"'{position}' and slot {slot}, got '{row[name_col]}'."
                )


def _validate_same_player_trait_name_consistency(rows: list[dict[str, Any]], table_name: str) -> None:
    by_player: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        by_player[row["player_id"]].append(row)

    for player_id, player_rows in by_player.items():
        for slot in TRAIT_SLOT_VALUES:
            names = sorted({row[f"trait_{slot}_name"] for row in player_rows if not _is_missing(row.get(f"trait_{slot}_name"))})
            if len(names) > 1:
                raise ValueError(
                    f"{table_name} contains inconsistent trait_{slot}_name values for player_id "
                    f"'{player_id}': {names}"
                )


def validate_scout_reports(table: Any, position_trait_map: Any) -> None:
    rows = _rows(table)
    validate_table_schema(rows, "scout_reports")
    validate_enum_values(rows, "scout_reports")
    _validate_numeric_ranges(rows, "scout_reports")

    ids = [row["report_id"] for row in rows]
    if len(ids) != len(set(ids)):
        raise ValueError("scout_reports.report_id must be unique.")

    for row_index, row in enumerate(rows):
        for slot in TRAIT_SLOT_VALUES:
            name_col = f"trait_{slot}_name"
            grade_col = f"trait_{slot}_grade_1_5"
            if _is_missing(row.get(name_col)) or _is_missing(row.get(grade_col)):
                raise ValueError(
                    f"scout_reports[{row_index}] must include all five trait name and grade slots."
                )

    _validate_same_player_trait_name_consistency(rows, "scout_reports")
    _validate_trait_slots_against_map(rows, position_trait_map, "scout_reports")


def validate_analytical_scores(table: Any) -> None:
    rows = _rows(table)
    validate_table_schema(rows, "analytical_scores")
    _validate_numeric_ranges(rows, "analytical_scores")
    keys = [(row["player_id"], row["model_run_id"]) for row in rows]
    if len(keys) != len(set(keys)):
        raise ValueError("analytical_scores requires unique (player_id, model_run_id).")


def validate_aggregated_scouts(table: Any, position_trait_map: Any) -> None:
    rows = _rows(table)
    validate_table_schema(rows, "aggregated_scouts")
    validate_enum_values(rows, "aggregated_scouts")
    _validate_numeric_ranges(rows, "aggregated_scouts")

    keys = [(row["player_id"], row["aggregation_run_id"]) for row in rows]
    if len(keys) != len(set(keys)):
        raise ValueError(
            "aggregated_scouts requires unique (player_id, aggregation_run_id)."
        )

    _validate_trait_slots_against_map(rows, position_trait_map, "aggregated_scouts")

    for row_index, row in enumerate(rows):
        if row["has_scout_reports"]:
            for slot in TRAIT_SLOT_VALUES:
                required_columns = (
                    f"trait_{slot}_name",
                    f"trait_{slot}_mean_1_5",
                    f"trait_{slot}_std_1_5",
                )
                for column in required_columns:
                    if _is_missing(row.get(column)):
                        raise ValueError(
                            f"aggregated_scouts[{row_index}] is scouted and must populate {column}."
                        )


def validate_aggregated_scouts_processed(table: Any) -> None:
    rows = _rows(table)
    validate_table_schema(rows, "aggregated_scouts")
    validate_enum_values(rows, "aggregated_scouts")
    _validate_numeric_ranges(rows, "aggregated_scouts")

    keys = [(row["player_id"], row["aggregation_run_id"]) for row in rows]
    if len(keys) != len(set(keys)):
        raise ValueError(
            "aggregated_scouts requires unique (player_id, aggregation_run_id)."
        )

    for row_index, row in enumerate(rows):
        has_reports = bool(row["has_scout_reports"])
        coverage_status = row["coverage_status"]
        scout_report_count = int(row["scout_report_count"])
        unique_scout_count = int(row["unique_scout_count"])
        reliability_factor = row["reliability_factor"]
        scout_adjustment = row.get("scout_adjustment")

        if unique_scout_count > scout_report_count:
            raise ValueError(
                f"aggregated_scouts[{row_index}] unique_scout_count cannot exceed scout_report_count."
            )

        if not has_reports:
            if coverage_status != "unscouted":
                raise ValueError(
                    f"aggregated_scouts[{row_index}] with has_scout_reports=False must use coverage_status='unscouted'."
                )
            if scout_report_count != 0:
                raise ValueError(
                    f"aggregated_scouts[{row_index}] with has_scout_reports=False must set scout_report_count=0."
                )
            if unique_scout_count != 0:
                raise ValueError(
                    f"aggregated_scouts[{row_index}] with has_scout_reports=False must set unique_scout_count=0."
                )
            if _is_missing(reliability_factor):
                raise ValueError(
                    f"aggregated_scouts[{row_index}] with has_scout_reports=False must populate reliability_factor."
                )
            if float(reliability_factor) != 0.0:
                raise ValueError(
                    f"aggregated_scouts[{row_index}] with has_scout_reports=False must set reliability_factor=0.0."
                )
            if scout_adjustment is not None:
                raise ValueError(
                    f"aggregated_scouts[{row_index}] with has_scout_reports=False must set scout_adjustment=None."
                )
        else:
            if coverage_status == "unscouted":
                raise ValueError(
                    f"aggregated_scouts[{row_index}] with has_scout_reports=True cannot use coverage_status='unscouted'."
                )
            if scout_report_count <= 0:
                raise ValueError(
                    f"aggregated_scouts[{row_index}] with has_scout_reports=True must have scout_report_count > 0."
                )
            if unique_scout_count <= 0:
                raise ValueError(
                    f"aggregated_scouts[{row_index}] with has_scout_reports=True must have unique_scout_count > 0."
                )
            if _is_missing(reliability_factor):
                raise ValueError(
                    f"aggregated_scouts[{row_index}] with has_scout_reports=True must populate reliability_factor."
                )
            if float(reliability_factor) <= 0.0:
                raise ValueError(
                    f"aggregated_scouts[{row_index}] with has_scout_reports=True must have reliability_factor > 0.0."
                )
            if _is_missing(scout_adjustment):
                raise ValueError(
                    f"aggregated_scouts[{row_index}] with has_scout_reports=True must populate scout_adjustment."
                )


def validate_final_board(table: Any) -> None:
    rows = _rows(table)
    validate_table_schema(rows, "final_board")
    validate_enum_values(rows, "final_board")
    _validate_numeric_ranges(rows, "final_board")
    keys = [(row["player_id"], row["board_run_id"]) for row in rows]
    if len(keys) != len(set(keys)):
        raise ValueError("final_board requires unique (player_id, board_run_id).")

    board_rows_by_run: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        board_rows_by_run[str(row["board_run_id"])].append(row)

    for board_run_id, board_rows in board_rows_by_run.items():
        aggregation_run_ids = {row["aggregation_run_id"] for row in board_rows}
        if len(aggregation_run_ids) > 1:
            raise ValueError(
                f"final_board board_run_id '{board_run_id}' must use a single aggregation_run_id state."
            )

        model_run_ids = {row["model_run_id"] for row in board_rows}
        if len(model_run_ids) > 1:
            raise ValueError(
                f"final_board board_run_id '{board_run_id}' must use a single model_run_id."
            )

        board_versions = {row["board_version"] for row in board_rows}
        if len(board_versions) > 1:
            raise ValueError(
                f"final_board board_run_id '{board_run_id}' must use a single board_version."
            )

        is_analytics_only_board = next(iter(aggregation_run_ids)) is None

        for row_index, row in enumerate(board_rows):
            final_score = float(row["final_score"])
            base_score = float(row["base_score"])
            scout_adjustment = float(row["scout_adjustment"])
            score_delta = float(row["score_delta_from_scouting"])
            expected_final = base_score + scout_adjustment
            if not math.isclose(final_score, expected_final, rel_tol=0.0, abs_tol=1e-9):
                raise ValueError(
                    f"final_board[{row_index}] final_score must equal base_score + scout_adjustment."
                )

            if not math.isclose(score_delta, scout_adjustment, rel_tol=0.0, abs_tol=1e-9):
                raise ValueError(
                    f"final_board[{row_index}] score_delta_from_scouting must equal scout_adjustment."
                )

            expected_rank_delta = int(row["base_rank"]) - int(row["final_rank"])
            if int(row["rank_delta_from_scouting"]) != expected_rank_delta:
                raise ValueError(
                    f"final_board[{row_index}] rank_delta_from_scouting must equal base_rank - final_rank."
                )

            has_reports = bool(row["has_scout_reports"])
            coverage_status = row["coverage_status"]
            scout_report_count = int(row["scout_report_count"])
            unique_scout_count = int(row["unique_scout_count"])
            reliability_factor = row["reliability_factor"]
            aggregation_run_id = row["aggregation_run_id"]

            if unique_scout_count > scout_report_count:
                raise ValueError(
                    f"final_board[{row_index}] unique_scout_count cannot exceed scout_report_count."
                )

            if is_analytics_only_board:
                if aggregation_run_id is not None:
                    raise ValueError(
                        f"final_board[{row_index}] analytics-only boards must set aggregation_run_id=None."
                    )
                if has_reports:
                    raise ValueError(
                        f"final_board[{row_index}] analytics-only boards cannot mark has_scout_reports=True."
                    )
                if coverage_status != "unscouted":
                    raise ValueError(
                        f"final_board[{row_index}] analytics-only boards must use coverage_status='unscouted'."
                    )
                if scout_report_count != 0 or unique_scout_count != 0:
                    raise ValueError(
                        f"final_board[{row_index}] analytics-only boards must use zero scout counts."
                    )
                if _is_missing(reliability_factor):
                    raise ValueError(
                        f"final_board[{row_index}] analytics-only boards must populate reliability_factor."
                    )
                if float(reliability_factor) != 0.0:
                    raise ValueError(
                        f"final_board[{row_index}] analytics-only boards must set reliability_factor=0.0."
                    )
            elif has_reports:
                if aggregation_run_id is None:
                    raise ValueError(
                        f"final_board[{row_index}] scout-enabled rows with has_scout_reports=True require aggregation_run_id."
                    )
                if coverage_status == "unscouted":
                    raise ValueError(
                        f"final_board[{row_index}] scout-enabled rows with has_scout_reports=True cannot use coverage_status='unscouted'."
                    )
                if scout_report_count <= 0 or unique_scout_count <= 0:
                    raise ValueError(
                        f"final_board[{row_index}] scout-enabled rows with has_scout_reports=True must have positive scout counts."
                    )
                if _is_missing(reliability_factor):
                    raise ValueError(
                        f"final_board[{row_index}] scout-enabled rows with has_scout_reports=True must populate reliability_factor."
                    )
                if float(reliability_factor) <= 0.0:
                    raise ValueError(
                        f"final_board[{row_index}] scout-enabled rows with has_scout_reports=True must have reliability_factor > 0.0."
                    )
            else:
                if aggregation_run_id is None:
                    raise ValueError(
                        f"final_board[{row_index}] scout-enabled unscouted rows require aggregation_run_id."
                    )
                if coverage_status != "unscouted":
                    raise ValueError(
                        f"final_board[{row_index}] scout-enabled unscouted rows must use coverage_status='unscouted'."
                    )
                if scout_report_count != 0 or unique_scout_count != 0:
                    raise ValueError(
                        f"final_board[{row_index}] scout-enabled unscouted rows must use zero scout counts."
                    )
                if _is_missing(reliability_factor):
                    raise ValueError(
                        f"final_board[{row_index}] scout-enabled unscouted rows must populate reliability_factor."
                    )
                if float(reliability_factor) != 0.0:
                    raise ValueError(
                        f"final_board[{row_index}] scout-enabled unscouted rows must set reliability_factor=0.0."
                    )


def board_tier_for_final_rank(final_rank: int) -> str:
    for label, maximum_rank in BOARD_TIER_RULES:
        if maximum_rank is None or final_rank <= maximum_rank:
            return label
    raise ValueError(f"Unable to determine board_tier for final_rank={final_rank}.")


def expected_position_ranks(rows: Any) -> list[int]:
    normalized_rows = _rows(rows)
    counts_by_position: dict[str, int] = defaultdict(int)
    expected_ranks: list[int] = []
    for row in normalized_rows:
        position = str(row["position"])
        counts_by_position[position] += 1
        expected_ranks.append(counts_by_position[position])
    return expected_ranks


def validate_board_output_source_rows(table: Any) -> None:
    rows = _rows(table)
    validate_final_board(rows)

    previous_rank = None
    for row in rows:
        final_rank = int(row["final_rank"])
        if previous_rank is not None and final_rank <= previous_rank:
            raise ValueError("final_board must already be strictly ordered by final_rank ascending.")
        previous_rank = final_rank


def validate_top_n_request(n: Any) -> None:
    if isinstance(n, bool) or not isinstance(n, int) or n <= 0:
        raise ValueError("n must be a positive integer.")


def validate_board_output_rows(table: Any) -> None:
    rows = _rows(table)
    validate_table_schema(rows, "board_output_row")
    validate_enum_values(rows, "board_output_row")
    _validate_numeric_ranges(rows, "board_output_row")

    keys = [(row["board_run_id"], row["final_rank"]) for row in rows]
    if len(keys) != len(set(keys)):
        raise ValueError("board_output_row requires unique (board_run_id, final_rank).")

    previous_final_rank = None
    expected_ranks = expected_position_ranks(rows)
    max_rank_by_position: dict[str, int] = defaultdict(int)
    counts_by_position: dict[str, int] = defaultdict(int)
    for row_index, (row, expected_position_rank) in enumerate(zip(rows, expected_ranks, strict=True)):
        final_rank = int(row["final_rank"])
        if previous_final_rank is not None and final_rank <= previous_final_rank:
            raise ValueError("board_output_row must be strictly ordered by final_rank ascending.")
        previous_final_rank = final_rank

        expected_tier = board_tier_for_final_rank(final_rank)
        if row["board_tier"] != expected_tier:
            raise ValueError(
                f"board_output_row[{row_index}] board_tier must be '{expected_tier}' for final_rank={final_rank}."
            )

        position = str(row["position"])
        counts_by_position[position] += 1
        position_rank = int(row["position_rank"])
        if position_rank != expected_position_rank:
            raise ValueError(
                f"board_output_row[{row_index}] position_rank must be contiguous within position '{position}'."
            )
        max_rank_by_position[position] = max(max_rank_by_position[position], position_rank)

    for position, count in counts_by_position.items():
        if max_rank_by_position[position] != count:
            raise ValueError(
                f"board_output_row position '{position}' must have max position_rank equal to its row count."
            )

    final_board_projection = [
        {column: row[column] for column in expected_columns("final_board")}
        for row in rows
    ]
    validate_final_board(final_board_projection)


def validate_position_sliced_output(position_slices: dict[str, Any], full_rows: Any) -> None:
    canonical_rows = _rows(full_rows)
    validate_board_output_rows(canonical_rows)

    if not isinstance(position_slices, dict):
        raise ValueError("position_sliced_output must be a dict keyed by exact position.")

    slice_keys = set(position_slices.keys())
    expected_keys = {str(row["position"]) for row in canonical_rows}
    if slice_keys != expected_keys:
        raise ValueError(
            f"position_sliced_output keys must exactly match canonical positions: {sorted(expected_keys)}."
        )

    full_keys = [
        (str(row["board_run_id"]), str(row["player_id"]), int(row["final_rank"]))
        for row in canonical_rows
    ]
    partition_keys: list[tuple[str, str, int]] = []
    rows_by_position: dict[str, list[dict[str, Any]]] = {}
    for position, slice_rows in position_slices.items():
        rows = _rows(slice_rows)
        validate_table_schema(rows, "board_output_row")
        validate_enum_values(rows, "board_output_row")
        _validate_numeric_ranges(rows, "board_output_row")
        for row in rows:
            if row["position"] != position:
                raise ValueError(
                    f"position_sliced_output row position '{row['position']}' does not match slice key '{position}'."
                )
        partition_keys.extend(
            (str(row["board_run_id"]), str(row["player_id"]), int(row["final_rank"]))
            for row in rows
        )
        rows_by_position[position] = rows

    if len(partition_keys) != len(set(partition_keys)):
        raise ValueError("position_sliced_output cannot contain duplicate canonical rows across slices.")
    if set(partition_keys) != set(full_keys):
        raise ValueError("position_sliced_output must partition the canonical board output without loss or duplication.")

    for position, rows in rows_by_position.items():
        validate_board_output_rows(rows)
        expected_order = [
            key
            for key, row in zip(full_keys, canonical_rows, strict=True)
            if row["position"] == position
        ]
        actual_order = [
            (str(row["board_run_id"]), str(row["player_id"]), int(row["final_rank"]))
            for row in rows
        ]
        if actual_order != expected_order:
            raise ValueError(
                f"position_sliced_output slice '{position}' must preserve canonical row order."
            )


def validate_enriched_board_rows(table: Any) -> None:
    rows = _rows(table)
    validate_table_schema(rows, "enriched_board_row")
    validate_enum_values(rows, "enriched_board_row")
    _validate_numeric_ranges(rows, "enriched_board_row")

    keys = [(row["board_run_id"], row["final_rank"]) for row in rows]
    if len(keys) != len(set(keys)):
        raise ValueError("enriched_board_row requires unique (board_run_id, final_rank).")

    board_projection = [
        {column: row[column] for column in expected_columns("board_output_row")}
        for row in rows
    ]
    validate_board_output_rows(board_projection)

    previous_final_rank = None
    for row_index, row in enumerate(rows):
        final_rank = int(row["final_rank"])
        if previous_final_rank is not None and final_rank <= previous_final_rank:
            raise ValueError("enriched_board_row must be strictly ordered by final_rank ascending.")
        previous_final_rank = final_rank

        rank_delta = int(row["rank_delta_from_scouting"])
        label = str(row["riser_faller_label"])
        if label == "riser" and rank_delta <= 0:
            raise ValueError(
                f"enriched_board_row[{row_index}] riser_faller_label='riser' requires rank_delta_from_scouting > 0."
            )
        if label == "faller" and rank_delta >= 0:
            raise ValueError(
                f"enriched_board_row[{row_index}] riser_faller_label='faller' requires rank_delta_from_scouting < 0."
            )
        if label == "steady" and rank_delta != 0:
            raise ValueError(
                f"enriched_board_row[{row_index}] riser_faller_label='steady' requires rank_delta_from_scouting = 0."
            )

        has_scout_reports = bool(row["has_scout_reports"])
        scout_only_columns = (
            "role_projection_summary",
            "strengths_summary",
            "concerns_summary",
            "evidence_summary",
            "scout_disagreement_level",
            "disagreement_summary",
            "scout_interpretation_flag",
        )
        if not has_scout_reports:
            for column in scout_only_columns:
                if not _is_missing(row.get(column)):
                    raise ValueError(
                        f"enriched_board_row[{row_index}] unscouted rows must set {column}=None."
                    )
            if _is_missing(row.get("evaluation_caveat")):
                raise ValueError(
                    f"enriched_board_row[{row_index}] unscouted rows must populate evaluation_caveat."
                )


def validate_player_explanation_cards(table: Any) -> None:
    rows = _rows(table)
    validate_table_schema(rows, "player_explanation_card")
    validate_enum_values(rows, "player_explanation_card")
    _validate_numeric_ranges(rows, "player_explanation_card")

    keys = [(row["board_run_id"], row["final_rank"]) for row in rows]
    if len(keys) != len(set(keys)):
        raise ValueError("player_explanation_card requires unique (board_run_id, final_rank).")

    enriched_projection = [
        {column: row[column] for column in expected_columns("enriched_board_row")}
        for row in rows
    ]
    validate_enriched_board_rows(enriched_projection)

    previous_final_rank = None
    for row_index, row in enumerate(rows):
        final_rank = int(row["final_rank"])
        if previous_final_rank is not None and final_rank <= previous_final_rank:
            raise ValueError("player_explanation_card must be strictly ordered by final_rank ascending.")
        previous_final_rank = final_rank

        paired_columns = (
            ("top_trait_1_name", "top_trait_1_mean_1_5"),
            ("top_trait_2_name", "top_trait_2_mean_1_5"),
            ("most_volatile_trait_name", "most_volatile_trait_std_1_5"),
        )
        for name_column, value_column in paired_columns:
            name_missing = _is_missing(row.get(name_column))
            value_missing = _is_missing(row.get(value_column))
            if name_missing != value_missing:
                raise ValueError(
                    f"player_explanation_card[{row_index}] must populate {name_column} and {value_column} together."
                )

        if not bool(row["has_scout_reports"]):
            card_only_columns = (
                "trait_consensus_summary",
                "top_trait_1_name",
                "top_trait_1_mean_1_5",
                "top_trait_2_name",
                "top_trait_2_mean_1_5",
                "most_volatile_trait_name",
                "most_volatile_trait_std_1_5",
                "supporting_strengths_note",
                "supporting_concerns_note",
                "supporting_evidence_note",
            )
            for column in card_only_columns:
                if not _is_missing(row.get(column)):
                    raise ValueError(
                        f"player_explanation_card[{row_index}] unscouted rows must set {column}=None."
                    )


def _validate_downstream_player_ids(
    rows: list[dict[str, Any]],
    table_name: str,
    players_by_id: dict[str, dict[str, Any]],
) -> None:
    for row_index, row in enumerate(rows):
        player = players_by_id.get(row["player_id"])
        if player is None:
            raise ValueError(f"{table_name}[{row_index}] references unknown player_id '{row['player_id']}'.")

        if "draft_cycle" in row and row["draft_cycle"] != player["draft_cycle"]:
            raise ValueError(
                f"{table_name}[{row_index}] draft_cycle '{row['draft_cycle']}' does not match "
                f"players draft_cycle '{player['draft_cycle']}' for player_id '{row['player_id']}'."
            )
        if "position" in row and row["position"] != player["position"]:
            raise ValueError(
                f"{table_name}[{row_index}] position '{row['position']}' does not match "
                f"players position '{player['position']}' for player_id '{row['player_id']}'."
            )
        if "school" in row and row["school"] != player["school"]:
            raise ValueError(
                f"{table_name}[{row_index}] school '{row['school']}' does not match "
                f"players school '{player['school']}' for player_id '{row['player_id']}'."
            )
        if "position_group" in row and not _is_missing(row["position_group"]):
            if row["position_group"] != player["position_group"]:
                raise ValueError(
                    f"{table_name}[{row_index}] position_group '{row['position_group']}' does not match "
                    f"players position_group '{player['position_group']}' for player_id '{row['player_id']}'."
                )


def validate_dataset(
    players: Any,
    position_trait_map: Any,
    analytical_scores: Any | None = None,
    scout_reports: Any | None = None,
    aggregated_scouts: Any | None = None,
    final_board: Any | None = None,
) -> None:
    players_rows = _rows(players)
    validate_players(players_rows)
    validate_position_trait_map(position_trait_map)
    players_by_id = {row["player_id"]: row for row in players_rows}

    if analytical_scores is not None:
        analytical_rows = _rows(analytical_scores)
        validate_analytical_scores(analytical_rows)
        _validate_downstream_player_ids(analytical_rows, "analytical_scores", players_by_id)

    if scout_reports is not None:
        scout_rows = _rows(scout_reports)
        validate_scout_reports(scout_rows, position_trait_map)
        _validate_downstream_player_ids(scout_rows, "scout_reports", players_by_id)

    if aggregated_scouts is not None:
        aggregated_rows = _rows(aggregated_scouts)
        validate_aggregated_scouts(aggregated_rows, position_trait_map)
        _validate_downstream_player_ids(aggregated_rows, "aggregated_scouts", players_by_id)

    if final_board is not None:
        final_rows = _rows(final_board)
        validate_final_board(final_rows)
        _validate_downstream_player_ids(final_rows, "final_board", players_by_id)


def utc_now_naive() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None, microsecond=0)
