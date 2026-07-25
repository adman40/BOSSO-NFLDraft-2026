from __future__ import annotations

import pytest

from backend.app.board_builder import build_final_board
from backend.app.scout_scoring import (
    CONFIDENCE_WEIGHTS,
    REPORT_SCORE_OVERALL_WEIGHT,
    REPORT_SCORE_TRAIT_WEIGHT,
    _compute_disagreement_level,
    _compute_scout_adjustment,
    aggregate_scout_reports,
)
from backend.app.schema_contract import POSITION_VALUES, utc_now_naive, validate_final_board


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


def make_player(
    *,
    player_id: str,
    player_name: str,
    position: str,
    position_group: str,
    school: str,
    source_player_slug: str,
    draft_cycle: int = 2026,
) -> dict[str, object]:
    return {
        "player_id": player_id,
        "draft_cycle": draft_cycle,
        "player_name": player_name,
        "first_name": player_name.split()[0],
        "last_name": player_name.split()[-1],
        "display_name": f"{player_name}, {position}, {school}",
        "position": position,
        "position_group": position_group,
        "school": school,
        "conference": "Test",
        "academic_class": "SR",
        "height_in": 74.0,
        "weight_lbs": 220.0,
        "arm_length_in": 32.0,
        "hand_size_in": 9.0,
        "is_active_player": True,
        "source_player_slug": source_player_slug,
        "created_at": utc_now_naive(),
        "updated_at": utc_now_naive(),
    }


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
            "role_projection": "Sub-package rusher",
            "strengths": "Burst",
            "concerns": "Run defense",
            "evidence_notes": "Quick upfield win",
            "early_field_reason": "Pass rush value",
            "early_field_blockers": "Anchor",
            "is_complete_report": True,
            "missing_trait_count": 0,
            "created_at": utc_now_naive(),
        }
    ]


def _report_score(overall_grade: float, trait_grades: list[float]) -> float:
    overall_norm = (overall_grade - 1.0) / 6.0
    trait_norm_mean = sum((grade - 1.0) / 4.0 for grade in trait_grades) / len(trait_grades)
    return REPORT_SCORE_OVERALL_WEIGHT * overall_norm + REPORT_SCORE_TRAIT_WEIGHT * trait_norm_mean


def make_report(
    *,
    report_id: str,
    player_id: str,
    scout_id: str,
    position: str,
    overall_grade_1_7: float,
    confidence_1_3: int = 2,
    trait_grades: list[float] | None = None,
    role_projection: str = "Sub-package rusher",
) -> dict[str, object]:
    grades = trait_grades or [4.0, 4.0, 4.0, 4.0, 4.0]
    return {
        "report_id": report_id,
        "player_id": player_id,
        "scout_id": scout_id,
        "report_date": utc_now_naive(),
        "draft_cycle": 2026,
        "position": position,
        "overall_grade_1_7": overall_grade_1_7,
        "confidence_1_3": confidence_1_3,
        "trait_1_name": f"{position.lower()}_trait_1",
        "trait_1_grade_1_5": grades[0],
        "trait_2_name": f"{position.lower()}_trait_2",
        "trait_2_grade_1_5": grades[1],
        "trait_3_name": f"{position.lower()}_trait_3",
        "trait_3_grade_1_5": grades[2],
        "trait_4_name": f"{position.lower()}_trait_4",
        "trait_4_grade_1_5": grades[3],
        "trait_5_name": f"{position.lower()}_trait_5",
        "trait_5_grade_1_5": grades[4],
        "role_projection": role_projection,
        "strengths": "Burst",
        "concerns": "Run defense",
        "evidence_notes": "Quick upfield win",
        "early_field_reason": "Pass rush value",
        "early_field_blockers": "Anchor",
        "is_complete_report": True,
        "missing_trait_count": 0,
        "created_at": utc_now_naive(),
    }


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


def make_processed_aggregated_scouts() -> list[dict[str, object]]:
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
            "unique_scout_count": 2,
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
            "effective_scout_signal": 0.32,
            "scout_adjustment": 1.5,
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
            "scout_interpretation_flag": None,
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


