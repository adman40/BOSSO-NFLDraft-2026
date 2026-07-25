from __future__ import annotations

from typing import Any

from .schema_contract import (
    board_tier_for_final_rank,
    expected_position_ranks,
    validate_board_output_rows,
    validate_board_output_source_rows,
    validate_position_sliced_output,
    validate_top_n_request,
)


COMPACT_BOARD_OUTPUT_COLUMNS = (
    "final_rank",
    "board_tier",
    "position",
    "position_rank",
    "player_name",
    "school",
    "final_score",
    "base_rank",
    "rank_delta_from_scouting",
    "coverage_status",
)
def build_board_output(final_board: list[dict[str, Any]]) -> list[dict[str, Any]]:
    validate_board_output_source_rows(final_board)

    canonical_rows = [dict(row) for row in final_board]
    position_ranks = expected_position_ranks(canonical_rows)
    for row, position_rank in zip(canonical_rows, position_ranks, strict=True):
        row["board_tier"] = board_tier_for_final_rank(int(row["final_rank"]))
        row["position_rank"] = position_rank

    validate_board_output_rows(canonical_rows)
    return canonical_rows


def build_top_n_board_output(final_board: list[dict[str, Any]], n: int) -> list[dict[str, Any]]:
    validate_top_n_request(n)
    canonical_rows = build_board_output(final_board)
    if n > len(canonical_rows):
        return canonical_rows
    return canonical_rows[:n]


def build_position_sliced_output(final_board: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    canonical_rows = build_board_output(final_board)
    slices: dict[str, list[dict[str, Any]]] = {}
    for row in canonical_rows:
        position = str(row["position"])
        slices.setdefault(position, []).append(dict(row))

    validate_position_sliced_output(slices, canonical_rows)
    return slices


def project_compact_board_output(board_output_rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    validate_board_output_rows(board_output_rows)
    return [
        {column: row[column] for column in COMPACT_BOARD_OUTPUT_COLUMNS}
        for row in board_output_rows
    ]
