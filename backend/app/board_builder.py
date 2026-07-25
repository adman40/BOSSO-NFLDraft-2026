from __future__ import annotations

from typing import Any

from .schema_contract import utc_now_naive, validate_aggregated_scouts_processed, validate_analytical_scores, validate_final_board, validate_players


def _select_run_rows(rows: list[dict[str, Any]], run_field: str, run_id: str, table_name: str) -> list[dict[str, Any]]:
    selected = [row for row in rows if row[run_field] == run_id]
    if not selected:
        raise ValueError(f"{table_name} does not contain any rows for {run_field}='{run_id}'.")
    keys = [row["player_id"] for row in selected]
    if len(keys) != len(set(keys)):
        raise ValueError(
            f"{table_name} contains duplicate rows for the same player within {run_field}='{run_id}'."
        )
    return selected


def _validate_scout_input_state(aggregated_scouts: list[dict[str, Any]] | None, aggregation_run_id: str | None) -> None:
    has_scout_input = aggregated_scouts is not None
    has_run_id = aggregation_run_id is not None
    if has_scout_input and not has_run_id:
        raise ValueError("aggregation_run_id is required when aggregated_scouts input is supplied.")
    if has_run_id and not has_scout_input:
        raise ValueError("aggregated_scouts is required when aggregation_run_id is supplied.")


def _validate_selected_run_player_ids(
    selected_rows: list[dict[str, Any]],
    player_ids: set[str],
    run_field: str,
    run_id: str,
    table_name: str,
) -> None:
    selected_player_ids = {str(row["player_id"]) for row in selected_rows}
    missing_player_ids = sorted(player_ids - selected_player_ids)
    if missing_player_ids:
        raise ValueError(
            f"{table_name} is missing selected {run_field} '{run_id}' rows for players: {missing_player_ids}"
        )

    unknown_player_ids = sorted(selected_player_ids - player_ids)
    if unknown_player_ids:
        raise ValueError(
            f"{table_name} selected {run_field} '{run_id}' contains unknown player_ids: {unknown_player_ids}"
        )


def _rank_analytics_rows(
    selected_analytics: list[dict[str, Any]],
    players_by_id: dict[str, dict[str, Any]],
) -> dict[str, int]:
    sorted_rows = sorted(
        selected_analytics,
        key=lambda row: (
            -float(row["base_score"]),
            str(players_by_id[str(row["player_id"])]["player_name"]),
            str(row["player_id"]),
        ),
    )
    return {
        str(row["player_id"]): rank
        for rank, row in enumerate(sorted_rows, start=1)
    }


def _analytics_only_defaults() -> dict[str, Any]:
    return {
        "aggregation_run_id": None,
        "scout_adjustment": 0.0,
        "score_delta_from_scouting": 0.0,
        "has_scout_reports": False,
        "scout_report_count": 0,
        "unique_scout_count": 0,
        "coverage_status": "unscouted",
        "reliability_factor": 0.0,
    }


def build_final_board(
    players: list[dict[str, Any]],
    analytical_scores: list[dict[str, Any]],
    aggregated_scouts: list[dict[str, Any]] | None,
    board_run_id: str,
    board_version: str,
    model_run_id: str,
    aggregation_run_id: str | None,
    apply_scout_adjustment: bool = True,
    created_at=None,
) -> list[dict[str, Any]]:
    created_at = created_at or utc_now_naive()
    validate_players(players)
    validate_analytical_scores(analytical_scores)
    _validate_scout_input_state(aggregated_scouts, aggregation_run_id)
    if aggregated_scouts is not None:
        validate_aggregated_scouts_processed(aggregated_scouts)

    players_by_id = {str(row["player_id"]): row for row in players}
    player_ids = set(players_by_id)

    selected_analytics = _select_run_rows(
        analytical_scores,
        run_field="model_run_id",
        run_id=model_run_id,
        table_name="analytical_scores",
    )
    _validate_selected_run_player_ids(
        selected_analytics,
        player_ids=player_ids,
        run_field="model_run_id",
        run_id=model_run_id,
        table_name="analytical_scores",
    )
    analytics_by_player = {str(row["player_id"]): row for row in selected_analytics}
    base_ranks_by_player = _rank_analytics_rows(selected_analytics, players_by_id)

    scouts_by_player: dict[str, dict[str, Any]] = {}
    if aggregated_scouts is not None and aggregation_run_id is not None:
        selected_scouts = _select_run_rows(
            aggregated_scouts,
            run_field="aggregation_run_id",
            run_id=aggregation_run_id,
            table_name="aggregated_scouts",
        )
        _validate_selected_run_player_ids(
            selected_scouts,
            player_ids=player_ids,
            run_field="aggregation_run_id",
            run_id=aggregation_run_id,
            table_name="aggregated_scouts",
        )
        scouts_by_player = {str(row["player_id"]): row for row in selected_scouts}

    board_rows: list[dict[str, Any]] = []
    for player in players:
        player_id = str(player["player_id"])
        analytical = analytics_by_player[player_id]
        base_score = float(analytical["base_score"])
        scout_row = scouts_by_player.get(player_id)
        if scout_row is None:
            scout_values = _analytics_only_defaults()
            effective_scout_adjustment = 0.0
        else:
            scout_adjustment = scout_row.get("scout_adjustment")
            raw_scout_adjustment = 0.0 if scout_adjustment is None else float(scout_adjustment)
            effective_scout_adjustment = raw_scout_adjustment if apply_scout_adjustment else 0.0
            scout_values = {
                "aggregation_run_id": aggregation_run_id,
                "scout_adjustment": effective_scout_adjustment,
                "score_delta_from_scouting": effective_scout_adjustment,
                "has_scout_reports": scout_row["has_scout_reports"],
                "scout_report_count": scout_row["scout_report_count"],
                "unique_scout_count": scout_row["unique_scout_count"],
                "coverage_status": scout_row["coverage_status"],
                "reliability_factor": scout_row.get("reliability_factor"),
            }

        final_score = base_score + effective_scout_adjustment
        board_rows.append(
            {
                "player_id": player_id,
                "board_run_id": board_run_id,
                "board_version": board_version,
                "draft_cycle": player["draft_cycle"],
                "model_run_id": model_run_id,
                "aggregation_run_id": scout_values["aggregation_run_id"],
                "created_at": created_at,
                "base_score": base_score,
                "scout_adjustment": scout_values["scout_adjustment"],
                "final_score": final_score,
                "base_rank": base_ranks_by_player[player_id],
                "final_rank": None,
                "rank_delta_from_scouting": None,
                "score_delta_from_scouting": scout_values["score_delta_from_scouting"],
                "has_scout_reports": scout_values["has_scout_reports"],
                "scout_report_count": int(scout_values["scout_report_count"]),
                "unique_scout_count": int(scout_values["unique_scout_count"]),
                "coverage_status": scout_values["coverage_status"],
                "reliability_factor": scout_values["reliability_factor"],
                "model_uncertainty": analytical.get("model_uncertainty"),
                "player_name": player["player_name"],
                "position": player["position"],
                "position_group": player.get("position_group"),
                "school": player["school"],
            }
        )

    board_rows.sort(
        key=lambda row: (
            -float(row["final_score"]),
            -float(row["base_score"]),
            str(row["player_name"]),
            str(row["player_id"]),
        )
    )
    for index, row in enumerate(board_rows, start=1):
        row["final_rank"] = index
        row["rank_delta_from_scouting"] = int(row["base_rank"]) - int(row["final_rank"])

    validate_final_board(board_rows)
    return board_rows