def test_build_final_board_requires_explicit_run_selection() -> None:
    with pytest.raises(TypeError):
        build_final_board(
            players=make_players(),
            analytical_scores=make_analytical_scores(),
            aggregated_scouts=None,
            board_run_id="board_v1",
            board_version="v1",
        )


def test_build_final_board_supports_analytics_only_mode() -> None:
    board = build_final_board(
        players=make_players(),
        analytical_scores=make_analytical_scores(),
        aggregated_scouts=None,
        board_run_id="board_v1",
        board_version="v1",
        model_run_id="model_v1",
        aggregation_run_id=None,
        created_at=utc_now_naive(),
    )
    assert [row["player_id"] for row in board] == [
        "2026_qb_cam_ward_miami",
        "2026_edge_abdul_carter_penn_state",
    ]
    assert all(row["aggregation_run_id"] is None for row in board)
    assert all(row["scout_adjustment"] == pytest.approx(0.0) for row in board)
    assert all(row["score_delta_from_scouting"] == pytest.approx(0.0) for row in board)
    assert all(row["has_scout_reports"] is False for row in board)
    assert all(row["coverage_status"] == "unscouted" for row in board)
    assert all(row["unique_scout_count"] == 0 for row in board)
    validate_final_board(board)


def test_build_final_board_analytics_only_ranking_is_deterministic() -> None:
    players = [
        make_player(
            player_id="2026_wr_john_doe_alpha_state",
            player_name="John Doe",
            position="WR",
            position_group="SKILL",
            school="Alpha State",
            source_player_slug="john-doe-alpha",
        ),
        make_player(
            player_id="2026_wr_john_doe_beta_state",
            player_name="John Doe",
            position="WR",
            position_group="SKILL",
            school="Beta State",
            source_player_slug="john-doe-beta",
        ),
    ]
    analytical_scores = [
        dict(
            make_analytical_scores()[0],
            player_id=players[0]["player_id"],
            model_run_id="model_tie",
            base_score=90.0,
            base_rank=99,
            model_uncertainty=0.04,
        ),
        dict(
            make_analytical_scores()[1],
            player_id=players[1]["player_id"],
            model_run_id="model_tie",
            base_score=90.0,
            base_rank=1,
            model_uncertainty=0.03,
        ),
    ]
    board = build_final_board(
        players=players,
        analytical_scores=analytical_scores,
        aggregated_scouts=None,
        board_run_id="board_tie",
        board_version="v1",
        model_run_id="model_tie",
        aggregation_run_id=None,
        created_at=utc_now_naive(),
    )
    assert [row["player_id"] for row in board] == [
        "2026_wr_john_doe_alpha_state",
        "2026_wr_john_doe_beta_state",
    ]
    assert [row["base_rank"] for row in board] == [1, 2]
    assert [row["final_rank"] for row in board] == [1, 2]
    assert [row["rank_delta_from_scouting"] for row in board] == [0, 0]


def test_build_final_board_fails_when_aggregated_scouts_are_supplied_without_aggregation_run_id() -> None:
    with pytest.raises(ValueError, match="aggregation_run_id is required"):
        build_final_board(
            players=make_players(),
            analytical_scores=make_analytical_scores(),
            aggregated_scouts=[],
            board_run_id="board_v1",
            board_version="v1",
            model_run_id="model_v1",
            aggregation_run_id=None,
        )


def test_build_final_board_fails_when_aggregation_run_id_is_supplied_without_aggregated_scouts() -> None:
    with pytest.raises(ValueError, match="aggregated_scouts is required"):
        build_final_board(
            players=make_players(),
            analytical_scores=make_analytical_scores(),
            aggregated_scouts=None,
            board_run_id="board_v1",
            board_version="v1",
            model_run_id="model_v1",
            aggregation_run_id="agg_v1",
        )


def test_build_final_board_rejects_duplicate_rows_for_selected_run() -> None:
    analytical_scores = make_analytical_scores()
    analytical_scores.append(dict(analytical_scores[0]))
    with pytest.raises(ValueError, match="unique|duplicate rows"):
        build_final_board(
            players=make_players(),
            analytical_scores=analytical_scores,
            aggregated_scouts=None,
            board_run_id="board_v1",
            board_version="v1",
            model_run_id="model_v1",
            aggregation_run_id=None,
        )


