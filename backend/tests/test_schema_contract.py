from __future__ import annotations

import pytest

from backend.app.schema_contract import (
    POSITION_VALUES,
    build_expected_player_ids,
    generate_player_id,
    validate_aggregated_scouts,
    validate_aggregated_scouts_processed,
    validate_analytical_scores,
    validate_dataset,
    validate_final_board,
    validate_players,
    validate_position_trait_map,
    validate_scout_reports,
    utc_now_naive,
)


def make_position_trait_map() -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    for position in POSITION_VALUES:
        for idx in range(1, 6):
            rows.append(
                {
                    "position": position,
                    "trait_slot": idx,
                    "trait_name": f"{position.lower()}_trait_{idx}",
                    "trait_label": f"{position} Trait {idx}",
                    "is_active": True,
                    "created_at": utc_now_naive(),
                    "updated_at": utc_now_naive(),
                }
            )
    return rows


def make_players() -> list[dict[str, object]]:
    return [
        {
            "player_id": "2026_edge_abdul_carter_penn_state",
            "draft_cycle": 2026,
            "player_name": "Abdul Carter",
            "first_name": "Abdul",
            "last_name": "Carter",
            "display_name": "Abdul Carter, EDGE, Penn State",
            "position": "EDGE",
            "position_group": "DL",
            "school": "Penn State",
            "conference": "Big Ten",
            "academic_class": "JR",
            "height_in": 75.5,
            "weight_lbs": 250.0,
            "arm_length_in": 33.0,
            "hand_size_in": 9.5,
            "is_active_player": True,
            "source_player_slug": "abdul-carter",
            "created_at": utc_now_naive(),
            "updated_at": utc_now_naive(),
        },
        {
            "player_id": "2026_qb_cam_ward_miami",
            "draft_cycle": 2026,
            "player_name": "Cam Ward",
            "first_name": "Cam",
            "last_name": "Ward",
            "display_name": "Cam Ward, QB, Miami",
            "position": "QB",
            "position_group": "QB",
            "school": "Miami",
            "conference": "ACC",
            "academic_class": "SR",
            "height_in": 74.0,
            "weight_lbs": 219.0,
            "arm_length_in": 31.0,
            "hand_size_in": 9.0,
            "is_active_player": True,
            "source_player_slug": "cam-ward",
            "created_at": utc_now_naive(),
            "updated_at": utc_now_naive(),
        },
    ]


def make_scout_reports() -> list[dict[str, object]]:
    return [
        {
            "report_id": "r1",
            "player_id": "2026_edge_abdul_carter_penn_state",
            "scout_id": "scout_01",
            "report_date": utc_now_naive(),
            "draft_cycle": 2026,
            "position": "EDGE",
            "overall_grade_1_7": 5.0,
            "confidence_1_3": 3,
            "trait_1_name": "edge_trait_1",
            "trait_1_grade_1_5": 4.0,
            "trait_2_name": "edge_trait_2",
            "trait_2_grade_1_5": 4.0,
            "trait_3_name": "edge_trait_3",
            "trait_3_grade_1_5": 3.0,
            "trait_4_name": "edge_trait_4",
            "trait_4_grade_1_5": 3.0,
            "trait_5_name": "edge_trait_5",
            "trait_5_grade_1_5": 4.0,
            "role_projection": "Starter upside",
            "strengths": "Burst and bend",
            "concerns": "Counter consistency",
            "evidence_notes": "Beat the tackle upfield",
            "early_field_reason": "Sub-package rush value",
            "early_field_blockers": "Needs more play strength",
            "is_complete_report": True,
            "missing_trait_count": 0,
            "created_at": utc_now_naive(),
        }
    ]


