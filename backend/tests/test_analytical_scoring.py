from __future__ import annotations

import csv
import json

import pytest

from backend.app.analytical_scoring import (
    ELITE_ANCHOR_ALPHA,
    ELITE_ANCHOR_SHARE_CAP,
    ELITE_ANCHOR_THRESHOLD,
    FAMILY_CONFIG,
    _analytical_rank_sort_key,
    _apply_feature_compression,
    _blend_position_percentile,
    _compress_percentile,
    _effective_anchor_share,
    _percentile_map,
    build_analytical_scores,
    continuous_monotonic_piecewise_scale,
    resolve_missing_core_feature,
)
from backend.app.board_builder import build_final_board
from backend.app.schema_contract import build_expected_player_ids, utc_now_naive, validate_analytical_scores
from backend.tests.test_pipeline import make_player


def make_analytics_input(
    *,
    player_id: str,
    experience: float | None,
    production: float | None,
    athleticism: float | None,
    consensus: float | None,
    nfl_grade: float | None,
) -> dict[str, object]:
    return {
        "player_id": player_id,
        "experience_score": experience,
        "production_score_v2": production,
        "athleticism_score_v2": athleticism,
        "consensus_rank_proxy_v2": consensus,
        "nfl_com_grade_normalized": nfl_grade,
        "base_score_inputs_completeness": None,
    }


def make_valid_player(
    *,
    player_name: str,
    position: str,
    position_group: str,
    school: str,
    source_player_slug: str,
) -> dict[str, object]:
    row = make_player(
        player_id="placeholder",
        player_name=player_name,
        position=position,
        position_group=position_group,
        school=school,
        source_player_slug=source_player_slug,
    )
    row["player_id"] = build_expected_player_ids([row])[0]
    return row


def make_processed_scout_row(
    *,
    player_id: str,
    position: str,
    has_scout_reports: bool = True,
    coverage_status: str = "scouted",
    scout_report_count: int = 3,
    unique_scout_count: int = 2,
    avg_confidence_1_3: float | None = 3.0,
    reliability_factor: float = 0.5,
    scout_mean_score: float | None = 0.75,
    scout_score_std: float | None = 0.05,
    disagreement_penalty: float | None = 0.94,
    scout_adjustment: float | None = 1.5,
) -> dict[str, object]:
    row: dict[str, object] = {
        "player_id": player_id,
        "aggregation_run_id": "agg_v1",
        "aggregation_version": "v1",
        "draft_cycle": 2026,
        "position": position,
        "created_at": utc_now_naive(),
        "has_scout_reports": has_scout_reports,
        "coverage_status": coverage_status,
        "scout_report_count": scout_report_count,
        "unique_scout_count": unique_scout_count,
        "avg_confidence_1_3": avg_confidence_1_3,
        "reliability_factor": reliability_factor,
        "scout_mean_score": scout_mean_score,
        "scout_score_std": scout_score_std,
        "scout_score_min": scout_mean_score,
        "scout_score_max": scout_mean_score,
        "scout_overall_grade_mean_1_7": 5.5 if has_scout_reports else None,
        "scout_overall_grade_std_1_7": 0.25 if has_scout_reports else None,
        "scout_signal_centered": 0.08 if has_scout_reports else None,
        "disagreement_penalty": disagreement_penalty,
        "effective_scout_signal": 0.32 if has_scout_reports else None,
        "scout_adjustment": scout_adjustment,
        "consensus_role_projection": "Starter upside" if has_scout_reports else None,
        "strengths_summary": None,
        "concerns_summary": None,
        "evidence_summary": None,
        "early_field_summary": None,
        "early_blockers_summary": None,
        "disagreement_level": "low" if has_scout_reports else None,
        "scout_interpretation_flag": None,
    }
    for slot in range(1, 6):
        row[f"trait_{slot}_name"] = f"{position.lower()}_trait_{slot}"
        row[f"trait_{slot}_mean_1_5"] = 4.0 if has_scout_reports else None
        row[f"trait_{slot}_std_1_5"] = 0.2 if has_scout_reports else None
    return row


def _build_with_scouts(
    players: list[dict[str, object]],
    analytics_inputs: list[dict[str, object]],
    aggregated_scouts: list[dict[str, object]],
):
    return build_analytical_scores(
        players,
        analytics_inputs,
        model_run_id="model_v2",
        model_version="base_score_v2",
        feature_set_version="v2",
        input_data_cutoff_date=utc_now_naive(),
        aggregated_scouts=aggregated_scouts,
        aggregation_run_id="agg_v1",
    )


def test_piecewise_scale_is_continuous_and_monotonic() -> None:
    assert continuous_monotonic_piecewise_scale(40.0) == pytest.approx(38.0)
    assert continuous_monotonic_piecewise_scale(75.0) == pytest.approx(75.8)
    assert continuous_monotonic_piecewise_scale(39.999999) == pytest.approx(37.99999905)
    assert continuous_monotonic_piecewise_scale(40.000001) == pytest.approx(38.00000108)
    assert continuous_monotonic_piecewise_scale(74.999999) == pytest.approx(75.79999892)
    assert continuous_monotonic_piecewise_scale(75.000001) == pytest.approx(75.80000097)

    sample = [continuous_monotonic_piecewise_scale(float(value)) for value in range(0, 101)]
    assert sample == sorted(sample)


def test_percentile_helper_uses_average_rank_for_ties() -> None:
    percentiles = _percentile_map(
        [
            {"player_id": "p1", "player_name": "A", "metric": 10.0},
            {"player_id": "p2", "player_name": "B", "metric": 10.0},
            {"player_id": "p3", "player_name": "C", "metric": 20.0},
        ],
        "metric",
    )

    assert percentiles["p1"] == pytest.approx(25.0)
    assert percentiles["p2"] == pytest.approx(25.0)
    assert percentiles["p3"] == pytest.approx(100.0)


def test_compress_percentile_is_identity_below_knee() -> None:
    assert _compress_percentile(74.0, 75.0, 0.40) == pytest.approx(74.0)
    assert _compress_percentile(75.0, 75.0, 0.40) == pytest.approx(75.0)


def test_compress_percentile_reduces_slope_above_knee() -> None:
    assert _compress_percentile(100.0, 80.0, 0.50) == pytest.approx(90.0)
    assert _compress_percentile(95.0, 85.0, 0.60) == pytest.approx(91.0)


def test_position_level_compression_override_takes_precedence_over_family_default() -> None:
    assert _apply_feature_compression("WR", "SKILL", "production", 100.0) == pytest.approx(87.0)
    assert _apply_feature_compression("RB", "SKILL", "production", 100.0) == pytest.approx(100.0)
    assert _apply_feature_compression("CB", "DB", "production", 100.0) == pytest.approx(82.5)
    assert _apply_feature_compression("S", "DB", "production", 100.0) == pytest.approx(88.0)
    assert _apply_feature_compression("OT", "OL", "athleticism", 100.0) == pytest.approx(83.75)


def test_blend_position_percentile_falls_back_for_zero_sample() -> None:
    blended, mode = _blend_position_percentile(
        exact_position_sample_size=0,
        exact_position_percentile=None,
        family_percentile=63.0,
    )

    assert blended == pytest.approx(63.0)
    assert mode == "family_fallback_zero_sample"


def test_resolve_missing_core_feature_is_auditable() -> None:
    result = resolve_missing_core_feature(
        family="SKILL",
        missing_feature="production",
        present_features=["athleticism", "experience"],
        base_weights={"production": 0.50, "athleticism": 0.30, "experience": 0.20},
    )

    assert result.rule_id == "skill_production_missing"
    assert result.shrinkage_loss_weight == pytest.approx(0.375)
    assert sum(result.redistributed_weights.values()) == pytest.approx(0.125)
    assert result.redistributed_weights["athleticism"] == pytest.approx(0.075)
    assert result.redistributed_weights["experience"] == pytest.approx(0.05)