def test_build_final_board_rejects_duplicate_rows_for_selected_scout_run() -> None:
    aggregated_scouts = make_processed_aggregated_scouts()
    aggregated_scouts.append(dict(aggregated_scouts[0]))
    with pytest.raises(ValueError, match="unique|duplicate rows"):
        build_final_board(
            players=make_players(),
            analytical_scores=make_analytical_scores(),
            aggregated_scouts=aggregated_scouts,
            board_run_id="board_v1",
            board_version="v1",
            model_run_id="model_v1",
            aggregation_run_id="agg_v1",
        )


def test_build_final_board_requires_selected_model_run_rows_for_all_players() -> None:
    analytical_scores = make_analytical_scores()[:-1]
    with pytest.raises(ValueError, match="missing selected model_run_id"):
        build_final_board(
            players=make_players(),
            analytical_scores=analytical_scores,
            aggregated_scouts=None,
            board_run_id="board_v1",
            board_version="v1",
            model_run_id="model_v1",
            aggregation_run_id=None,
        )


def test_build_final_board_requires_selected_aggregation_run_rows_for_all_players() -> None:
    aggregated = make_processed_aggregated_scouts()
    aggregated = aggregated[:-1]
    with pytest.raises(ValueError, match="missing selected aggregation_run_id"):
        build_final_board(
            players=make_players(),
            analytical_scores=make_analytical_scores(),
            aggregated_scouts=aggregated,
            board_run_id="board_v1",
            board_version="v1",
            model_run_id="model_v1",
            aggregation_run_id="agg_v1",
        )


def test_build_final_board_rejects_unknown_player_in_selected_model_run() -> None:
    analytical_scores = make_analytical_scores() + [
        dict(
            make_analytical_scores()[0],
            player_id="2026_edge_unknown_school",
            model_run_id="model_v1",
        )
    ]
    with pytest.raises(ValueError, match="unknown player_ids"):
        build_final_board(
            players=make_players(),
            analytical_scores=analytical_scores,
            aggregated_scouts=None,
            board_run_id="board_v1",
            board_version="v1",
            model_run_id="model_v1",
            aggregation_run_id=None,
        )


def test_build_final_board_rejects_unknown_player_in_selected_scout_run() -> None:
    aggregated_scouts = make_processed_aggregated_scouts() + [
        dict(
            make_processed_aggregated_scouts()[0],
            player_id="2026_edge_unknown_school",
            aggregation_run_id="agg_v1",
        )
    ]
    with pytest.raises(ValueError, match="unknown player_ids"):
        build_final_board(
            players=make_players(),
            analytical_scores=make_analytical_scores(),
            aggregated_scouts=aggregated_scouts,
            board_run_id="board_v1",
            board_version="v1",
            model_run_id="model_v1",
            aggregation_run_id="agg_v1",
        )


def test_aggregate_scout_reports_detects_trait_name_inconsistency() -> None:
    position_trait_map = make_position_trait_map()
    reports = make_scout_reports()
    second = dict(reports[0], report_id="r2", scout_id="scout_02", trait_3_name="edge_trait_wrong")
    reports.append(second)
    with pytest.raises(ValueError, match="trait_3_name"):
        aggregate_scout_reports(
            players=make_players(),
            position_trait_map=position_trait_map,
            scout_reports=reports,
            aggregation_run_id="agg_v1",
            aggregation_version="v1",
            created_at=utc_now_naive(),
        )


def test_build_final_board_happy_path_with_explicit_runs() -> None:
    aggregated = make_processed_aggregated_scouts()
    board = build_final_board(
        players=make_players(),
        analytical_scores=make_analytical_scores(),
        aggregated_scouts=aggregated,
        board_run_id="board_v1",
        board_version="v1",
        model_run_id="model_v1",
        aggregation_run_id="agg_v1",
        created_at=utc_now_naive(),
    )
    assert [row["player_id"] for row in board] == [
        "2026_edge_abdul_carter_penn_state",
        "2026_qb_cam_ward_miami",
    ]
    assert all(row["model_run_id"] == "model_v1" for row in board)
    assert all(row["aggregation_run_id"] == "agg_v1" for row in board)
    assert [row["final_rank"] for row in board] == [1, 2]
    assert board[0]["final_score"] == pytest.approx(91.5)
    assert board[0]["scout_adjustment"] == pytest.approx(1.5)
    assert board[0]["score_delta_from_scouting"] == pytest.approx(1.5)
    assert board[0]["rank_delta_from_scouting"] == 1
    assert board[0]["unique_scout_count"] == 2
    assert board[1]["scout_adjustment"] == pytest.approx(0.0)
    assert board[1]["score_delta_from_scouting"] == pytest.approx(0.0)
    assert board[1]["has_scout_reports"] is False
    validate_final_board(board)