def make_analytical_scores() -> list[dict[str, object]]:
    return [
        {
            "player_id": "2026_edge_abdul_carter_penn_state",
            "model_run_id": "model_v1",
            "model_version": "xgb_v1",
            "feature_set_version": "feat_v1",
            "input_data_cutoff_date": utc_now_naive(),
            "base_score": 90.0,
            "base_rank": 2,
            "position_rank_analytical": 1,
            "production_score": 88.0,
            "athleticism_score": 93.0,
            "size_score": 85.0,
            "age_score": 78.0,
            "competition_score": 87.0,
            "model_uncertainty": 0.08,
            "missing_feature_count": 0,
            "has_imputed_features": False,
            "created_at": utc_now_naive(),
        },
        {
            "player_id": "2026_qb_cam_ward_miami",
            "model_run_id": "model_v1",
            "model_version": "xgb_v1",
            "feature_set_version": "feat_v1",
            "input_data_cutoff_date": utc_now_naive(),
            "base_score": 91.0,
            "base_rank": 1,
            "position_rank_analytical": 1,
            "production_score": 90.0,
            "athleticism_score": 83.0,
            "size_score": 80.0,
            "age_score": 76.0,
            "competition_score": 85.0,
            "model_uncertainty": 0.05,
            "missing_feature_count": 0,
            "has_imputed_features": False,
            "created_at": utc_now_naive(),
        },
    ]


def make_aggregated_scouts() -> list[dict[str, object]]:
    return [
        {
            "player_id": "2026_edge_abdul_carter_penn_state",
            "aggregation_run_id": "agg_v1",
            "aggregation_version": "v1",
            "draft_cycle": 2026,
            "position": "EDGE",
            "created_at": utc_now_naive(),
            "has_scout_reports": True,
            "coverage_status": "scouted",
            "scout_report_count": 3,
            "unique_scout_count": 3,
            "avg_confidence_1_3": 2.5,
            "reliability_factor": 0.5,
            "scout_mean_score": 0.72,
            "scout_score_std": 0.05,
            "scout_score_min": 0.68,
            "scout_score_max": 0.77,
            "scout_overall_grade_mean_1_7": 5.3,
            "scout_overall_grade_std_1_7": 0.47,
            "scout_signal_centered": 0.08,
            "disagreement_penalty": 0.94,
            "effective_scout_signal": 0.04,
            "scout_adjustment": 0.32,
            "trait_1_name": "edge_trait_1",
            "trait_1_mean_1_5": 4.0,
            "trait_1_std_1_5": 0.2,
            "trait_2_name": "edge_trait_2",
            "trait_2_mean_1_5": 4.0,
            "trait_2_std_1_5": 0.2,
            "trait_3_name": "edge_trait_3",
            "trait_3_mean_1_5": 3.0,
            "trait_3_std_1_5": 0.2,
            "trait_4_name": "edge_trait_4",
            "trait_4_mean_1_5": 3.0,
            "trait_4_std_1_5": 0.2,
            "trait_5_name": "edge_trait_5",
            "trait_5_mean_1_5": 4.0,
            "trait_5_std_1_5": 0.2,
            "consensus_role_projection": "Starter upside",
            "strengths_summary": "Burst and bend",
            "concerns_summary": "Counter consistency",
            "evidence_summary": "Beat the tackle upfield",
            "early_field_summary": "Sub-package rush value",
            "early_blockers_summary": "Needs more play strength",
            "disagreement_level": "low",
            "scout_interpretation_flag": "high_consensus_upside",
        },
        {
            "player_id": "2026_qb_cam_ward_miami",
            "aggregation_run_id": "agg_v1",
            "aggregation_version": "v1",
            "draft_cycle": 2026,
            "position": "QB",
            "created_at": utc_now_naive(),
            "has_scout_reports": False,
            "coverage_status": "unscouted",
            "scout_report_count": 0,
            "unique_scout_count": 0,
            "avg_confidence_1_3": None,
            "reliability_factor": 0.0,
            "scout_mean_score": None,
            "scout_score_std": None,
            "scout_score_min": None,
            "scout_score_max": None,
            "scout_overall_grade_mean_1_7": None,
            "scout_overall_grade_std_1_7": None,
            "scout_signal_centered": None,
            "disagreement_penalty": None,
            "effective_scout_signal": None,
            "scout_adjustment": None,
            "trait_1_name": "qb_trait_1",
            "trait_1_mean_1_5": None,
            "trait_1_std_1_5": None,
            "trait_2_name": "qb_trait_2",
            "trait_2_mean_1_5": None,
            "trait_2_std_1_5": None,
            "trait_3_name": "qb_trait_3",
            "trait_3_mean_1_5": None,
            "trait_3_std_1_5": None,
            "trait_4_name": "qb_trait_4",
            "trait_4_mean_1_5": None,
            "trait_4_std_1_5": None,
            "trait_5_name": "qb_trait_5",
            "trait_5_mean_1_5": None,
            "trait_5_std_1_5": None,
            "consensus_role_projection": None,
            "strengths_summary": None,
            "concerns_summary": None,
            "evidence_summary": None,
            "early_field_summary": None,
            "early_blockers_summary": None,
            "disagreement_level": None,
            "scout_interpretation_flag": None,
        },
    ]


