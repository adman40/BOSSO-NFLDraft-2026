from __future__ import annotations

import pytest

from backend.app.output_enrichment import (
    build_enriched_board_output,
    build_player_explanation_cards,
)
from backend.app.output_generation import build_board_output
from backend.app.schema_contract import (
    validate_enriched_board_rows,
    validate_player_explanation_cards,
    utc_now_naive,
)
from backend.tests.test_output_generation import make_final_board, make_scout_enabled_board
from backend.tests.test_pipeline import make_processed_aggregated_scouts, make_scout_reports


ENRICHED_ONLY_COLUMNS = {
    "explanation_summary",
    "role_projection_summary",
    "strengths_summary",
    "concerns_summary",
    "evidence_summary",
    "scout_disagreement_level",
    "disagreement_summary",
    "evaluation_caveat",
    "riser_faller_label",
    "riser_faller_reason",
    "scout_interpretation_flag",
}

PLAYER_CARD_ONLY_COLUMNS = {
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
}


def make_consensus_support_reports() -> list[dict[str, object]]:
    base = make_scout_reports()[0]
    return [
        dict(
            base,
            report_id="support_r1",
            scout_id="scout_01",
            report_date=utc_now_naive(),
            role_projection="Wide-9 starter",
            strengths="Explosive first step",
            concerns="Needs stronger counters",
            evidence_notes="Won cleanly up the arc",
        ),
        dict(
            base,
            report_id="support_r2",
            scout_id="scout_02",
            report_date=utc_now_naive(),
            role_projection="Wide-9 starter",
            strengths="Explosive first step",
            concerns="Needs stronger counters",
            evidence_notes="Won cleanly up the arc",
        ),
    ]


def make_conflicting_support_reports() -> list[dict[str, object]]:
    base = make_scout_reports()[0]
    return [
        dict(
            base,
            report_id="support_r1",
            scout_id="scout_01",
            report_date=utc_now_naive(),
            role_projection="Wide-9 starter",
            strengths="Explosive first step",
            concerns="Needs stronger counters",
            evidence_notes="Won cleanly up the arc",
        ),
        dict(
            base,
            report_id="support_r2",
            scout_id="scout_02",
            report_date=utc_now_naive(),
            role_projection="Stand-up pressure package",
            strengths="Power at contact",
            concerns="Run fits can drift",
            evidence_notes="Converted speed to power",
        ),
    ]


def test_build_enriched_board_output_preserves_stage4_values_and_order() -> None:
    final_board = make_scout_enabled_board()
    aggregated = make_processed_aggregated_scouts()
    board_output = build_board_output(final_board)
    enriched_rows = build_enriched_board_output(final_board, aggregated_scouts=aggregated)

    assert [row["player_id"] for row in enriched_rows] == [row["player_id"] for row in board_output]
    for board_row, enriched_row in zip(board_output, enriched_rows, strict=True):
        for key, value in board_row.items():
            assert enriched_row[key] == value
        assert set(enriched_row) == set(board_row) | ENRICHED_ONLY_COLUMNS

    validate_enriched_board_rows(enriched_rows)


def test_build_enriched_board_output_does_not_mutate_inputs() -> None:
    final_board = make_scout_enabled_board()
    aggregated = make_processed_aggregated_scouts()
    raw_reports = make_consensus_support_reports()

    original_board = [dict(row) for row in final_board]
    original_aggregated = [dict(row) for row in aggregated]
    original_reports = [dict(row) for row in raw_reports]

    build_enriched_board_output(
        final_board,
        aggregated_scouts=aggregated,
        scout_reports=raw_reports,
    )

    assert final_board == original_board
    assert aggregated == original_aggregated
    assert raw_reports == original_reports


def test_build_enriched_board_output_is_value_equal_across_repeated_calls() -> None:
    final_board = make_scout_enabled_board()
    aggregated = make_processed_aggregated_scouts()

    first = build_enriched_board_output(final_board, aggregated_scouts=aggregated)
    second = build_enriched_board_output(final_board, aggregated_scouts=aggregated)

    assert first == second


def test_build_player_explanation_cards_is_value_equal_across_repeated_calls() -> None:
    final_board = make_scout_enabled_board()
    aggregated = make_processed_aggregated_scouts()
    raw_reports = make_consensus_support_reports()

    first = build_player_explanation_cards(
        final_board,
        aggregated_scouts=aggregated,
        scout_reports=raw_reports,
    )
    second = build_player_explanation_cards(
        final_board,
        aggregated_scouts=aggregated,
        scout_reports=raw_reports,
    )

    assert first == second