def test_build_analytical_scores_treats_ol_missing_production_as_structural() -> None:
    players = [
        make_valid_player(
            player_name="Tackle One",
            position="OT",
            position_group="OL",
            school="Test U",
            source_player_slug="tackle-one",
        )
    ]
    analytics_inputs = [
        make_analytics_input(
            player_id=str(players[0]["player_id"]),
            experience=70.0,
            production=None,
            athleticism=80.0,
            consensus=60.0,
            nfl_grade=65.0,
        )
    ]

    result = build_analytical_scores(
        players,
        analytics_inputs,
        model_run_id="model_v2",
        model_version="base_score_v2",
        feature_set_version="v2",
        input_data_cutoff_date=utc_now_naive(),
    )

    assert not result.row_validation_errors
    assert result.analytical_scores[0]["missing_feature_count"] == 0
    assert result.diagnostics_rows[0]["missing_production"] is False
    assert result.diagnostics_rows[0]["production_component"] is None
    assert result.diagnostics_rows[0]["weighted_completeness"] == pytest.approx(1.0)


def test_effective_anchor_share_has_no_effect_below_threshold() -> None:
    assert _effective_anchor_share(0.62, ELITE_ANCHOR_THRESHOLD - 0.01) == pytest.approx(0.62)
    assert _effective_anchor_share(0.62, ELITE_ANCHOR_THRESHOLD) == pytest.approx(0.62)


def test_effective_anchor_share_increases_monotonically_above_threshold() -> None:
    low = _effective_anchor_share(0.62, 61.0)
    high = _effective_anchor_share(0.62, 65.0)
    assert low > 0.62
    assert high > low


def test_effective_anchor_share_clamps_at_cap() -> None:
    assert _effective_anchor_share(0.75, 90.0) == pytest.approx(ELITE_ANCHOR_SHARE_CAP)


def test_elite_anchor_parameters_remain_at_live_baseline_values() -> None:
    assert ELITE_ANCHOR_THRESHOLD == pytest.approx(58.0)
    assert ELITE_ANCHOR_ALPHA == pytest.approx(0.05)
    assert ELITE_ANCHOR_SHARE_CAP == pytest.approx(0.92)


def test_family_config_weights_match_weight_only_recalibration_pass() -> None:
    assert FAMILY_CONFIG["QB"] == {
        "production": pytest.approx(0.00),
        "athleticism": pytest.approx(0.00),
        "experience": pytest.approx(1.00),
        "anchor_share": pytest.approx(0.92),
    }
    assert FAMILY_CONFIG["SKILL"] == {
        "production": pytest.approx(0.42),
        "athleticism": pytest.approx(0.25),
        "experience": pytest.approx(0.33),
        "anchor_share": pytest.approx(0.64),
    }
    assert FAMILY_CONFIG["TE"] == {
        "production": pytest.approx(0.40),
        "athleticism": pytest.approx(0.35),
        "experience": pytest.approx(0.25),
        "anchor_share": pytest.approx(0.65),
    }
    assert FAMILY_CONFIG["LB"] == {
        "production": pytest.approx(0.25),
        "athleticism": pytest.approx(0.35),
        "experience": pytest.approx(0.40),
        "anchor_share": pytest.approx(0.79),
    }
    assert FAMILY_CONFIG["DB"] == {
        "production": pytest.approx(0.12),
        "athleticism": pytest.approx(0.50),
        "experience": pytest.approx(0.38),
        "anchor_share": pytest.approx(0.80),
    }
    assert FAMILY_CONFIG["OL"] == {
        "production": pytest.approx(0.00),
        "athleticism": pytest.approx(0.25),
        "experience": pytest.approx(0.75),
        "anchor_share": pytest.approx(0.84),
    }
    assert FAMILY_CONFIG["FRONT"] == {
        "production": pytest.approx(0.45),
        "athleticism": pytest.approx(0.25),
        "experience": pytest.approx(0.30),
        "anchor_share": pytest.approx(0.78),
    }


def test_unscouted_player_has_zero_scout_effect() -> None:
    player = make_valid_player(
        player_name="Receiver Scoutless",
        position="WR",
        position_group="SKILL",
        school="Test U",
        source_player_slug="receiver-scoutless",
    )
    analytics_inputs = [
        make_analytics_input(
            player_id=str(player["player_id"]),
            experience=70.0,
            production=75.0,
            athleticism=68.0,
            consensus=60.0,
            nfl_grade=62.0,
        )
    ]
    aggregated_scouts = [
        make_processed_scout_row(
            player_id=str(player["player_id"]),
            position="WR",
            has_scout_reports=False,
            coverage_status="unscouted",
            scout_report_count=0,
            unique_scout_count=0,
            avg_confidence_1_3=None,
            reliability_factor=0.0,
            scout_mean_score=None,
            scout_score_std=None,
            disagreement_penalty=None,
            scout_adjustment=None,
        )
    ]

    result = _build_with_scouts([player], analytics_inputs, aggregated_scouts)
    row = result.diagnostics_rows[0]
    assert row["scout_anchor_delta"] == pytest.approx(0.0)
    assert row["anchor_for_blend"] == pytest.approx(row["anchor_score"])
    assert row["effective_scout_weight"] == pytest.approx(0.0)
    assert row["scout_coverage_mult"] == pytest.approx(0.0)


def test_partially_scouted_player_gets_reduced_scout_effect() -> None:
    player = make_valid_player(
        player_name="Receiver Partial",
        position="WR",
        position_group="SKILL",
        school="Test U",
        source_player_slug="receiver-partial",
    )
    analytics_inputs = [
        make_analytics_input(
            player_id=str(player["player_id"]),
            experience=70.0,
            production=75.0,
            athleticism=68.0,
            consensus=60.0,
            nfl_grade=62.0,
        )
    ]
    full = make_processed_scout_row(
        player_id=str(player["player_id"]),
        position="WR",
        coverage_status="scouted",
        scout_mean_score=0.92,
    )
    partial = make_processed_scout_row(
        player_id=str(player["player_id"]),
        position="WR",
        coverage_status="partially_scouted",
        scout_mean_score=0.92,
    )

    full_row = _build_with_scouts([player], analytics_inputs, [full]).diagnostics_rows[0]
    partial_row = _build_with_scouts([player], analytics_inputs, [partial]).diagnostics_rows[0]
    assert abs(float(partial_row["scout_anchor_delta"])) < abs(float(full_row["scout_anchor_delta"]))
    assert partial_row["scout_coverage_mult"] == pytest.approx(0.55)


def test_one_scout_player_gets_reduced_scout_effect() -> None:
    player = make_valid_player(
        player_name="Receiver Solo",
        position="WR",
        position_group="SKILL",
        school="Test U",
        source_player_slug="receiver-solo",
    )
    analytics_inputs = [
        make_analytics_input(
            player_id=str(player["player_id"]),
            experience=70.0,
            production=75.0,
            athleticism=68.0,
            consensus=60.0,
            nfl_grade=62.0,
        )
    ]
    multi = make_processed_scout_row(
        player_id=str(player["player_id"]),
        position="WR",
        unique_scout_count=2,
        scout_report_count=3,
        scout_mean_score=0.92,
    )
    solo = make_processed_scout_row(
        player_id=str(player["player_id"]),
        position="WR",
        unique_scout_count=1,
        scout_report_count=1,
        scout_mean_score=0.92,
    )

    multi_row = _build_with_scouts([player], analytics_inputs, [multi]).diagnostics_rows[0]
    solo_row = _build_with_scouts([player], analytics_inputs, [solo]).diagnostics_rows[0]
    assert abs(float(solo_row["scout_anchor_delta"])) < abs(float(multi_row["scout_anchor_delta"]))
    assert solo_row["scout_unique_scout_mult"] == pytest.approx(0.60)