def test_build_final_board_normalizes_null_scout_adjustment_for_unscouted_player() -> None:
    board = build_final_board(
        players=make_players(),
        analytical_scores=make_analytical_scores(),
        aggregated_scouts=make_processed_aggregated_scouts(),
        board_run_id="board_v1",
        board_version="v1",
        model_run_id="model_v1",
        aggregation_run_id="agg_v1",
        created_at=utc_now_naive(),
    )
    qb_row = next(row for row in board if row["player_id"] == "2026_qb_cam_ward_miami")
    assert qb_row["aggregation_run_id"] == "agg_v1"
    assert qb_row["scout_adjustment"] == pytest.approx(0.0)
    assert qb_row["score_delta_from_scouting"] == pytest.approx(0.0)
    assert qb_row["has_scout_reports"] is False
    assert qb_row["coverage_status"] == "unscouted"


def test_build_final_board_can_disable_downstream_scout_adjustment_to_avoid_double_counting() -> None:
    board = build_final_board(
        players=make_players(),
        analytical_scores=make_analytical_scores(),
        aggregated_scouts=make_processed_aggregated_scouts(),
        board_run_id="board_v1",
        board_version="v1",
        model_run_id="model_v1",
        aggregation_run_id="agg_v1",
        apply_scout_adjustment=False,
        created_at=utc_now_naive(),
    )
    edge_row = next(row for row in board if row["player_id"] == "2026_edge_abdul_carter_penn_state")
    assert edge_row["scout_adjustment"] == pytest.approx(0.0)
    assert edge_row["score_delta_from_scouting"] == pytest.approx(0.0)
    assert edge_row["final_score"] == pytest.approx(edge_row["base_score"])
    assert edge_row["has_scout_reports"] is True
    assert edge_row["coverage_status"] == "scouted"
    assert edge_row["unique_scout_count"] == 2


def test_build_final_board_final_score_tie_break_is_deterministic() -> None:
    players = [
        make_player(
            player_id="2026_wr_john_doe_alpha_state",
            player_name="John Doe",
            position="WR",
            position_group="SKILL",
            school="Alpha State",
            source_player_slug="john-doe-alpha",
        ),
        make_player(
            player_id="2026_wr_john_doe_beta_state",
            player_name="John Doe",
            position="WR",
            position_group="SKILL",
            school="Beta State",
            source_player_slug="john-doe-beta",
        ),
    ]
    analytical_scores = [
        dict(make_analytical_scores()[0], player_id=players[0]["player_id"], model_run_id="model_tie", base_score=90.0),
        dict(make_analytical_scores()[1], player_id=players[1]["player_id"], model_run_id="model_tie", base_score=90.0),
    ]
    aggregated_scouts = [
        dict(make_processed_aggregated_scouts()[0], player_id=players[0]["player_id"], position="WR", scout_adjustment=0.0),
        dict(make_processed_aggregated_scouts()[0], player_id=players[1]["player_id"], position="WR", scout_adjustment=0.0),
    ]
    board = build_final_board(
        players=players,
        analytical_scores=analytical_scores,
        aggregated_scouts=aggregated_scouts,
        board_run_id="board_tie",
        board_version="v1",
        model_run_id="model_tie",
        aggregation_run_id="agg_v1",
        created_at=utc_now_naive(),
    )
    assert [row["player_id"] for row in board] == [
        "2026_wr_john_doe_alpha_state",
        "2026_wr_john_doe_beta_state",
    ]