def test_required_field_null_failure() -> None:
    players = make_players()
    players[0]["player_name"] = None
    with pytest.raises(ValueError, match="required column 'player_name'"):
        validate_players(players)


def test_unexpected_extra_column_failure() -> None:
    scout_reports = make_scout_reports()
    scout_reports[0]["extra_column"] = "bad"
    with pytest.raises(ValueError, match="unexpected columns"):
        validate_scout_reports(scout_reports, make_position_trait_map())


def test_invalid_confidence_1_3_failure() -> None:
    scout_reports = make_scout_reports()
    scout_reports[0]["confidence_1_3"] = 4
    with pytest.raises(ValueError, match="confidence_1_3"):
        validate_scout_reports(scout_reports, make_position_trait_map())


def test_invalid_grade_range_failure() -> None:
    scout_reports = make_scout_reports()
    scout_reports[0]["trait_2_grade_1_5"] = 6.0
    with pytest.raises(ValueError, match="trait_2_grade_1_5"):
        validate_scout_reports(scout_reports, make_position_trait_map())


def test_orphaned_player_id_failure_in_downstream_table() -> None:
    analytical_scores = make_analytical_scores()
    analytical_scores[0]["player_id"] = "2026_edge_unknown_school"
    with pytest.raises(ValueError, match="unknown player_id"):
        validate_dataset(
            players=make_players(),
            position_trait_map=make_position_trait_map(),
            analytical_scores=analytical_scores,
        )


def test_incomplete_position_trait_map_failure() -> None:
    position_trait_map = [
        row for row in make_position_trait_map() if not (row["position"] == "DT" and row["trait_slot"] == 5)
    ]
    with pytest.raises(ValueError, match="DT"):
        validate_position_trait_map(position_trait_map)


def test_invalid_player_id_failure() -> None:
    players = make_players()
    players[0]["player_id"] = "bad_id"
    with pytest.raises(ValueError, match="deterministic expected id"):
        validate_players(players)


def test_duplicate_player_run_failure_in_analytical_scores() -> None:
    analytical_scores = make_analytical_scores()
    analytical_scores.append(dict(analytical_scores[0]))
    with pytest.raises(ValueError, match="unique"):
        validate_analytical_scores(analytical_scores)


def test_duplicate_player_run_failure_in_aggregated_scouts() -> None:
    aggregated = make_aggregated_scouts()
    aggregated.append(dict(aggregated[0]))
    with pytest.raises(ValueError, match="unique"):
        validate_aggregated_scouts(aggregated, make_position_trait_map())


def test_raw_processed_boundary_leakage_failure() -> None:
    aggregated = make_aggregated_scouts()
    aggregated[0]["role_projection"] = "raw text leak"
    with pytest.raises(ValueError, match="unexpected columns"):
        validate_aggregated_scouts(aggregated, make_position_trait_map())


def test_scouted_aggregated_row_missing_trait_summaries_failure() -> None:
    aggregated = make_aggregated_scouts()
    aggregated[0]["trait_3_mean_1_5"] = None
    with pytest.raises(ValueError, match="trait_3_mean_1_5"):
        validate_aggregated_scouts(aggregated, make_position_trait_map())


def test_processed_aggregated_scouts_validator_allows_downstream_consumption_without_trait_map() -> None:
    validate_aggregated_scouts_processed(make_aggregated_scouts())


def test_processed_aggregated_scouts_validator_rejects_unscouted_row_marked_scouted() -> None:
    aggregated = make_aggregated_scouts()
    aggregated[1]["coverage_status"] = "scouted"
    with pytest.raises(ValueError, match="coverage_status='unscouted'"):
        validate_aggregated_scouts_processed(aggregated)