def test_disagreement_penalty_reduces_scout_movement() -> None:
    player = make_valid_player(
        player_name="Receiver Penalty",
        position="WR",
        position_group="SKILL",
        school="Test U",
        source_player_slug="receiver-penalty",
    )
    analytics_inputs = [
        make_analytics_input(
            player_id=str(player["player_id"]),
            experience=70.0,
            production=75.0,
            athleticism=68.0,
            consensus=60.0,
            nfl_grade=62.0,
        )
    ]
    high = make_processed_scout_row(
        player_id=str(player["player_id"]),
        position="WR",
        disagreement_penalty=1.0,
        scout_mean_score=0.92,
    )
    low = make_processed_scout_row(
        player_id=str(player["player_id"]),
        position="WR",
        disagreement_penalty=0.50,
        scout_mean_score=0.92,
    )

    high_row = _build_with_scouts([player], analytics_inputs, [high]).diagnostics_rows[0]
    low_row = _build_with_scouts([player], analytics_inputs, [low]).diagnostics_rows[0]
    assert abs(float(low_row["scout_anchor_delta"])) < abs(float(high_row["scout_anchor_delta"]))


def test_support_mismatch_reduces_scout_movement() -> None:
    player = make_valid_player(
        player_name="Support Case",
        position="WR",
        position_group="SKILL",
        school="Test U",
        source_player_slug="support-case",
    )
    analytics_inputs = [
        make_analytics_input(
            player_id=str(player["player_id"]),
            experience=50.0,
            production=90.0,
            athleticism=85.0,
            consensus=70.0,
            nfl_grade=68.0,
        )
    ]
    supporting = make_processed_scout_row(
        player_id=str(player["player_id"]),
        position="WR",
        scout_mean_score=0.90,
        disagreement_penalty=1.0,
        reliability_factor=1.0,
    )
    mismatching = make_processed_scout_row(
        player_id=str(player["player_id"]),
        position="WR",
        scout_mean_score=0.20,
        disagreement_penalty=1.0,
        reliability_factor=1.0,
    )

    supporting_row = _build_with_scouts([player], analytics_inputs, [supporting]).diagnostics_rows[0]
    mismatching_row = _build_with_scouts([player], analytics_inputs, [mismatching]).diagnostics_rows[0]
    assert supporting_row["scout_support_mult"] == pytest.approx(1.0)
    assert mismatching_row["scout_support_mult"] == pytest.approx(0.55)
    assert float(mismatching_row["effective_scout_weight"]) < float(supporting_row["effective_scout_weight"])


def test_scout_delta_cap_clamps_large_anchor_adjustment() -> None:
    player = make_valid_player(
        player_name="Quarterback Cap",
        position="QB",
        position_group="QB",
        school="Test U",
        source_player_slug="quarterback-cap",
    )
    analytics_inputs = [
        make_analytics_input(
            player_id=str(player["player_id"]),
            experience=80.0,
            production=20.0,
            athleticism=20.0,
            consensus=30.0,
            nfl_grade=30.0,
        )
    ]
    aggregated_scouts = [
        make_processed_scout_row(
            player_id=str(player["player_id"]),
            position="QB",
            scout_mean_score=1.0,
            disagreement_penalty=1.0,
            reliability_factor=1.0,
        )
    ]

    row = _build_with_scouts([player], analytics_inputs, aggregated_scouts).diagnostics_rows[0]
    assert row["scout_delta_capped"] is True
    assert row["effective_scout_delta_cap"] == pytest.approx(9.0)
    assert row["scout_anchor_delta"] == pytest.approx(9.0)


def test_elite_anchor_share_still_uses_original_anchor_score() -> None:
    player = make_valid_player(
        player_name="Quarterback Rescue",
        position="QB",
        position_group="QB",
        school="Test U",
        source_player_slug="quarterback-rescue",
    )
    analytics_inputs = [
        make_analytics_input(
            player_id=str(player["player_id"]),
            experience=80.0,
            production=20.0,
            athleticism=20.0,
            consensus=80.0,
            nfl_grade=80.0,
        )
    ]
    aggregated_scouts = [
        make_processed_scout_row(
            player_id=str(player["player_id"]),
            position="QB",
            scout_mean_score=0.10,
            disagreement_penalty=1.0,
            reliability_factor=1.0,
        )
    ]

    row = _build_with_scouts([player], analytics_inputs, aggregated_scouts).diagnostics_rows[0]
    assert row["anchor_score"] == pytest.approx(80.0)
    assert row["effective_anchor_share"] == pytest.approx(ELITE_ANCHOR_SHARE_CAP)
    assert row["anchor_for_blend"] < row["anchor_score"]


def test_scout_layer_uses_position_specific_override_keys() -> None:
    players = [
        make_valid_player(player_name="Corner Key", position="CB", position_group="DB", school="Test U", source_player_slug="corner-key"),
        make_valid_player(player_name="Safety Key", position="S", position_group="DB", school="Test U", source_player_slug="safety-key"),
        make_valid_player(player_name="Tackle Key", position="OT", position_group="OL", school="Test U", source_player_slug="tackle-key"),
        make_valid_player(player_name="Guard Key", position="IOL", position_group="OL", school="Test U", source_player_slug="guard-key"),
    ]
    analytics_inputs = [
        make_analytics_input(player_id=str(player["player_id"]), experience=70.0, production=70.0, athleticism=70.0, consensus=60.0, nfl_grade=62.0)
        for player in players
    ]
    aggregated_scouts = [
        make_processed_scout_row(player_id=str(players[0]["player_id"]), position="CB", scout_mean_score=0.80),
        make_processed_scout_row(player_id=str(players[1]["player_id"]), position="S", scout_mean_score=0.80),
        make_processed_scout_row(player_id=str(players[2]["player_id"]), position="OT", scout_mean_score=0.80),
        make_processed_scout_row(player_id=str(players[3]["player_id"]), position="IOL", scout_mean_score=0.80),
    ]

    result = _build_with_scouts(players, analytics_inputs, aggregated_scouts)
    by_id = {row["player_id"]: row for row in result.diagnostics_rows}
    assert by_id[str(players[0]["player_id"])]["scout_layer_key"] == "CB"
    assert by_id[str(players[1]["player_id"])]["scout_layer_key"] == "S"
    assert by_id[str(players[2]["player_id"])]["scout_layer_key"] == "OT"
    assert by_id[str(players[3]["player_id"])]["scout_layer_key"] == "IOL"


def test_qb_directional_scout_layer_keeps_stronger_anchor_qb_above_evidence_heavier_peer() -> None:
    players = [
        make_valid_player(player_name="Fernando Proxy", position="QB", position_group="QB", school="Test U", source_player_slug="fernando-proxy"),
        make_valid_player(player_name="Carson Proxy", position="QB", position_group="QB", school="Test U", source_player_slug="carson-proxy"),
    ]
    analytics_inputs = [
        make_analytics_input(player_id=str(players[0]["player_id"]), experience=85.0, production=40.0, athleticism=40.0, consensus=72.0, nfl_grade=72.0),
        make_analytics_input(player_id=str(players[1]["player_id"]), experience=65.0, production=95.0, athleticism=95.0, consensus=45.0, nfl_grade=45.0),
    ]
    aggregated_scouts = [
        make_processed_scout_row(player_id=str(players[0]["player_id"]), position="QB", scout_mean_score=0.86, disagreement_penalty=1.0, reliability_factor=1.0),
        make_processed_scout_row(player_id=str(players[1]["player_id"]), position="QB", scout_mean_score=0.40, disagreement_penalty=1.0, reliability_factor=1.0),
    ]

    result = _build_with_scouts(players, analytics_inputs, aggregated_scouts)
    ranks = {row["player_id"]: row["base_rank"] for row in result.analytical_scores}
    assert ranks[str(players[0]["player_id"])] < ranks[str(players[1]["player_id"])]