def test_build_final_board_rank_delta_sign_convention_is_intuitive() -> None:
    players = [
        make_player(
            player_id="2026_rb_player_a_school_a",
            player_name="Player A",
            position="RB",
            position_group="SKILL",
            school="School A",
            source_player_slug="player-a",
        ),
        make_player(
            player_id="2026_rb_player_b_school_b",
            player_name="Player B",
            position="RB",
            position_group="SKILL",
            school="School B",
            source_player_slug="player-b",
        ),
    ]
    analytical_scores = [
        dict(make_analytical_scores()[0], player_id=players[0]["player_id"], model_run_id="model_rank", base_score=91.0),
        dict(make_analytical_scores()[1], player_id=players[1]["player_id"], model_run_id="model_rank", base_score=90.0),
    ]
    aggregated_scouts = [
        dict(make_processed_aggregated_scouts()[0], player_id=players[0]["player_id"], position="RB", scout_adjustment=-2.0),
        dict(make_processed_aggregated_scouts()[0], player_id=players[1]["player_id"], position="RB", scout_adjustment=2.0),
    ]
    board = build_final_board(
        players=players,
        analytical_scores=analytical_scores,
        aggregated_scouts=aggregated_scouts,
        board_run_id="board_rank",
        board_version="v1",
        model_run_id="model_rank",
        aggregation_run_id="agg_v1",
        created_at=utc_now_naive(),
    )
    row_a = next(row for row in board if row["player_id"] == players[0]["player_id"])
    row_b = next(row for row in board if row["player_id"] == players[1]["player_id"])
    assert row_a["base_rank"] == 1
    assert row_a["final_rank"] == 2
    assert row_a["rank_delta_from_scouting"] == -1
    assert row_b["base_rank"] == 2
    assert row_b["final_rank"] == 1
    assert row_b["rank_delta_from_scouting"] == 1


def test_aggregate_scout_reports_populates_trait_names_for_unscouted_players() -> None:
    position_trait_map = make_position_trait_map()
    aggregated = aggregate_scout_reports(
        players=make_players(),
        position_trait_map=position_trait_map,
        scout_reports=make_scout_reports(),
        aggregation_run_id="agg_v1",
        aggregation_version="v1",
        created_at=utc_now_naive(),
    )
    qb_row = next(row for row in aggregated if row["player_id"] == "2026_qb_cam_ward_miami")
    assert qb_row["has_scout_reports"] is False
    assert qb_row["trait_1_name"] == "qb_trait_1"
    assert qb_row["trait_5_name"] == "qb_trait_5"
    assert qb_row["trait_1_mean_1_5"] is None
    assert qb_row["trait_5_std_1_5"] is None


def test_aggregate_scout_reports_same_scout_reports_collapse_for_scoring() -> None:
    position_trait_map = make_position_trait_map()
    players = make_players()[:1]
    reports = [
        dict(
            make_scout_reports()[0],
            report_id="r1",
            scout_id="scout_01",
            confidence_1_3=1,
            overall_grade_1_7=4.0,
            trait_1_grade_1_5=3.0,
            trait_2_grade_1_5=3.0,
            trait_3_grade_1_5=3.0,
            trait_4_grade_1_5=3.0,
            trait_5_grade_1_5=3.0,
        ),
        dict(
            make_scout_reports()[0],
            report_id="r2",
            scout_id="scout_01",
            confidence_1_3=3,
            overall_grade_1_7=6.0,
            trait_1_grade_1_5=5.0,
            trait_2_grade_1_5=5.0,
            trait_3_grade_1_5=5.0,
            trait_4_grade_1_5=5.0,
            trait_5_grade_1_5=5.0,
        ),
        dict(
            make_scout_reports()[0],
            report_id="r3",
            scout_id="scout_02",
            confidence_1_3=2,
            overall_grade_1_7=5.0,
            trait_1_grade_1_5=4.0,
            trait_2_grade_1_5=4.0,
            trait_3_grade_1_5=4.0,
            trait_4_grade_1_5=4.0,
            trait_5_grade_1_5=4.0,
        ),
    ]
    aggregated = aggregate_scout_reports(
        players=players,
        position_trait_map=position_trait_map,
        scout_reports=reports,
        aggregation_run_id="agg_v1",
        aggregation_version="v1",
        created_at=utc_now_naive(),
    )

    row = aggregated[0]
    collapsed_score_a = _report_score(5.0, [4.0, 4.0, 4.0, 4.0, 4.0])
    collapsed_weight_a = (CONFIDENCE_WEIGHTS[1] + CONFIDENCE_WEIGHTS[3]) / 2.0
    collapsed_score_b = _report_score(5.0, [4.0, 4.0, 4.0, 4.0, 4.0])
    collapsed_weight_b = CONFIDENCE_WEIGHTS[2]
    expected_mean = (
        collapsed_score_a * collapsed_weight_a + collapsed_score_b * collapsed_weight_b
    ) / (collapsed_weight_a + collapsed_weight_b)

    assert row["scout_report_count"] == 3
    assert row["unique_scout_count"] == 2
    assert row["reliability_factor"] == pytest.approx(0.5)
    assert row["scout_mean_score"] == pytest.approx(expected_mean)
    assert row["scout_score_std"] == pytest.approx(0.0)