def test_processed_aggregated_scouts_validator_rejects_unscouted_row_with_nonzero_counts() -> None:
    aggregated = make_aggregated_scouts()
    aggregated[1]["scout_report_count"] = 1
    with pytest.raises(ValueError, match="scout_report_count=0"):
        validate_aggregated_scouts_processed(aggregated)


def test_processed_aggregated_scouts_validator_rejects_impossible_processed_combination() -> None:
    aggregated = make_aggregated_scouts()
    aggregated[1]["unique_scout_count"] = 1
    with pytest.raises(ValueError, match="cannot exceed scout_report_count|unique_scout_count=0"):
        validate_aggregated_scouts_processed(aggregated)


def test_final_board_numeric_range_failure_for_unique_scout_count() -> None:
    final_board = [
        {
            "player_id": "2026_edge_abdul_carter_penn_state",
            "board_run_id": "board_v1",
            "board_version": "v1",
            "draft_cycle": 2026,
            "model_run_id": "model_v1",
            "aggregation_run_id": "agg_v1",
            "created_at": utc_now_naive(),
            "base_score": 90.0,
            "scout_adjustment": 0.5,
            "final_score": 90.5,
            "base_rank": 2,
            "final_rank": 2,
            "rank_delta_from_scouting": 0,
            "score_delta_from_scouting": 0.5,
            "has_scout_reports": True,
            "scout_report_count": 1,
            "unique_scout_count": -1,
            "coverage_status": "scouted",
            "reliability_factor": 0.5,
            "model_uncertainty": 0.08,
            "player_name": "Abdul Carter",
            "position": "EDGE",
            "position_group": "DL",
            "school": "Penn State",
        }
    ]
    with pytest.raises(ValueError, match="unique_scout_count"):
        validate_final_board(final_board)


def test_final_board_validator_rejects_wrong_final_score() -> None:
    final_board = [
        {
            "player_id": "2026_edge_abdul_carter_penn_state",
            "board_run_id": "board_v1",
            "board_version": "v1",
            "draft_cycle": 2026,
            "model_run_id": "model_v1",
            "aggregation_run_id": "agg_v1",
            "created_at": utc_now_naive(),
            "base_score": 90.0,
            "scout_adjustment": 0.5,
            "final_score": 90.0,
            "base_rank": 2,
            "final_rank": 2,
            "rank_delta_from_scouting": 0,
            "score_delta_from_scouting": 0.5,
            "has_scout_reports": True,
            "scout_report_count": 1,
            "unique_scout_count": 1,
            "coverage_status": "scouted",
            "reliability_factor": 0.5,
            "model_uncertainty": 0.08,
            "player_name": "Abdul Carter",
            "position": "EDGE",
            "position_group": "DL",
            "school": "Penn State",
        }
    ]
    with pytest.raises(ValueError, match="final_score must equal"):
        validate_final_board(final_board)


def test_final_board_validator_rejects_wrong_score_delta_from_scouting() -> None:
    final_board = [
        {
            "player_id": "2026_edge_abdul_carter_penn_state",
            "board_run_id": "board_v1",
            "board_version": "v1",
            "draft_cycle": 2026,
            "model_run_id": "model_v1",
            "aggregation_run_id": "agg_v1",
            "created_at": utc_now_naive(),
            "base_score": 90.0,
            "scout_adjustment": 0.5,
            "final_score": 90.5,
            "base_rank": 2,
            "final_rank": 2,
            "rank_delta_from_scouting": 0,
            "score_delta_from_scouting": 0.0,
            "has_scout_reports": True,
            "scout_report_count": 1,
            "unique_scout_count": 1,
            "coverage_status": "scouted",
            "reliability_factor": 0.5,
            "model_uncertainty": 0.08,
            "player_name": "Abdul Carter",
            "position": "EDGE",
            "position_group": "DL",
            "school": "Penn State",
        }
    ]
    with pytest.raises(ValueError, match="score_delta_from_scouting must equal"):
        validate_final_board(final_board)