def test_lb_directional_scout_layer_favors_anchor_and_athletic_profile_over_thin_pool_production() -> None:
    players = [
        make_valid_player(player_name="LB Anchor", position="LB", position_group="LB", school="Test U", source_player_slug="lb-anchor"),
        make_valid_player(player_name="LB Producer", position="LB", position_group="LB", school="Test U", source_player_slug="lb-producer"),
    ]
    analytics_inputs = [
        make_analytics_input(player_id=str(players[0]["player_id"]), experience=75.0, production=50.0, athleticism=90.0, consensus=68.0, nfl_grade=68.0),
        make_analytics_input(player_id=str(players[1]["player_id"]), experience=70.0, production=95.0, athleticism=45.0, consensus=52.0, nfl_grade=52.0),
    ]
    aggregated_scouts = [
        make_processed_scout_row(player_id=str(players[0]["player_id"]), position="LB", scout_mean_score=0.84, disagreement_penalty=1.0, reliability_factor=1.0),
        make_processed_scout_row(player_id=str(players[1]["player_id"]), position="LB", scout_mean_score=0.56, disagreement_penalty=1.0, reliability_factor=1.0),
    ]

    result = _build_with_scouts(players, analytics_inputs, aggregated_scouts)
    ranks = {row["player_id"]: row["base_rank"] for row in result.analytical_scores}
    assert ranks[str(players[0]["player_id"])] < ranks[str(players[1]["player_id"])]


def test_ot_directional_scout_layer_lifts_high_anchor_tackle_over_evidence_inflated_peer() -> None:
    players = [
        make_valid_player(player_name="OT Bluechip", position="OT", position_group="OL", school="Test U", source_player_slug="ot-bluechip"),
        make_valid_player(player_name="OT Inflated", position="OT", position_group="OL", school="Test U", source_player_slug="ot-inflated"),
    ]
    analytics_inputs = [
        make_analytics_input(player_id=str(players[0]["player_id"]), experience=72.0, production=None, athleticism=40.0, consensus=72.0, nfl_grade=72.0),
        make_analytics_input(player_id=str(players[1]["player_id"]), experience=88.0, production=None, athleticism=95.0, consensus=56.0, nfl_grade=56.0),
    ]
    aggregated_scouts = [
        make_processed_scout_row(player_id=str(players[0]["player_id"]), position="OT", scout_mean_score=0.88, disagreement_penalty=1.0, reliability_factor=1.0),
        make_processed_scout_row(player_id=str(players[1]["player_id"]), position="OT", scout_mean_score=0.52, disagreement_penalty=1.0, reliability_factor=1.0),
    ]

    result = _build_with_scouts(players, analytics_inputs, aggregated_scouts)
    ranks = {row["player_id"]: row["base_rank"] for row in result.analytical_scores}
    assert ranks[str(players[0]["player_id"])] < ranks[str(players[1]["player_id"])]


def test_te_directional_scout_layer_cools_athletic_outlier_without_strong_support() -> None:
    players = [
        make_valid_player(player_name="TE Athletic", position="TE", position_group="SKILL", school="Test U", source_player_slug="te-athletic"),
        make_valid_player(player_name="TE Complete", position="TE", position_group="SKILL", school="Test U", source_player_slug="te-complete"),
    ]
    analytics_inputs = [
        make_analytics_input(player_id=str(players[0]["player_id"]), experience=70.0, production=65.0, athleticism=95.0, consensus=55.0, nfl_grade=55.0),
        make_analytics_input(player_id=str(players[1]["player_id"]), experience=75.0, production=72.0, athleticism=72.0, consensus=66.0, nfl_grade=66.0),
    ]
    aggregated_scouts = [
        make_processed_scout_row(player_id=str(players[0]["player_id"]), position="TE", scout_mean_score=0.50, disagreement_penalty=1.0, reliability_factor=1.0),
        make_processed_scout_row(player_id=str(players[1]["player_id"]), position="TE", scout_mean_score=0.82, disagreement_penalty=1.0, reliability_factor=1.0),
    ]

    result = _build_with_scouts(players, analytics_inputs, aggregated_scouts)
    ranks = {row["player_id"]: row["base_rank"] for row in result.analytical_scores}
    assert ranks[str(players[1]["player_id"])] < ranks[str(players[0]["player_id"])]


def test_build_analytical_scores_uses_consensus_only_in_anchor_score() -> None:
    players = [
        make_valid_player(
            player_name="Receiver A",
            position="WR",
            position_group="SKILL",
            school="Test U",
            source_player_slug="receiver-a",
        ),
        make_valid_player(
            player_name="Receiver B",
            position="WR",
            position_group="SKILL",
            school="Test U",
            source_player_slug="receiver-b",
        ),
    ]
    shared = {
        "experience": 70.0,
        "production": 80.0,
        "athleticism": 75.0,
        "nfl_grade": 60.0,
    }
    analytics_inputs = [
        make_analytics_input(player_id=str(players[0]["player_id"]), consensus=10.0, **shared),
        make_analytics_input(player_id=str(players[1]["player_id"]), consensus=90.0, **shared),
    ]

    result = build_analytical_scores(
        players,
        analytics_inputs,
        model_run_id="model_v2",
        model_version="base_score_v2",
        feature_set_version="v2",
        input_data_cutoff_date=utc_now_naive(),
    )

    row_a = next(row for row in result.diagnostics_rows if row["player_id"] == players[0]["player_id"])
    row_b = next(row for row in result.diagnostics_rows if row["player_id"] == players[1]["player_id"])
    assert row_a["core_evidence_score"] == pytest.approx(row_b["core_evidence_score"])
    assert row_a["position_score_index"] == pytest.approx(row_b["position_score_index"])
    assert row_a["anchor_score"] != pytest.approx(row_b["anchor_score"])


def test_build_analytical_scores_keeps_db_production_exact_position_but_compresses_component() -> None:
    players = [
        make_valid_player(
            player_name="Corner A",
            position="CB",
            position_group="DB",
            school="Test U",
            source_player_slug="corner-a",
        ),
        make_valid_player(
            player_name="Corner B",
            position="CB",
            position_group="DB",
            school="Test U",
            source_player_slug="corner-b",
        ),
        make_valid_player(
            player_name="Safety A",
            position="S",
            position_group="DB",
            school="Test U",
            source_player_slug="safety-a",
        ),
        make_valid_player(
            player_name="Safety B",
            position="S",
            position_group="DB",
            school="Test U",
            source_player_slug="safety-b",
        ),
    ]
    analytics_inputs = [
        make_analytics_input(player_id=str(players[0]["player_id"]), experience=70.0, production=90.0, athleticism=50.0, consensus=50.0, nfl_grade=52.0),
        make_analytics_input(player_id=str(players[1]["player_id"]), experience=70.0, production=10.0, athleticism=50.0, consensus=50.0, nfl_grade=52.0),
        make_analytics_input(player_id=str(players[2]["player_id"]), experience=70.0, production=20.0, athleticism=50.0, consensus=50.0, nfl_grade=52.0),
        make_analytics_input(player_id=str(players[3]["player_id"]), experience=70.0, production=10.0, athleticism=50.0, consensus=50.0, nfl_grade=52.0),
    ]

    result = build_analytical_scores(
        players,
        analytics_inputs,
        model_run_id="model_v2",
        model_version="base_score_v2",
        feature_set_version="v2",
        input_data_cutoff_date=utc_now_naive(),
    )

    cb_row = next(row for row in result.diagnostics_rows if row["player_id"] == players[0]["player_id"])
    s_row = next(row for row in result.diagnostics_rows if row["player_id"] == players[2]["player_id"])
    assert cb_row["production_percentile_raw"] == pytest.approx(100.0)
    assert s_row["production_percentile_raw"] == pytest.approx(100.0)
    assert cb_row["production_component"] == pytest.approx(82.5)
    assert s_row["production_component"] == pytest.approx(88.0)