def test_build_player_explanation_cards_does_not_mutate_inputs() -> None:
    final_board = make_scout_enabled_board()
    aggregated = make_processed_aggregated_scouts()
    raw_reports = make_consensus_support_reports()

    original_board = [dict(row) for row in final_board]
    original_aggregated = [dict(row) for row in aggregated]
    original_reports = [dict(row) for row in raw_reports]

    build_player_explanation_cards(
        final_board,
        aggregated_scouts=aggregated,
        scout_reports=raw_reports,
    )

    assert final_board == original_board
    assert aggregated == original_aggregated
    assert raw_reports == original_reports


def test_build_enriched_board_output_uses_aggregated_text_ahead_of_raw_support() -> None:
    final_board = make_scout_enabled_board()
    aggregated = make_processed_aggregated_scouts()
    raw_reports = make_consensus_support_reports()

    edge_row = next(
        row
        for row in build_enriched_board_output(
            final_board,
            aggregated_scouts=aggregated,
            scout_reports=raw_reports,
        )
        if row["player_id"] == "2026_edge_abdul_carter_penn_state"
    )

    assert edge_row["role_projection_summary"] == "Starter upside"
    assert edge_row["strengths_summary"] == "Burst and bend"
    assert edge_row["concerns_summary"] == "Counter consistency"
    assert edge_row["evidence_summary"] == "Beat the tackle upfield"


def test_build_enriched_board_output_uses_conservative_raw_fallback_when_aggregated_text_missing() -> None:
    final_board = make_scout_enabled_board()
    aggregated = make_processed_aggregated_scouts()
    aggregated[0]["consensus_role_projection"] = None
    aggregated[0]["strengths_summary"] = None
    aggregated[0]["concerns_summary"] = None
    aggregated[0]["evidence_summary"] = None
    raw_reports = make_consensus_support_reports()

    edge_row = next(
        row
        for row in build_enriched_board_output(
            final_board,
            aggregated_scouts=aggregated,
            scout_reports=raw_reports,
        )
        if row["player_id"] == "2026_edge_abdul_carter_penn_state"
    )

    assert edge_row["role_projection_summary"] == "Wide-9 starter"
    assert edge_row["strengths_summary"] == "Explosive first step"
    assert edge_row["concerns_summary"] == "Needs stronger counters"
    assert edge_row["evidence_summary"] == "Won cleanly up the arc"
    assert edge_row["evaluation_caveat"] is None


def test_build_enriched_board_output_prefers_none_plus_caveat_when_raw_support_conflicts() -> None:
    final_board = make_scout_enabled_board()
    aggregated = make_processed_aggregated_scouts()
    aggregated[0]["consensus_role_projection"] = None
    aggregated[0]["strengths_summary"] = None
    aggregated[0]["concerns_summary"] = None
    aggregated[0]["evidence_summary"] = None
    raw_reports = make_conflicting_support_reports()

    edge_row = next(
        row
        for row in build_enriched_board_output(
            final_board,
            aggregated_scouts=aggregated,
            scout_reports=raw_reports,
        )
        if row["player_id"] == "2026_edge_abdul_carter_penn_state"
    )

    assert edge_row["role_projection_summary"] is None
    assert edge_row["strengths_summary"] is None
    assert edge_row["concerns_summary"] is None
    assert edge_row["evidence_summary"] is None
    assert edge_row["evaluation_caveat"] == "No deterministic scout-text consensus is available."


def test_unscouted_player_can_move_without_direct_scout_adjustment() -> None:
    final_board = make_scout_enabled_board()
    aggregated = make_processed_aggregated_scouts()

    qb_row = next(
        row
        for row in build_enriched_board_output(final_board, aggregated_scouts=aggregated)
        if row["player_id"] == "2026_qb_cam_ward_miami"
    )

    assert qb_row["has_scout_reports"] is False
    assert qb_row["riser_faller_label"] == "faller"
    assert qb_row["role_projection_summary"] is None
    assert qb_row["strengths_summary"] is None
    assert qb_row["scout_disagreement_level"] is None
    assert "no direct scout adjustment" in qb_row["riser_faller_reason"].lower()
    assert qb_row["evaluation_caveat"] == "No scout reports are available."


def test_single_scout_disagreement_is_not_treated_as_true_consensus() -> None:
    final_board = make_scout_enabled_board()
    aggregated = make_processed_aggregated_scouts()
    aggregated[0]["unique_scout_count"] = 1
    aggregated[0]["disagreement_level"] = "low"

    edge_row = next(
        row
        for row in build_enriched_board_output(final_board, aggregated_scouts=aggregated)
        if row["player_id"] == "2026_edge_abdul_carter_penn_state"
    )

    assert edge_row["scout_disagreement_level"] == "low"
    assert edge_row["disagreement_summary"] == (
        "Only one distinct scout contributed, so measured spread is not a true consensus signal."
    )
    assert edge_row["evaluation_caveat"] == "Only one distinct scout contributed."