def test_final_board_validator_rejects_wrong_rank_delta_from_scouting() -> None:
    final_board = [
        {
            "player_id": "2026_edge_abdul_carter_penn_state",
            "board_run_id": "board_v1",
            "board_version": "v1",
            "draft_cycle": 2026,
            "model_run_id": "model_v1",
            "aggregation_run_id": "agg_v1",
            "created_at": utc_now_naive(),
            "base_score": 90.0,
            "scout_adjustment": 0.5,
            "final_score": 90.5,
            "base_rank": 2,
            "final_rank": 1,
            "rank_delta_from_scouting": 0,
            "score_delta_from_scouting": 0.5,
            "has_scout_reports": True,
            "scout_report_count": 1,
            "unique_scout_count": 1,
            "coverage_status": "scouted",
            "reliability_factor": 0.5,
            "model_uncertainty": 0.08,
            "player_name": "Abdul Carter",
            "position": "EDGE",
            "position_group": "DL",
            "school": "Penn State",
        }
    ]
    with pytest.raises(ValueError, match="rank_delta_from_scouting must equal"):
        validate_final_board(final_board)


def test_final_board_validator_rejects_mixed_analytics_only_and_scout_enabled_rows() -> None:
    final_board = [
        {
            "player_id": "2026_edge_abdul_carter_penn_state",
            "board_run_id": "board_v1",
            "board_version": "v1",
            "draft_cycle": 2026,
            "model_run_id": "model_v1",
            "aggregation_run_id": None,
            "created_at": utc_now_naive(),
            "base_score": 90.0,
            "scout_adjustment": 0.0,
            "final_score": 90.0,
            "base_rank": 2,
            "final_rank": 2,
            "rank_delta_from_scouting": 0,
            "score_delta_from_scouting": 0.0,
            "has_scout_reports": False,
            "scout_report_count": 0,
            "unique_scout_count": 0,
            "coverage_status": "unscouted",
            "reliability_factor": 0.0,
            "model_uncertainty": 0.08,
            "player_name": "Abdul Carter",
            "position": "EDGE",
            "position_group": "DL",
            "school": "Penn State",
        },
        {
            "player_id": "2026_qb_cam_ward_miami",
            "board_run_id": "board_v1",
            "board_version": "v1",
            "draft_cycle": 2026,
            "model_run_id": "model_v1",
            "aggregation_run_id": "agg_v1",
            "created_at": utc_now_naive(),
            "base_score": 91.0,
            "scout_adjustment": 0.0,
            "final_score": 91.0,
            "base_rank": 1,
            "final_rank": 1,
            "rank_delta_from_scouting": 0,
            "score_delta_from_scouting": 0.0,
            "has_scout_reports": False,
            "scout_report_count": 0,
            "unique_scout_count": 0,
            "coverage_status": "unscouted",
            "reliability_factor": 0.0,
            "model_uncertainty": 0.05,
            "player_name": "Cam Ward",
            "position": "QB",
            "position_group": "QB",
            "school": "Miami",
        },
    ]
    with pytest.raises(ValueError, match="single aggregation_run_id state"):
        validate_final_board(final_board)


def test_final_board_validator_rejects_analytics_only_row_with_scout_metadata() -> None:
    final_board = [
        {
            "player_id": "2026_edge_abdul_carter_penn_state",
            "board_run_id": "board_v1",
            "board_version": "v1",
            "draft_cycle": 2026,
            "model_run_id": "model_v1",
            "aggregation_run_id": None,
            "created_at": utc_now_naive(),
            "base_score": 90.0,
            "scout_adjustment": 0.0,
            "final_score": 90.0,
            "base_rank": 2,
            "final_rank": 2,
            "rank_delta_from_scouting": 0,
            "score_delta_from_scouting": 0.0,
            "has_scout_reports": False,
            "scout_report_count": 1,
            "unique_scout_count": 0,
            "coverage_status": "unscouted",
            "reliability_factor": 0.0,
            "model_uncertainty": 0.08,
            "player_name": "Abdul Carter",
            "position": "EDGE",
            "position_group": "DL",
            "school": "Penn State",
        }
    ]
    with pytest.raises(ValueError, match="zero scout counts"):
        validate_final_board(final_board)