def test_build_analytical_scores_applies_wr_production_compression_but_not_rb() -> None:
    players = [
        make_valid_player(
            player_name="Wideout A",
            position="WR",
            position_group="SKILL",
            school="Test U",
            source_player_slug="wideout-a",
        ),
        make_valid_player(
            player_name="Wideout B",
            position="WR",
            position_group="SKILL",
            school="Test U",
            source_player_slug="wideout-b",
        ),
        make_valid_player(
            player_name="Runner A",
            position="RB",
            position_group="SKILL",
            school="Test U",
            source_player_slug="runner-a",
        ),
        make_valid_player(
            player_name="Runner B",
            position="RB",
            position_group="SKILL",
            school="Test U",
            source_player_slug="runner-b",
        ),
    ]
    analytics_inputs = [
        make_analytics_input(player_id=str(players[0]["player_id"]), experience=60.0, production=90.0, athleticism=50.0, consensus=52.0, nfl_grade=54.0),
        make_analytics_input(player_id=str(players[1]["player_id"]), experience=60.0, production=10.0, athleticism=50.0, consensus=52.0, nfl_grade=54.0),
        make_analytics_input(player_id=str(players[2]["player_id"]), experience=60.0, production=90.0, athleticism=50.0, consensus=52.0, nfl_grade=54.0),
        make_analytics_input(player_id=str(players[3]["player_id"]), experience=60.0, production=10.0, athleticism=50.0, consensus=52.0, nfl_grade=54.0),
    ]

    result = build_analytical_scores(
        players,
        analytics_inputs,
        model_run_id="model_v2",
        model_version="base_score_v2",
        feature_set_version="v2",
        input_data_cutoff_date=utc_now_naive(),
    )

    wr_row = next(row for row in result.diagnostics_rows if row["player_id"] == players[0]["player_id"])
    rb_row = next(row for row in result.diagnostics_rows if row["player_id"] == players[2]["player_id"])
    assert wr_row["production_percentile_raw"] == pytest.approx(100.0)
    assert rb_row["production_percentile_raw"] == pytest.approx(100.0)
    assert wr_row["production_component"] == pytest.approx(87.0)
    assert rb_row["production_component"] == pytest.approx(100.0)


def test_compression_behavior_matches_consensus_outlier_normalization_pass() -> None:
    assert _apply_feature_compression("WR", "SKILL", "production", 100.0) == pytest.approx(87.0)
    assert _apply_feature_compression("CB", "DB", "production", 100.0) == pytest.approx(82.5)
    assert _apply_feature_compression("S", "DB", "production", 100.0) == pytest.approx(88.0)
    assert _apply_feature_compression("TE", "TE", "athleticism", 100.0) == pytest.approx(91.75)
    assert _apply_feature_compression("WR", "SKILL", "athleticism", 100.0) == pytest.approx(100.0)
    assert _apply_feature_compression("LB", "LB", "production", 100.0) == pytest.approx(88.0)
    assert _apply_feature_compression("OT", "OL", "athleticism", 100.0) == pytest.approx(83.75)


def test_skill_anchor_share_is_applied_in_weight_only_recalibration() -> None:
    players = [
        make_valid_player(
            player_name="Receiver One",
            position="WR",
            position_group="SKILL",
            school="Test U",
            source_player_slug="receiver-one",
        ),
        make_valid_player(
            player_name="Receiver Two",
            position="WR",
            position_group="SKILL",
            school="Test U",
            source_player_slug="receiver-two",
        ),
    ]
    analytics_inputs = [
        make_analytics_input(
            player_id=str(players[0]["player_id"]),
            experience=80.0,
            production=90.0,
            athleticism=70.0,
            consensus=60.0,
            nfl_grade=62.0,
        ),
        make_analytics_input(
            player_id=str(players[1]["player_id"]),
            experience=60.0,
            production=50.0,
            athleticism=55.0,
            consensus=58.0,
            nfl_grade=60.0,
        ),
    ]

    result = build_analytical_scores(
        players,
        analytics_inputs,
        model_run_id="model_v2",
        model_version="base_score_v2",
        feature_set_version="v2",
        input_data_cutoff_date=utc_now_naive(),
    )

    row = next(d for d in result.diagnostics_rows if d["player_id"] == players[0]["player_id"])
    assert row["anchor_share"] == pytest.approx(0.64)


def test_build_analytical_scores_emits_valid_rows_and_supports_board_builder() -> None:
    players = [
        make_valid_player(
            player_name="Edge A",
            position="EDGE",
            position_group="DL",
            school="Test U",
            source_player_slug="edge-a",
        ),
        make_valid_player(
            player_name="Quarterback A",
            position="QB",
            position_group="QB",
            school="Test U",
            source_player_slug="qb-a",
        ),
    ]
    analytics_inputs = [
        make_analytics_input(player_id=str(players[0]["player_id"]), experience=65.0, production=88.0, athleticism=82.0, consensus=75.0, nfl_grade=70.0),
        make_analytics_input(player_id=str(players[1]["player_id"]), experience=90.0, production=78.0, athleticism=68.0, consensus=60.0, nfl_grade=62.0),
    ]

    result = build_analytical_scores(
        players,
        analytics_inputs,
        model_run_id="model_v2",
        model_version="base_score_v2",
        feature_set_version="v2",
        input_data_cutoff_date=utc_now_naive(),
    )

    validate_analytical_scores(result.analytical_scores)
    board = build_final_board(
        players=players,
        analytical_scores=result.analytical_scores,
        aggregated_scouts=None,
        board_run_id="board_v2",
        board_version="v2",
        model_run_id="model_v2",
        aggregation_run_id=None,
        created_at=utc_now_naive(),
    )

    assert len(board) == 2
    assert {row["player_id"] for row in board} == {players[0]["player_id"], players[1]["player_id"]}


def test_qb_anchor_share_is_applied_in_closest_feasible_qb_recalibration() -> None:
    players = [
        make_valid_player(
            player_name="Quarterback One",
            position="QB",
            position_group="QB",
            school="Test U",
            source_player_slug="quarterback-one",
        ),
        make_valid_player(
            player_name="Quarterback Two",
            position="QB",
            position_group="QB",
            school="Test U",
            source_player_slug="quarterback-two",
        ),
    ]
    analytics_inputs = [
        make_analytics_input(
            player_id=str(players[0]["player_id"]),
            experience=80.0,
            production=90.0,
            athleticism=70.0,
            consensus=60.0,
            nfl_grade=62.0,
        ),
        make_analytics_input(
            player_id=str(players[1]["player_id"]),
            experience=60.0,
            production=50.0,
            athleticism=55.0,
            consensus=58.0,
            nfl_grade=60.0,
        ),
    ]

    result = build_analytical_scores(
        players,
        analytics_inputs,
        model_run_id="model_v2",
        model_version="base_score_v2",
        feature_set_version="v2",
        input_data_cutoff_date=utc_now_naive(),
    )

    row = next(d for d in result.diagnostics_rows if d["player_id"] == players[0]["player_id"])
    assert row["anchor_share"] == pytest.approx(0.92)