def test_aggregate_scout_reports_single_scout_volume_increases_reliability_not_directional_influence() -> None:
    position_trait_map = make_position_trait_map()
    players = make_players()[:1]
    base_report = make_scout_reports()[0]
    reports = [
        dict(base_report, report_id="r1", scout_id="scout_01", confidence_1_3=1, overall_grade_1_7=4.0),
        dict(base_report, report_id="r2", scout_id="scout_01", confidence_1_3=2, overall_grade_1_7=5.0),
        dict(base_report, report_id="r3", scout_id="scout_01", confidence_1_3=3, overall_grade_1_7=6.0),
    ]
    aggregated = aggregate_scout_reports(
        players=players,
        position_trait_map=position_trait_map,
        scout_reports=reports,
        aggregation_run_id="agg_v1",
        aggregation_version="v1",
        created_at=utc_now_naive(),
    )
    row = aggregated[0]
    collapsed_score = _report_score(5.0, [4.0, 4.0, 3.0, 3.0, 4.0])

    assert row["scout_report_count"] == 3
    assert row["unique_scout_count"] == 1
    assert row["reliability_factor"] == pytest.approx(0.5)
    assert row["scout_mean_score"] == pytest.approx(collapsed_score)
    assert row["scout_score_std"] == pytest.approx(0.0)
    assert row["coverage_status"] == "scouted"


def test_aggregate_scout_reports_uses_neutral_centering_for_small_position_samples() -> None:
    position_trait_map = make_position_trait_map()
    reports = make_scout_reports()
    aggregated = aggregate_scout_reports(
        players=make_players(),
        position_trait_map=position_trait_map,
        scout_reports=reports,
        aggregation_run_id="agg_v1",
        aggregation_version="v1",
        created_at=utc_now_naive(),
    )
    edge_row = next(row for row in aggregated if row["player_id"] == "2026_edge_abdul_carter_penn_state")
    assert edge_row["scout_signal_centered"] == pytest.approx(0.0)
    assert edge_row["scout_adjustment"] == pytest.approx(0.0)


def test_aggregate_scout_reports_optional_text_is_disabled_by_default() -> None:
    position_trait_map = make_position_trait_map()
    reports = [
        dict(make_scout_reports()[0], report_id="r1", scout_id="scout_01"),
        dict(make_scout_reports()[0], report_id="r2", scout_id="scout_02"),
    ]
    aggregated = aggregate_scout_reports(
        players=make_players()[:1],
        position_trait_map=position_trait_map,
        scout_reports=reports,
        aggregation_run_id="agg_v1",
        aggregation_version="v1",
        created_at=utc_now_naive(),
    )
    row = aggregated[0]
    assert row["consensus_role_projection"] == "Sub-package rusher"
    assert row["strengths_summary"] is None
    assert row["concerns_summary"] is None


def test_position_centering_stays_neutral_with_one_scouted_player_in_position() -> None:
    position_trait_map = make_position_trait_map()
    players = [
        make_player(
            player_id="2026_edge_player_a_school_a",
            player_name="Player A",
            position="EDGE",
            position_group="DL",
            school="School A",
            source_player_slug="player-a",
        )
    ]
    reports = [
        make_report(
            report_id="r1",
            player_id="2026_edge_player_a_school_a",
            scout_id="scout_01",
            position="EDGE",
            overall_grade_1_7=5.0,
        )
    ]
    aggregated = aggregate_scout_reports(players, position_trait_map, reports, "agg_v1", "v1", created_at=utc_now_naive())
    assert aggregated[0]["scout_signal_centered"] == pytest.approx(0.0)