def test_position_and_school_drift_failure() -> None:
    final_board = [
        {
            "player_id": "2026_edge_abdul_carter_penn_state",
            "board_run_id": "board_v1",
            "board_version": "v1",
            "draft_cycle": 2026,
            "model_run_id": "model_v1",
            "aggregation_run_id": "agg_v1",
            "created_at": utc_now_naive(),
            "base_score": 90.0,
            "scout_adjustment": 0.5,
            "final_score": 90.5,
            "base_rank": 2,
            "final_rank": 2,
            "rank_delta_from_scouting": 0,
            "score_delta_from_scouting": 0.5,
            "has_scout_reports": True,
            "scout_report_count": 1,
            "unique_scout_count": 1,
            "coverage_status": "scouted",
            "reliability_factor": 0.5,
            "model_uncertainty": 0.08,
            "player_name": "Abdul Carter",
            "position": "EDGE",
            "position_group": "DL",
            "school": "Wrong School",
        }
    ]
    with pytest.raises(ValueError, match="school"):
        validate_dataset(
            players=make_players(),
            position_trait_map=make_position_trait_map(),
            final_board=final_board,
        )


def test_generate_player_id_collision_helper_still_works() -> None:
    existing = {"2026_qb_cam_ward_miami"}
    sourced = generate_player_id(
        2026,
        "QB",
        "Cam Ward",
        "Miami",
        existing_ids=existing,
        source_player_slug="camward-source",
    )
    assert sourced == "2026_qb_cam_ward_miami_camward_source"


def test_deterministic_player_id_collision_behavior_is_order_independent() -> None:
    players_a = [
        {
            "player_id": "2026_wr_john_doe_texas",
            "draft_cycle": 2026,
            "player_name": "John Doe",
            "first_name": "John",
            "last_name": "Doe",
            "display_name": "John Doe, WR, Texas",
            "position": "WR",
            "position_group": "SKILL",
            "school": "Texas",
            "conference": "SEC",
            "academic_class": "JR",
            "height_in": 72.0,
            "weight_lbs": 195.0,
            "arm_length_in": 31.0,
            "hand_size_in": 9.0,
            "is_active_player": True,
            "source_player_slug": "",
            "created_at": utc_now_naive(),
            "updated_at": utc_now_naive(),
        },
        {
            "player_id": "2026_wr_john_doe_texas_john_doe_alt",
            "draft_cycle": 2026,
            "player_name": "John Doe",
            "first_name": "John",
            "last_name": "Doe",
            "display_name": "John Doe, WR, Texas",
            "position": "WR",
            "position_group": "SKILL",
            "school": "Texas",
            "conference": "SEC",
            "academic_class": "JR",
            "height_in": 72.0,
            "weight_lbs": 195.0,
            "arm_length_in": 31.0,
            "hand_size_in": 9.0,
            "is_active_player": True,
            "source_player_slug": "john-doe-alt",
            "created_at": utc_now_naive(),
            "updated_at": utc_now_naive(),
        },
    ]
    players_b = [players_a[1], players_a[0]]

    assert build_expected_player_ids(players_a) == [
        "2026_wr_john_doe_texas",
        "2026_wr_john_doe_texas_john_doe_alt",
    ]
    assert build_expected_player_ids(players_b) == [
        "2026_wr_john_doe_texas_john_doe_alt",
        "2026_wr_john_doe_texas",
    ]


def test_generate_player_id_matches_validation_collision_expectations() -> None:
    existing = {"2026_wr_john_doe_texas"}
    generated = generate_player_id(
        2026,
        "WR",
        "John Doe",
        "Texas",
        existing_ids=existing,
        source_player_slug="john-doe-alt",
    )
    assert generated == "2026_wr_john_doe_texas_john_doe_alt"


def test_raw_same_player_trait_name_inconsistency_fails_in_validation_layer() -> None:
    reports = make_scout_reports()
    reports.append(dict(reports[0], report_id="r2", scout_id="scout_02", trait_4_name="edge_trait_wrong"))
    with pytest.raises(ValueError, match="inconsistent trait_4_name values"):
        validate_scout_reports(reports, make_position_trait_map())