def test_build_analytical_scores_writes_artifacts_and_reports_row_errors_separately(tmp_path) -> None:
    players = [
        make_valid_player(
            player_name="Bad Receiver",
            position="WR",
            position_group="SKILL",
            school="Test U",
            source_player_slug="bad-receiver",
        )
    ]
    analytics_inputs = [
        make_analytics_input(
            player_id=str(players[0]["player_id"]),
            experience=60.0,
            production=50.0,
            athleticism=55.0,
            consensus=None,
            nfl_grade=None,
        )
    ]

    result = build_analytical_scores(
        players,
        analytics_inputs,
        model_run_id="model_v2",
        model_version="base_score_v2",
        feature_set_version="v2",
        input_data_cutoff_date=utc_now_naive(),
        artifact_dir=tmp_path,
    )

    assert result.analytical_scores == []
    assert result.row_validation_errors
    assert any(failure["code"] == "row_validation_errors_present" for failure in result.acceptance_failures)
    assert any(failure["code"] == "no_valid_rows_scored" for failure in result.acceptance_failures)
    assert (tmp_path / "analytical_score_diagnostics.csv").exists()
    assert (tmp_path / "analytical_validation_summary.json").exists()

    with (tmp_path / "analytical_score_diagnostics.csv").open(newline="", encoding="utf-8") as handle:
        rows = list(csv.reader(handle))
    assert len(rows) == 1

    summary = json.loads((tmp_path / "analytical_validation_summary.json").read_text(encoding="utf-8"))
    assert summary["row_validation_errors"]
    assert summary["valid_row_count"] == 0
    assert summary["invalid_row_count"] == 1
    assert summary["is_promotable"] is False
    assert any(failure["code"] == "row_validation_errors_present" for failure in summary["acceptance_failures"])
    assert any(failure["code"] == "no_valid_rows_scored" for failure in summary["acceptance_failures"])


def test_build_analytical_scores_reports_invalid_player_rows_structurally(tmp_path) -> None:
    players = [
        {
            "player_id": "bad_player_id",
            "draft_cycle": 2026,
            "player_name": "Bad Player",
            "first_name": "Bad",
            "last_name": "Player",
            "display_name": "Bad Player, XX, Test U",
            "position": "XX",
            "position_group": "SKILL",
            "school": "Test U",
            "conference": "Test",
            "academic_class": "SR",
            "height_in": 74.0,
            "weight_lbs": 210.0,
            "arm_length_in": 32.0,
            "hand_size_in": 9.0,
            "is_active_player": True,
            "source_player_slug": "bad-player",
            "created_at": utc_now_naive(),
            "updated_at": utc_now_naive(),
        }
    ]
    analytics_inputs = [
        make_analytics_input(
            player_id="bad_player_id",
            experience=60.0,
            production=50.0,
            athleticism=55.0,
            consensus=40.0,
            nfl_grade=45.0,
        )
    ]

    result = build_analytical_scores(
        players,
        analytics_inputs,
        model_run_id="model_v2",
        model_version="base_score_v2",
        feature_set_version="v2",
        input_data_cutoff_date=utc_now_naive(),
        artifact_dir=tmp_path,
    )

    assert result.analytical_scores == []
    assert any(error["code"] == "invalid_player_position" for error in result.row_validation_errors)
    assert any(failure["code"] == "row_validation_errors_present" for failure in result.acceptance_failures)
    assert any(failure["code"] == "no_valid_rows_scored" for failure in result.acceptance_failures)
    assert (tmp_path / "analytical_score_diagnostics.csv").exists()
    assert (tmp_path / "analytical_validation_summary.json").exists()


def test_build_analytical_scores_scores_valid_rows_in_mixed_batch_and_writes_partial_diagnostics(tmp_path) -> None:
    players = [
        make_valid_player(
            player_name="Receiver Good",
            position="WR",
            position_group="SKILL",
            school="Test U",
            source_player_slug="receiver-good",
        ),
        make_valid_player(
            player_name="Receiver Bad",
            position="WR",
            position_group="SKILL",
            school="Test U",
            source_player_slug="receiver-bad",
        ),
    ]
    analytics_inputs = [
        make_analytics_input(
            player_id=str(players[0]["player_id"]),
            experience=70.0,
            production=75.0,
            athleticism=72.0,
            consensus=65.0,
            nfl_grade=68.0,
        ),
        make_analytics_input(
            player_id=str(players[1]["player_id"]),
            experience=60.0,
            production=55.0,
            athleticism=50.0,
            consensus=None,
            nfl_grade=None,
        ),
    ]

    result = build_analytical_scores(
        players,
        analytics_inputs,
        model_run_id="model_v2",
        model_version="base_score_v2",
        feature_set_version="v2",
        input_data_cutoff_date=utc_now_naive(),
        artifact_dir=tmp_path,
    )

    assert len(result.analytical_scores) == 1
    assert result.analytical_scores[0]["player_id"] == players[0]["player_id"]
    assert len(result.diagnostics_rows) == 1
    assert result.diagnostics_rows[0]["player_id"] == players[0]["player_id"]
    assert any(error["code"] == "missing_anchor_inputs" for error in result.row_validation_errors)
    assert result.validation_summary["valid_row_count"] == 1
    assert result.validation_summary["invalid_row_count"] == 1
    assert result.validation_summary["is_promotable"] is False
    assert any(failure["code"] == "row_validation_errors_present" for failure in result.acceptance_failures)

    with (tmp_path / "analytical_score_diagnostics.csv").open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    assert len(rows) == 1
    assert rows[0]["player_id"] == players[0]["player_id"]


def test_build_analytical_scores_filters_invalid_player_rows_but_scores_valid_players() -> None:
    valid_player = make_valid_player(
        player_name="Receiver Good",
        position="WR",
        position_group="SKILL",
        school="Test U",
        source_player_slug="receiver-good-players",
    )
    invalid_player = {
        **valid_player,
        "player_id": "invalid-player-id",
        "player_name": "Bad Player",
        "display_name": "Bad Player, XX, Test U",
        "position": "XX",
        "source_player_slug": "bad-player-filtered",
    }
    players = [valid_player, invalid_player]
    analytics_inputs = [
        make_analytics_input(
            player_id=str(valid_player["player_id"]),
            experience=70.0,
            production=75.0,
            athleticism=72.0,
            consensus=65.0,
            nfl_grade=68.0,
        ),
        make_analytics_input(
            player_id="invalid-player-id",
            experience=60.0,
            production=55.0,
            athleticism=50.0,
            consensus=45.0,
            nfl_grade=48.0,
        ),
    ]

    result = build_analytical_scores(
        players,
        analytics_inputs,
        model_run_id="model_v2",
        model_version="base_score_v2",
        feature_set_version="v2",
        input_data_cutoff_date=utc_now_naive(),
    )

    assert len(result.analytical_scores) == 1
    assert result.analytical_scores[0]["player_id"] == valid_player["player_id"]
    assert any(error["code"] == "invalid_player_position" for error in result.row_validation_errors)
    assert any(error["code"] == "unknown_player_id" for error in result.row_validation_errors)
    assert result.validation_summary["valid_row_count"] == 1
    assert result.validation_summary["invalid_row_count"] == 2
    assert result.validation_summary["is_promotable"] is False


def test_build_analytical_scores_can_report_run_level_acceptance_failures() -> None:
    players = [
        make_valid_player(
            player_name=f"Receiver {idx:02d}",
            position="WR",
            position_group="SKILL",
            school="Test U",
            source_player_slug=f"receiver-{idx}",
        )
        for idx in range(12)
    ]
    analytics_inputs = [
        make_analytics_input(
            player_id=str(players[idx]["player_id"]),
            experience=float(40 + idx),
            production=float(40 + idx),
            athleticism=float(40 + idx),
            consensus=float(40 + idx),
            nfl_grade=float(40 + idx),
        )
        for idx in range(12)
    ]

    result = build_analytical_scores(
        players,
        analytics_inputs,
        model_run_id="model_v2",
        model_version="base_score_v2",
        feature_set_version="v2",
        input_data_cutoff_date=utc_now_naive(),
    )

    assert result.row_validation_errors == []
    assert result.acceptance_failures
    assert result.validation_summary["acceptance_failures"] == result.acceptance_failures