def test_build_player_explanation_cards_adds_trait_and_support_fields_only_on_cards() -> None:
    final_board = make_scout_enabled_board()
    aggregated = make_processed_aggregated_scouts()
    raw_reports = make_consensus_support_reports()

    enriched_rows = build_enriched_board_output(
        final_board,
        aggregated_scouts=aggregated,
        scout_reports=raw_reports,
    )
    player_cards = build_player_explanation_cards(
        final_board,
        aggregated_scouts=aggregated,
        scout_reports=raw_reports,
    )

    edge_card = next(
        row
        for row in player_cards
        if row["player_id"] == "2026_edge_abdul_carter_penn_state"
    )
    qb_card = next(
        row
        for row in player_cards
        if row["player_id"] == "2026_qb_cam_ward_miami"
    )

    assert PLAYER_CARD_ONLY_COLUMNS.isdisjoint(enriched_rows[0].keys())
    assert edge_card["top_trait_1_name"] == "edge_trait_1"
    assert edge_card["top_trait_1_mean_1_5"] == pytest.approx(4.0)
    assert edge_card["top_trait_2_name"] == "edge_trait_2"
    assert edge_card["top_trait_2_mean_1_5"] == pytest.approx(4.0)
    assert edge_card["most_volatile_trait_name"] == "edge_trait_5"
    assert edge_card["most_volatile_trait_std_1_5"] == pytest.approx(0.2)
    assert edge_card["supporting_strengths_note"] == "Explosive first step"
    assert edge_card["supporting_concerns_note"] == "Needs stronger counters"
    assert edge_card["supporting_evidence_note"] == "Won cleanly up the arc"
    assert edge_card["trait_consensus_summary"] == "Top graded traits: edge_trait_1 and edge_trait_2. Most variable trait: edge_trait_5."

    assert qb_card["trait_consensus_summary"] is None
    assert qb_card["top_trait_1_name"] is None
    assert qb_card["supporting_strengths_note"] is None

    validate_player_explanation_cards(player_cards)


def test_build_player_explanation_cards_keeps_supporting_notes_none_when_raw_support_conflicts() -> None:
    final_board = make_scout_enabled_board()
    aggregated = make_processed_aggregated_scouts()
    raw_reports = make_conflicting_support_reports()

    player_cards = build_player_explanation_cards(
        final_board,
        aggregated_scouts=aggregated,
        scout_reports=raw_reports,
    )
    edge_card = next(
        row
        for row in player_cards
        if row["player_id"] == "2026_edge_abdul_carter_penn_state"
    )

    assert edge_card["supporting_strengths_note"] is None
    assert edge_card["supporting_concerns_note"] is None
    assert edge_card["supporting_evidence_note"] is None


def test_build_player_explanation_cards_matches_canonical_enriched_rows_for_shared_fields() -> None:
    final_board = make_scout_enabled_board()
    aggregated = make_processed_aggregated_scouts()
    raw_reports = make_consensus_support_reports()

    enriched_rows = build_enriched_board_output(
        final_board,
        aggregated_scouts=aggregated,
        scout_reports=raw_reports,
    )
    player_cards = build_player_explanation_cards(
        final_board,
        aggregated_scouts=aggregated,
        scout_reports=raw_reports,
    )

    enriched_by_player = {row["player_id"]: row for row in enriched_rows}
    shared_columns = set(enriched_rows[0].keys())
    assert PLAYER_CARD_ONLY_COLUMNS.isdisjoint(shared_columns)

    for card_row in player_cards:
        enriched_row = enriched_by_player[card_row["player_id"]]
        assert {column: card_row[column] for column in shared_columns} == enriched_row


def test_build_enriched_board_output_supports_analytics_only_mode_without_aggregated_scouts() -> None:
    final_board = make_final_board()
    enriched_rows = build_enriched_board_output(final_board)

    assert all(row["has_scout_reports"] is False for row in enriched_rows)
    assert all(row["role_projection_summary"] is None for row in enriched_rows)
    assert all(row["evaluation_caveat"] == "No scout reports are available." for row in enriched_rows)
    validate_enriched_board_rows(enriched_rows)


def test_build_enriched_board_output_rejects_aggregated_scouts_for_analytics_only_board() -> None:
    with pytest.raises(ValueError, match="analytics-only board output"):
        build_enriched_board_output(
            make_final_board(),
            aggregated_scouts=make_processed_aggregated_scouts(),
        )
