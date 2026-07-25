from __future__ import annotations

import pytest

from backend.app.board_builder import build_final_board
from backend.app.output_generation import (
    COMPACT_BOARD_OUTPUT_COLUMNS,
    build_board_output,
    build_position_sliced_output,
    build_top_n_board_output,
    project_compact_board_output,
)
from backend.app.schema_contract import (
    BOARD_TIER_VALUES,
    validate_board_output_rows,
    validate_position_sliced_output,
    utc_now_naive,
)
from backend.tests.test_pipeline import (
    make_analytical_scores,
    make_player,
    make_players,
    make_processed_aggregated_scouts,
)


def make_final_board(
    *,
    num_players: int = 6,
    positions: list[str] | None = None,
) -> list[dict[str, object]]:
    positions = positions or ["QB", "WR", "RB", "EDGE", "WR", "QB"]
    position_groups = {
        "QB": "QB",
        "RB": "SKILL",
        "WR": "SKILL",
        "TE": "SKILL",
        "OT": "OL",
        "IOL": "OL",
        "EDGE": "DL",
        "DT": "DL",
        "LB": "LB",
        "CB": "DB",
        "S": "DB",
    }
    players = []
    analytical_scores = []
    template = make_analytical_scores()[0]
    for index in range(num_players):
        position = positions[index % len(positions)]
        player_name = f"Player {index:03d}"
        school = f"School {index:03d}"
        player = make_player(
            player_id=f"2026_{position.lower()}_player_{index:03d}_school_{index:03d}",
            player_name=player_name,
            position=position,
            position_group=position_groups[position],
            school=school,
            source_player_slug=f"player-{index:03d}",
        )
        players.append(player)
        analytical_scores.append(
            dict(
                template,
                player_id=player["player_id"],
                model_run_id="model_stage4",
                base_score=float(1000 - index),
                base_rank=index + 50,
                model_uncertainty=0.01 * ((index % 5) + 1),
            )
        )

    return build_final_board(
        players=players,
        analytical_scores=analytical_scores,
        aggregated_scouts=None,
        board_run_id="board_stage4",
        board_version="v1",
        model_run_id="model_stage4",
        aggregation_run_id=None,
        created_at=utc_now_naive(),
    )


def make_scout_enabled_board() -> list[dict[str, object]]:
    return build_final_board(
        players=make_players(),
        analytical_scores=make_analytical_scores(),
        aggregated_scouts=make_processed_aggregated_scouts(),
        board_run_id="board_scout_stage4",
        board_version="v1",
        model_run_id="model_v1",
        aggregation_run_id="agg_v1",
        created_at=utc_now_naive(),
    )


def test_build_board_output_preserves_row_count_order_and_passthrough_values() -> None:
    final_board = make_final_board()
    board_output = build_board_output(final_board)

    assert len(board_output) == len(final_board)
    assert [row["player_id"] for row in board_output] == [row["player_id"] for row in final_board]
    for source_row, output_row in zip(final_board, board_output, strict=True):
        for key, value in source_row.items():
            assert output_row[key] == value
        assert set(output_row) == set(source_row) | {"board_tier", "position_rank"}


def test_build_board_output_does_not_mutate_caller_owned_rows() -> None:
    final_board = make_final_board()
    original_rows = [dict(row) for row in final_board]

    build_board_output(final_board)

    assert final_board == original_rows


def test_build_board_output_is_value_equal_across_repeated_calls() -> None:
    final_board = make_final_board()

    first = build_board_output(final_board)
    second = build_board_output(final_board)

    assert first == second
    assert [row["player_id"] for row in first] == [row["player_id"] for row in second]


def test_build_board_output_rejects_unsorted_final_board() -> None:
    final_board = make_final_board()
    unsorted_board = [final_board[1], final_board[0], *final_board[2:]]

    with pytest.raises(ValueError, match="strictly ordered by final_rank ascending"):
        build_board_output(unsorted_board)


@pytest.mark.parametrize(
    ("rank", "expected_tier"),
    [
        (10, "top_10"),
        (11, "round_1"),
        (32, "round_1"),
        (33, "top_50"),
        (50, "top_50"),
        (51, "top_100"),
        (100, "top_100"),
        (101, "outside_top_100"),
    ],
)
def test_board_tier_boundaries(rank: int, expected_tier: str) -> None:
    board_output = build_board_output(make_final_board(num_players=110, positions=["QB", "WR", "RB", "EDGE"]))
    row = next(row for row in board_output if row["final_rank"] == rank)

    assert row["board_tier"] == expected_tier
    assert row["board_tier"] in BOARD_TIER_VALUES


def test_build_top_n_board_output_returns_exact_prefix() -> None:
    final_board = make_final_board()
    full_output = build_board_output(final_board)
    top_output = build_top_n_board_output(final_board, 3)

    assert top_output == full_output[:3]


@pytest.mark.parametrize("n", [0, -1, 1.5, True])
def test_build_top_n_board_output_rejects_invalid_requests(n: object) -> None:
    with pytest.raises(ValueError, match="positive integer"):
        build_top_n_board_output(make_final_board(), n)  # type: ignore[arg-type]