def test_build_analytical_scores_uses_explicit_proxy_baseline_for_middle_board_checks() -> None:
    players = [
        make_valid_player(
            player_name=f"Receiver {idx:02d}",
            position="WR",
            position_group="SKILL",
            school="Test U",
            source_player_slug=f"receiver-baseline-{idx}",
        )
        for idx in range(12)
    ]
    analytics_inputs = [
        make_analytics_input(
            player_id=str(player["player_id"]),
            experience=60.0,
            production=60.0,
            athleticism=60.0,
            consensus=60.0,
            nfl_grade=60.0,
        )
        for player in players
    ]
    proxy_baseline_scores = [
        {"player_id": str(player["player_id"]), "base_score": float(100 - idx)}
        for idx, player in enumerate(players)
    ]

    result = build_analytical_scores(
        players,
        analytics_inputs,
        model_run_id="model_v2",
        model_version="base_score_v2",
        feature_set_version="v2",
        input_data_cutoff_date=utc_now_naive(),
        proxy_baseline_scores=proxy_baseline_scores,
    )

    assert result.validation_summary["proxy_baseline_supplied"] is True
    assert "proxy_baseline" in result.validation_summary["middle_board_spread_metrics"]
    assert any(
        failure["code"] == "middle_board_span_not_improved"
        for failure in result.acceptance_failures
    )


def test_model_uncertainty_matches_documented_formula() -> None:
    players = [
        make_valid_player(
            player_name="Defensive Back A",
            position="CB",
            position_group="DB",
            school="Test U",
            source_player_slug="db-a",
        ),
        make_valid_player(
            player_name="Defensive Back B",
            position="CB",
            position_group="DB",
            school="Test U",
            source_player_slug="db-b",
        ),
    ]
    analytics_inputs = [
        make_analytics_input(player_id=str(players[0]["player_id"]), experience=90.0, production=70.0, athleticism=80.0, consensus=80.0, nfl_grade=85.0),
        make_analytics_input(player_id=str(players[1]["player_id"]), experience=50.0, production=None, athleticism=60.0, consensus=55.0, nfl_grade=58.0),
    ]

    result = build_analytical_scores(
        players,
        analytics_inputs,
        model_run_id="model_v2",
        model_version="base_score_v2",
        feature_set_version="v2",
        input_data_cutoff_date=utc_now_naive(),
    )

    row = next(d for d in result.diagnostics_rows if d["player_id"] == players[1]["player_id"])
    expected = min(
        1.0,
        (0.60 * (1.0 - float(row["weighted_completeness"])))
        + (0.40 * min(1.0, float(row["shrinkage_amount"]) / 20.0)),
    )
    analytical_row = next(r for r in result.analytical_scores if r["player_id"] == players[1]["player_id"])
    assert analytical_row["model_uncertainty"] == pytest.approx(expected)


def test_analytical_tie_break_order_is_explicit_and_deterministic() -> None:
    rows = [
        {
            "player_id": "b",
            "player_name": "Bravo",
            "base_score_v2": 80.0,
            "base_score_v2_pre_scale": 79.0,
            "core_evidence_score": 70.0,
            "anchor_score": 60.0,
        },
        {
            "player_id": "a",
            "player_name": "Alpha",
            "base_score_v2": 80.0,
            "base_score_v2_pre_scale": 79.0,
            "core_evidence_score": 70.0,
            "anchor_score": 60.0,
        },
    ]

    ordered = sorted(rows, key=_analytical_rank_sort_key)
    assert [row["player_id"] for row in ordered] == ["a", "b"]


@pytest.mark.parametrize(
    ("position", "position_group", "source_slug_prefix", "high_kwargs", "thin_kwargs"),
    [
        (
            "OT",
            "OL",
            "ol",
            {"experience": 95.0, "production": None, "athleticism": 10.0, "consensus": 72.0, "nfl_grade": 74.0},
            {"experience": 40.0, "production": None, "athleticism": 90.0, "consensus": 45.0, "nfl_grade": 47.0},
        ),
        (
            "LB",
            "LB",
            "lb",
            {"experience": 30.0, "production": 10.0, "athleticism": 20.0, "consensus": 72.0, "nfl_grade": 74.0},
            {"experience": 70.0, "production": 90.0, "athleticism": 40.0, "consensus": 45.0, "nfl_grade": 47.0},
        ),
        (
            "CB",
            "DB",
            "db",
            {"experience": 45.0, "production": 20.0, "athleticism": 20.0, "consensus": 72.0, "nfl_grade": 74.0},
            {"experience": 70.0, "production": 95.0, "athleticism": 30.0, "consensus": 45.0, "nfl_grade": 47.0},
        ),
        (
            "EDGE",
            "DL",
            "front",
            {"experience": 30.0, "production": 10.0, "athleticism": 10.0, "consensus": 72.0, "nfl_grade": 74.0},
            {"experience": 70.0, "production": 95.0, "athleticism": 95.0, "consensus": 45.0, "nfl_grade": 47.0},
        ),
    ],
)
def test_scoped_family_tuning_promotes_high_anchor_and_cools_thin_pool_leader(
    position: str,
    position_group: str,
    source_slug_prefix: str,
    high_kwargs: dict[str, float | None],
    thin_kwargs: dict[str, float | None],
) -> None:
    players = [
        make_valid_player(
            player_name="High Anchor",
            position=position,
            position_group=position_group,
            school="Test U",
            source_player_slug=f"{source_slug_prefix}-high-anchor",
        ),
        make_valid_player(
            player_name="Thin Pool Leader",
            position=position,
            position_group=position_group,
            school="Test U",
            source_player_slug=f"{source_slug_prefix}-thin-pool",
        ),
        make_valid_player(
            player_name="Middle One",
            position=position,
            position_group=position_group,
            school="Test U",
            source_player_slug=f"{source_slug_prefix}-middle-one",
        ),
        make_valid_player(
            player_name="Middle Two",
            position=position,
            position_group=position_group,
            school="Test U",
            source_player_slug=f"{source_slug_prefix}-middle-two",
        ),
    ]
    analytics_inputs = [
        make_analytics_input(player_id=str(players[0]["player_id"]), **high_kwargs),
        make_analytics_input(player_id=str(players[1]["player_id"]), **thin_kwargs),
        make_analytics_input(
            player_id=str(players[2]["player_id"]),
            experience=55.0,
            production=None if position == "OT" else 55.0,
            athleticism=55.0,
            consensus=58.0,
            nfl_grade=60.0,
        ),
        make_analytics_input(
            player_id=str(players[3]["player_id"]),
            experience=65.0,
            production=None if position == "OT" else 45.0,
            athleticism=45.0,
            consensus=54.0,
            nfl_grade=56.0,
        ),
    ]

    result = build_analytical_scores(
        players,
        analytics_inputs,
        model_run_id="model_v2",
        model_version="base_score_v2",
        feature_set_version="v2",
        input_data_cutoff_date=utc_now_naive(),
    )

    diag = {row["player_name"]: row for row in result.diagnostics_rows}
    ranks = {row["player_id"]: row["base_rank"] for row in result.analytical_scores}
    high = diag["High Anchor"]
    thin = diag["Thin Pool Leader"]
    assert float(high["effective_anchor_share"]) > float(high["anchor_share"])
    assert ranks[high["player_id"]] < ranks[thin["player_id"]]