def test_position_centering_stays_neutral_with_two_scouted_players_in_position() -> None:
    position_trait_map = make_position_trait_map()
    players = [
        make_player(
            player_id="2026_edge_player_a_school_a",
            player_name="Player A",
            position="EDGE",
            position_group="DL",
            school="School A",
            source_player_slug="player-a",
        ),
        make_player(
            player_id="2026_edge_player_b_school_b",
            player_name="Player B",
            position="EDGE",
            position_group="DL",
            school="School B",
            source_player_slug="player-b",
        ),
    ]
    reports = [
        make_report(report_id="r1", player_id=players[0]["player_id"], scout_id="scout_01", position="EDGE", overall_grade_1_7=4.0),
        make_report(report_id="r2", player_id=players[1]["player_id"], scout_id="scout_02", position="EDGE", overall_grade_1_7=6.0),
    ]
    aggregated = aggregate_scout_reports(players, position_trait_map, reports, "agg_v1", "v1", created_at=utc_now_naive())
    assert all(row["scout_signal_centered"] == pytest.approx(0.0) for row in aggregated)


def test_position_centering_activates_with_exactly_three_scouted_players_in_position() -> None:
    position_trait_map = make_position_trait_map()
    players = [
        make_player(
            player_id="2026_edge_player_a_school_a",
            player_name="Player A",
            position="EDGE",
            position_group="DL",
            school="School A",
            source_player_slug="player-a",
        ),
        make_player(
            player_id="2026_edge_player_b_school_b",
            player_name="Player B",
            position="EDGE",
            position_group="DL",
            school="School B",
            source_player_slug="player-b",
        ),
        make_player(
            player_id="2026_edge_player_c_school_c",
            player_name="Player C",
            position="EDGE",
            position_group="DL",
            school="School C",
            source_player_slug="player-c",
        ),
    ]
    reports = [
        make_report(report_id="r1", player_id=players[0]["player_id"], scout_id="scout_01", position="EDGE", overall_grade_1_7=4.0),
        make_report(report_id="r2", player_id=players[1]["player_id"], scout_id="scout_02", position="EDGE", overall_grade_1_7=5.0),
        make_report(report_id="r3", player_id=players[2]["player_id"], scout_id="scout_03", position="EDGE", overall_grade_1_7=6.0),
    ]
    aggregated = aggregate_scout_reports(players, position_trait_map, reports, "agg_v1", "v1", created_at=utc_now_naive())
    centered_values = [row["scout_signal_centered"] for row in aggregated]
    assert any(abs(float(value)) > 1e-9 for value in centered_values)


@pytest.mark.parametrize(
    ("score_std", "expected_level"),
    [
        (0.0749, "low"),
        (0.0750, "medium"),
        (0.1499, "medium"),
        (0.1500, "high"),
    ],
)
def test_disagreement_threshold_boundaries(score_std: float, expected_level: str) -> None:
    assert _compute_disagreement_level(score_std) == expected_level


def test_scout_adjustment_clips_positive_signal_at_cap() -> None:
    assert _compute_scout_adjustment(1.0) == pytest.approx(4.0)


def test_scout_adjustment_clips_negative_signal_at_cap() -> None:
    assert _compute_scout_adjustment(-1.0) == pytest.approx(-4.0)


def test_one_collapsed_scout_contribution_uses_zero_std_as_pipeline_convention() -> None:
    position_trait_map = make_position_trait_map()
    players = make_players()[:1]
    reports = [
        make_report(
            report_id="r1",
            player_id=players[0]["player_id"],
            scout_id="scout_01",
            position="EDGE",
            overall_grade_1_7=5.0,
        )
    ]
    aggregated = aggregate_scout_reports(players, position_trait_map, reports, "agg_v1", "v1", created_at=utc_now_naive())
    assert aggregated[0]["scout_score_std"] == pytest.approx(0.0), (
        "Single-contribution scout_score_std=0.0 is a pipeline convention, not a claim of true agreement."
    )
