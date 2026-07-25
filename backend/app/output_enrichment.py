from __future__ import annotations

from typing import Any

from .output_generation import build_board_output
from .player_explanations import (
    _clean_text,
    _disagreement_summary,
    _evaluation_caveat,
    _explanation_summary,
    _riser_faller_label,
    _riser_faller_reason,
    _summary_from_sources,
    collapse_support_reports,
    raw_consensus_value,
    select_aggregated_scouts,
    trait_card_fields,
)
from .schema_contract import (
    validate_board_output_rows,
    validate_enriched_board_rows,
    validate_player_explanation_cards,
)


def _build_player_cards_from_enriched_rows(
    enriched_rows: list[dict[str, Any]],
    aggregated_by_player: dict[str, dict[str, Any]],
    collapsed_reports_by_player: dict[str, list[dict[str, Any]]],
) -> list[dict[str, Any]]:
    player_cards: list[dict[str, Any]] = []
    for row in enriched_rows:
        player_id = str(row["player_id"])
        aggregated_row = aggregated_by_player.get(player_id)
        collapsed_reports = collapsed_reports_by_player.get(player_id, [])
        player_cards.append(
            {
                **dict(row),
                **trait_card_fields(aggregated_row),
                "supporting_strengths_note": raw_consensus_value(collapsed_reports, "strengths"),
                "supporting_concerns_note": raw_consensus_value(collapsed_reports, "concerns"),
                "supporting_evidence_note": raw_consensus_value(collapsed_reports, "evidence_notes"),
            }
        )
    return player_cards


def _build_enriched_rows(
    board_output_rows: list[dict[str, Any]],
    aggregated_by_player: dict[str, dict[str, Any]],
    collapsed_reports_by_player: dict[str, list[dict[str, Any]]],
) -> list[dict[str, Any]]:
    enriched_rows: list[dict[str, Any]] = []
    for board_row in board_output_rows:
        player_id = str(board_row["player_id"])
        aggregated_row = aggregated_by_player.get(player_id)
        collapsed_reports = collapsed_reports_by_player.get(player_id, [])

        role_projection_summary = _summary_from_sources(
            aggregated_row,
            "consensus_role_projection",
            collapsed_reports,
            "role_projection",
        )
        strengths_summary = _summary_from_sources(
            aggregated_row,
            "strengths_summary",
            collapsed_reports,
            "strengths",
        )
        concerns_summary = _summary_from_sources(
            aggregated_row,
            "concerns_summary",
            collapsed_reports,
            "concerns",
        )
        evidence_summary = _summary_from_sources(
            aggregated_row,
            "evidence_summary",
            collapsed_reports,
            "evidence_notes",
        )

        scout_disagreement_level = None
        scout_interpretation_flag = None
        if aggregated_row is not None:
            scout_disagreement_level = _clean_text(aggregated_row.get("disagreement_level"))
            scout_interpretation_flag = _clean_text(aggregated_row.get("scout_interpretation_flag"))

        riser_faller_reason = _riser_faller_reason(board_row)
        evaluation_caveat = _evaluation_caveat(
            board_row,
            aggregated_row,
            role_projection_summary,
            strengths_summary,
            concerns_summary,
            evidence_summary,
        )
        explanation_summary = _explanation_summary(
            board_row,
            riser_faller_reason,
            role_projection_summary,
            strengths_summary,
            evaluation_caveat,
        )

        enriched_rows.append(
            {
                **board_row,
                "explanation_summary": explanation_summary,
                "role_projection_summary": role_projection_summary,
                "strengths_summary": strengths_summary,
                "concerns_summary": concerns_summary,
                "evidence_summary": evidence_summary,
                "scout_disagreement_level": scout_disagreement_level,
                "disagreement_summary": _disagreement_summary(board_row, aggregated_row),
                "evaluation_caveat": evaluation_caveat,
                "riser_faller_label": _riser_faller_label(int(board_row["rank_delta_from_scouting"])),
                "riser_faller_reason": riser_faller_reason,
                "scout_interpretation_flag": scout_interpretation_flag,
            }
        )
    return enriched_rows


def enrich_board_output_rows(
    board_output_rows: list[dict[str, Any]],
    aggregated_scouts: list[dict[str, Any]] | None = None,
    scout_reports: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    validate_board_output_rows(board_output_rows)
    canonical_rows = [dict(row) for row in board_output_rows]
    aggregated_by_player = select_aggregated_scouts(canonical_rows, aggregated_scouts)
    collapsed_reports_by_player = collapse_support_reports(scout_reports)
    enriched_rows = _build_enriched_rows(
        canonical_rows,
        aggregated_by_player,
        collapsed_reports_by_player,
    )
    validate_enriched_board_rows(enriched_rows)
    return enriched_rows


def build_enriched_board_output(
    final_board: list[dict[str, Any]],
    aggregated_scouts: list[dict[str, Any]] | None = None,
    scout_reports: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    board_output_rows = build_board_output(final_board)
    return enrich_board_output_rows(
        board_output_rows,
        aggregated_scouts=aggregated_scouts,
        scout_reports=scout_reports,
    )


def build_player_explanation_cards(
    final_board: list[dict[str, Any]],
    aggregated_scouts: list[dict[str, Any]] | None = None,
    scout_reports: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    board_output_rows = build_board_output(final_board)
    enriched_rows = enrich_board_output_rows(
        board_output_rows,
        aggregated_scouts=aggregated_scouts,
        scout_reports=scout_reports,
    )
    aggregated_by_player = select_aggregated_scouts(board_output_rows, aggregated_scouts)
    collapsed_reports_by_player = collapse_support_reports(scout_reports)
    player_cards = _build_player_cards_from_enriched_rows(
        enriched_rows,
        aggregated_by_player,
        collapsed_reports_by_player,
    )
    validate_player_explanation_cards(player_cards)
    return player_cards