def test_build_top_n_board_output_returns_full_output_when_n_exceeds_length() -> None:
    final_board = make_final_board()
    full_output = build_board_output(final_board)

    assert build_top_n_board_output(final_board, len(full_output) + 5) == full_output


def test_build_position_sliced_output_groups_by_exact_position_without_normalization() -> None:
    final_board = make_final_board(positions=["QB", "WR", "QB", "WR", "RB", "WR"])
    full_output = build_board_output(final_board)
    slices = build_position_sliced_output(final_board)

    assert set(slices) == {row["position"] for row in full_output}
    for position, rows in slices.items():
        assert all(row["position"] == position for row in rows)


def test_build_position_sliced_output_preserves_order_and_contiguous_position_rank() -> None:
    final_board = make_final_board(positions=["QB", "WR", "QB", "WR", "QB", "WR"])
    full_output = build_board_output(final_board)
    slices = build_position_sliced_output(final_board)

    for position, rows in slices.items():
        expected_player_ids = [row["player_id"] for row in full_output if row["position"] == position]
        assert [row["player_id"] for row in rows] == expected_player_ids
        assert [row["position_rank"] for row in rows] == list(range(1, len(rows) + 1))
        assert max(row["position_rank"] for row in rows) == len(rows)


def test_position_slices_partition_canonical_output_without_loss_or_duplication() -> None:
    final_board = make_final_board(positions=["QB", "WR", "QB", "WR", "RB", "WR"])
    full_output = build_board_output(final_board)
    slices = build_position_sliced_output(final_board)

    flattened = [
        (row["board_run_id"], row["player_id"], row["final_rank"])
        for rows in slices.values()
        for row in rows
    ]
    full_keys = [(row["board_run_id"], row["player_id"], row["final_rank"]) for row in full_output]

    assert len(flattened) == len(set(flattened))
    assert set(flattened) == set(full_keys)


def test_build_position_sliced_output_is_value_equal_across_repeated_calls() -> None:
    final_board = make_final_board()

    assert build_position_sliced_output(final_board) == build_position_sliced_output(final_board)


def test_build_board_output_supports_scout_enabled_rows() -> None:
    board_output = build_board_output(make_scout_enabled_board())

    assert any(row["has_scout_reports"] is True for row in board_output)
    assert any(row["coverage_status"] == "unscouted" for row in board_output)
    validate_board_output_rows(board_output)


def test_project_compact_board_output_uses_fixed_column_order() -> None:
    compact_rows = project_compact_board_output(build_board_output(make_final_board()))

    assert list(compact_rows[0].keys()) == list(COMPACT_BOARD_OUTPUT_COLUMNS)
    assert set(compact_rows[0].keys()) == set(COMPACT_BOARD_OUTPUT_COLUMNS)


def test_project_compact_board_output_matches_canonical_values() -> None:
    board_output = build_board_output(make_final_board())
    compact_rows = project_compact_board_output(board_output)

    for source_row, compact_row in zip(board_output, compact_rows, strict=True):
        assert compact_row == {column: source_row[column] for column in COMPACT_BOARD_OUTPUT_COLUMNS}


def test_project_compact_board_output_rejects_malformed_noncanonical_rows() -> None:
    with pytest.raises(ValueError, match="missing required columns|board_output_row"):
        project_compact_board_output(make_final_board())


def test_validate_board_output_rows_rejects_wrong_tier() -> None:
    board_output = build_board_output(make_final_board())
    board_output[0]["board_tier"] = "outside_top_100"

    with pytest.raises(ValueError, match="board_tier must be"):
        validate_board_output_rows(board_output)


def test_validate_board_output_rows_rejects_non_contiguous_position_rank() -> None:
    board_output = build_board_output(make_final_board(positions=["QB", "WR", "QB", "WR"]))
    qb_rows = [row for row in board_output if row["position"] == "QB"]
    qb_rows[1]["position_rank"] = 3

    with pytest.raises(ValueError, match="position_rank must be contiguous"):
        validate_board_output_rows(board_output)


def test_validate_board_output_rows_rejects_duplicate_board_run_final_rank() -> None:
    board_output = build_board_output(make_final_board())
    duplicate = dict(board_output[0], player_id="2026_qb_duplicate_school", final_rank=board_output[1]["final_rank"])
    board_output.append(duplicate)

    with pytest.raises(ValueError, match="unique \\(board_run_id, final_rank\\)"):
        validate_board_output_rows(board_output)


def test_validate_position_sliced_output_rejects_malformed_partition() -> None:
    final_board = make_final_board()
    board_output = build_board_output(final_board)
    slices = build_position_sliced_output(final_board)
    first_position = next(iter(slices))
    slices[first_position].append(dict(slices[first_position][0]))

    with pytest.raises(ValueError, match="duplicate canonical rows|without loss or duplication"):
        validate_position_sliced_output(slices, board_output)