def test_wr_thin_pool_leader_loses_to_stronger_anchor_wr_peer() -> None:
    players = [
        make_valid_player(
            player_name="Anchor Wideout",
            position="WR",
            position_group="SKILL",
            school="Test U",
            source_player_slug="anchor-wideout",
        ),
        make_valid_player(
            player_name="Thin Pool Wideout",
            position="WR",
            position_group="SKILL",
            school="Test U",
            source_player_slug="thin-pool-wideout",
        ),
        make_valid_player(
            player_name="Middle Wideout",
            position="WR",
            position_group="SKILL",
            school="Test U",
            source_player_slug="middle-wideout",
        ),
        make_valid_player(
            player_name="Lower Wideout",
            position="WR",
            position_group="SKILL",
            school="Test U",
            source_player_slug="lower-wideout",
        ),
    ]
    analytics_inputs = [
        make_analytics_input(
            player_id=str(players[0]["player_id"]),
            experience=45.0,
            production=55.0,
            athleticism=80.0,
            consensus=72.0,
            nfl_grade=74.0,
        ),
        make_analytics_input(
            player_id=str(players[1]["player_id"]),
            experience=65.0,
            production=95.0,
            athleticism=55.0,
            consensus=42.0,
            nfl_grade=44.0,
        ),
        make_analytics_input(
            player_id=str(players[2]["player_id"]),
            experience=55.0,
            production=65.0,
            athleticism=60.0,
            consensus=56.0,
            nfl_grade=58.0,
        ),
        make_analytics_input(
            player_id=str(players[3]["player_id"]),
            experience=50.0,
            production=35.0,
            athleticism=45.0,
            consensus=48.0,
            nfl_grade=50.0,
        ),
    ]

    result = build_analytical_scores(
        players,
        analytics_inputs,
        model_run_id="model_v2",
        model_version="base_score_v2",
        feature_set_version="v2",
        input_data_cutoff_date=utc_now_naive(),
    )

    diagnostics = {row["player_name"]: row for row in result.diagnostics_rows}
    ranks = {row["player_id"]: row["base_rank"] for row in result.analytical_scores}
    anchor_wr = diagnostics["Anchor Wideout"]
    thin_wr = diagnostics["Thin Pool Wideout"]
    assert anchor_wr["production_component"] < thin_wr["production_component"]
    assert anchor_wr["anchor_share"] == pytest.approx(0.64)
    assert thin_wr["anchor_share"] == pytest.approx(0.64)
    assert float(anchor_wr["effective_anchor_share"]) > float(anchor_wr["anchor_share"])
    assert ranks[anchor_wr["player_id"]] < ranks[thin_wr["player_id"]]


def test_athletic_te_outlier_loses_to_stronger_anchor_te_peer() -> None:
    players = [
        make_valid_player(
            player_name="Anchor Tight End",
            position="TE",
            position_group="SKILL",
            school="Test U",
            source_player_slug="anchor-tight-end",
        ),
        make_valid_player(
            player_name="Athletic Tight End",
            position="TE",
            position_group="SKILL",
            school="Test U",
            source_player_slug="athletic-tight-end",
        ),
        make_valid_player(
            player_name="Middle Tight End",
            position="TE",
            position_group="SKILL",
            school="Test U",
            source_player_slug="middle-tight-end",
        ),
        make_valid_player(
            player_name="Lower Tight End",
            position="TE",
            position_group="SKILL",
            school="Test U",
            source_player_slug="lower-tight-end",
        ),
    ]
    analytics_inputs = [
        make_analytics_input(
            player_id=str(players[0]["player_id"]),
            experience=55.0,
            production=65.0,
            athleticism=70.0,
            consensus=72.0,
            nfl_grade=74.0,
        ),
        make_analytics_input(
            player_id=str(players[1]["player_id"]),
            experience=70.0,
            production=80.0,
            athleticism=95.0,
            consensus=42.0,
            nfl_grade=44.0,
        ),
        make_analytics_input(
            player_id=str(players[2]["player_id"]),
            experience=60.0,
            production=55.0,
            athleticism=55.0,
            consensus=56.0,
            nfl_grade=58.0,
        ),
        make_analytics_input(
            player_id=str(players[3]["player_id"]),
            experience=45.0,
            production=35.0,
            athleticism=40.0,
            consensus=48.0,
            nfl_grade=50.0,
        ),
    ]

    result = build_analytical_scores(
        players,
        analytics_inputs,
        model_run_id="model_v2",
        model_version="base_score_v2",
        feature_set_version="v2",
        input_data_cutoff_date=utc_now_naive(),
    )

    diagnostics = {row["player_name"]: row for row in result.diagnostics_rows}
    ranks = {row["player_id"]: row["base_rank"] for row in result.analytical_scores}
    anchor_te = diagnostics["Anchor Tight End"]
    athletic_te = diagnostics["Athletic Tight End"]
    assert anchor_te["anchor_share"] == pytest.approx(0.65)
    assert athletic_te["anchor_share"] == pytest.approx(0.65)
    assert athletic_te["athleticism_component"] == pytest.approx(91.75)
    assert float(anchor_te["effective_anchor_share"]) > float(anchor_te["anchor_share"])
    assert ranks[anchor_te["player_id"]] < ranks[athletic_te["player_id"]]


def test_qb_stronger_anchor_lower_evidence_player_rises_under_qb_only_recalibration() -> None:
    players = [
        make_valid_player(
            player_name="Anchor Quarterback",
            position="QB",
            position_group="QB",
            school="Test U",
            source_player_slug="anchor-quarterback",
        ),
        make_valid_player(
            player_name="Evidence Quarterback",
            position="QB",
            position_group="QB",
            school="Test U",
            source_player_slug="evidence-quarterback",
        ),
        make_valid_player(
            player_name="Middle Quarterback",
            position="QB",
            position_group="QB",
            school="Test U",
            source_player_slug="middle-quarterback",
        ),
        make_valid_player(
            player_name="Lower Quarterback",
            position="QB",
            position_group="QB",
            school="Test U",
            source_player_slug="lower-quarterback",
        ),
    ]
    analytics_inputs = [
        make_analytics_input(
            player_id=str(players[0]["player_id"]),
            experience=70.0,
            production=20.0,
            athleticism=20.0,
            consensus=72.0,
            nfl_grade=74.0,
        ),
        make_analytics_input(
            player_id=str(players[1]["player_id"]),
            experience=95.0,
            production=95.0,
            athleticism=95.0,
            consensus=42.0,
            nfl_grade=44.0,
        ),
        make_analytics_input(
            player_id=str(players[2]["player_id"]),
            experience=55.0,
            production=55.0,
            athleticism=55.0,
            consensus=56.0,
            nfl_grade=58.0,
        ),
        make_analytics_input(
            player_id=str(players[3]["player_id"]),
            experience=35.0,
            production=35.0,
            athleticism=35.0,
            consensus=48.0,
            nfl_grade=50.0,
        ),
    ]

    result = build_analytical_scores(
        players,
        analytics_inputs,
        model_run_id="model_v2",
        model_version="base_score_v2",
        feature_set_version="v2",
        input_data_cutoff_date=utc_now_naive(),
    )

    diagnostics = {row["player_name"]: row for row in result.diagnostics_rows}
    ranks = {row["player_id"]: row["base_rank"] for row in result.analytical_scores}
    anchor_qb = diagnostics["Anchor Quarterback"]
    evidence_qb = diagnostics["Evidence Quarterback"]
    assert anchor_qb["production_component"] is None
    assert evidence_qb["production_component"] is None
    assert anchor_qb["athleticism_component"] is None
    assert evidence_qb["athleticism_component"] is None
    assert anchor_qb["experience_component"] < evidence_qb["experience_component"]
    assert float(anchor_qb["core_evidence_score"]) == pytest.approx(float(anchor_qb["experience_component"]))
    assert float(evidence_qb["core_evidence_score"]) == pytest.approx(float(evidence_qb["experience_component"]))
    assert anchor_qb["anchor_share"] == pytest.approx(0.92)
    assert evidence_qb["anchor_share"] == pytest.approx(0.92)
    assert ranks[anchor_qb["player_id"]] < ranks[evidence_qb["player_id"]]
