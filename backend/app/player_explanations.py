from __future__ import annotations

from collections import defaultdict
from datetime import datetime
from typing import Any

from .schema_contract import (
    RAW_SCOUT_NARRATIVE_COLUMNS,
    TRAIT_SLOT_VALUES,
    validate_aggregated_scouts_processed,
)


def _is_missing(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, str) and not value.strip():
        return True
    return False


def _clean_text(value: Any) -> str | None:
    if _is_missing(value):
        return None
    text = str(value).strip()
    return text or None


def _ensure_sentence(text: str) -> str:
    stripped = text.strip()
    if stripped.endswith((".", "!", "?")):
        return stripped
    return f"{stripped}."


def _pluralize_spot(count: int) -> str:
    return "spot" if count == 1 else "spots"


def _single_value(values: list[str]) -> str | None:
    unique_values = sorted(set(values))
    if len(unique_values) == 1:
        return unique_values[0]
    return None


def _board_aggregation_run_id(board_output_rows: list[dict[str, Any]]) -> str | None:
    run_ids = {row["aggregation_run_id"] for row in board_output_rows}
    if len(run_ids) > 1:
        raise ValueError("board_output_rows must use a single aggregation_run_id state.")
    return next(iter(run_ids), None)


def select_aggregated_scouts(
    board_output_rows: list[dict[str, Any]],
    aggregated_scouts: list[dict[str, Any]] | None,
) -> dict[str, dict[str, Any]]:
    if aggregated_scouts is None:
        return {}

    validate_aggregated_scouts_processed(aggregated_scouts)
    aggregation_run_id = _board_aggregation_run_id(board_output_rows)
    if aggregation_run_id is None:
        raise ValueError("aggregated_scouts cannot be supplied for analytics-only board output.")

    selected_rows = [
        dict(row)
        for row in aggregated_scouts
        if row["aggregation_run_id"] == aggregation_run_id
    ]
    if not selected_rows:
        raise ValueError(
            f"aggregated_scouts does not contain any rows for aggregation_run_id='{aggregation_run_id}'."
        )

    selected_ids = [str(row["player_id"]) for row in selected_rows]
    if len(selected_ids) != len(set(selected_ids)):
        raise ValueError(
            f"aggregated_scouts contains duplicate rows for the same player within aggregation_run_id='{aggregation_run_id}'."
        )

    board_player_ids = {str(row["player_id"]) for row in board_output_rows}
    missing_player_ids = sorted(board_player_ids - set(selected_ids))
    if missing_player_ids:
        raise ValueError(
            f"aggregated_scouts is missing selected aggregation_run_id '{aggregation_run_id}' rows for players: {missing_player_ids}"
        )

    return {str(row["player_id"]): row for row in selected_rows}


def _support_report_scout_id(report: dict[str, Any], row_index: int) -> str:
    candidates = (
        report.get("scout_id"),
        report.get("scout_name"),
        report.get("report_id"),
    )
    for candidate in candidates:
        cleaned = _clean_text(candidate)
        if cleaned is not None:
            return cleaned
    return f"row_{row_index}"


def _support_report_timestamp(report: dict[str, Any], row_index: int) -> tuple[int, str, int]:
    timestamp = report.get("report_date") or report.get("created_at")
    if isinstance(timestamp, datetime):
        return (1, timestamp.isoformat(), row_index)
    return (0, "", row_index)


def collapse_support_reports(
    scout_reports: list[dict[str, Any]] | None,
) -> dict[str, list[dict[str, Any]]]:
    if not scout_reports:
        return {}

    reports_by_player: dict[str, list[tuple[int, dict[str, Any]]]] = defaultdict(list)
    for row_index, report in enumerate(scout_reports):
        player_id = _clean_text(report.get("player_id"))
        if player_id is None:
            continue
        reports_by_player[player_id].append((row_index, dict(report)))

    collapsed_by_player: dict[str, list[dict[str, Any]]] = {}
    for player_id, player_reports in reports_by_player.items():
        reports_by_scout: dict[str, list[tuple[int, dict[str, Any]]]] = defaultdict(list)
        for row_index, report in player_reports:
            reports_by_scout[_support_report_scout_id(report, row_index)].append((row_index, report))

        collapsed_reports: list[dict[str, Any]] = []
        for scout_reports_for_player in reports_by_scout.values():
            representative_index, representative = max(
                scout_reports_for_player,
                key=lambda item: _support_report_timestamp(item[1], item[0]),
            )
            collapsed = dict(representative)
            collapsed["__row_index__"] = representative_index
            for field in RAW_SCOUT_NARRATIVE_COLUMNS:
                unique_values = [
                    text
                    for text in (_clean_text(report.get(field)) for _, report in scout_reports_for_player)
                    if text is not None
                ]
                collapsed[field] = _single_value(unique_values)
            collapsed_reports.append(collapsed)

        collapsed_reports.sort(key=lambda report: int(report["__row_index__"]))
        collapsed_by_player[player_id] = collapsed_reports

    return collapsed_by_player


def raw_consensus_value(
    collapsed_reports: list[dict[str, Any]],
    field: str,
) -> str | None:
    values = [
        text
        for text in (_clean_text(report.get(field)) for report in collapsed_reports)
        if text is not None
    ]
    return _single_value(values)


def _summary_from_sources(
    aggregated_row: dict[str, Any] | None,
    aggregated_field: str,
    collapsed_reports: list[dict[str, Any]],
    raw_field: str,
) -> str | None:
    if aggregated_row is not None:
        aggregated_value = _clean_text(aggregated_row.get(aggregated_field))
        if aggregated_value is not None:
            return aggregated_value
    return raw_consensus_value(collapsed_reports, raw_field)


def _riser_faller_label(rank_delta_from_scouting: int) -> str:
    if rank_delta_from_scouting > 0:
        return "riser"
    if rank_delta_from_scouting < 0:
        return "faller"
    return "steady"


def _riser_faller_reason(board_row: dict[str, Any]) -> str:
    rank_delta = int(board_row["rank_delta_from_scouting"])
    score_delta = float(board_row["score_delta_from_scouting"])
    has_scout_reports = bool(board_row["has_scout_reports"])
    delta_size = abs(rank_delta)

    if not has_scout_reports:
        if rank_delta > 0:
            return _ensure_sentence(
                f"Moved up {delta_size} {_pluralize_spot(delta_size)} because other players shifted around the board; this player had no direct scout adjustment"
            )
        if rank_delta < 0:
            return _ensure_sentence(
                f"Moved down {delta_size} {_pluralize_spot(delta_size)} because other players shifted around the board; this player had no direct scout adjustment"
            )
        return "No direct scout adjustment; board slot stayed at the analytical baseline."

    if rank_delta > 0:
        if score_delta > 0.0:
            return _ensure_sentence(
                f"Finished {delta_size} {_pluralize_spot(delta_size)} above the analytical baseline after positive scout input"
            )
        return _ensure_sentence(
            f"Finished {delta_size} {_pluralize_spot(delta_size)} above the analytical baseline after scouting"
        )
    if rank_delta < 0:
        if score_delta < 0.0:
            return _ensure_sentence(
                f"Finished {delta_size} {_pluralize_spot(delta_size)} below the analytical baseline after negative scout input"
            )
        return _ensure_sentence(
            f"Finished {delta_size} {_pluralize_spot(delta_size)} below the analytical baseline after scouting"
        )
    if score_delta != 0.0:
        return "Scout input changed the score, but not the final board slot."
    return "Scout input did not change the final board slot."


def _disagreement_summary(
    board_row: dict[str, Any],
    aggregated_row: dict[str, Any] | None,
) -> str | None:
    if not bool(board_row["has_scout_reports"]):
        return None

    unique_scout_count = int(
        aggregated_row["unique_scout_count"] if aggregated_row is not None else board_row["unique_scout_count"]
    )
    if unique_scout_count < 2:
        return "Only one distinct scout contributed, so measured spread is not a true consensus signal."

    level = _clean_text(aggregated_row.get("disagreement_level")) if aggregated_row is not None else None
    if level == "low":
        return "Scout views are tightly aligned."
    if level == "medium":
        return "Scout views are directionally aligned, but not unanimous."
    if level == "high":
        return "Scout views are split, and the evaluation is volatile."
    return None


def _evaluation_caveat(
    board_row: dict[str, Any],
    aggregated_row: dict[str, Any] | None,
    role_projection_summary: str | None,
    strengths_summary: str | None,
    concerns_summary: str | None,
    evidence_summary: str | None,
) -> str | None:
    fragments: list[str] = []
    if not bool(board_row["has_scout_reports"]):
        fragments.append("No scout reports are available.")
        return " ".join(fragments)

    if board_row["coverage_status"] == "partially_scouted":
        fragments.append("Scout coverage is limited.")

    unique_scout_count = int(
        aggregated_row["unique_scout_count"] if aggregated_row is not None else board_row["unique_scout_count"]
    )
    if unique_scout_count < 2:
        fragments.append("Only one distinct scout contributed.")

    if aggregated_row is not None:
        avg_confidence = aggregated_row.get("avg_confidence_1_3")
        if avg_confidence is not None and float(avg_confidence) <= 1.5:
            fragments.append("Average scout confidence is low.")
        disagreement_level = _clean_text(aggregated_row.get("disagreement_level"))
        if disagreement_level == "high":
            fragments.append("Scout views are widely split.")

    if all(
        summary is None
        for summary in (
            role_projection_summary,
            strengths_summary,
            concerns_summary,
            evidence_summary,
        )
    ):
        fragments.append("No deterministic scout-text consensus is available.")

    if not fragments:
        return None
    return " ".join(fragments)


def _explanation_summary(
    board_row: dict[str, Any],
    riser_faller_reason: str,
    role_projection_summary: str | None,
    strengths_summary: str | None,
    evaluation_caveat: str | None,
) -> str:
    parts = [
        f"Ranked #{int(board_row['final_rank'])} overall and #{int(board_row['position_rank'])} at {board_row['position']}.",
        _ensure_sentence(riser_faller_reason),
    ]
    if role_projection_summary is not None:
        parts.append(_ensure_sentence(f"Role projection: {role_projection_summary}"))
    elif strengths_summary is not None:
        parts.append(_ensure_sentence(f"Strengths summary: {strengths_summary}"))
    if evaluation_caveat is not None:
        parts.append(_ensure_sentence(f"Caveat: {evaluation_caveat}"))
    return " ".join(parts)
def _trait_rows(aggregated_row: dict[str, Any] | None) -> list[tuple[int, str, float, float | None]]:
    if aggregated_row is None or not bool(aggregated_row["has_scout_reports"]):
        return []

    rows: list[tuple[int, str, float, float | None]] = []
    for slot in TRAIT_SLOT_VALUES:
        name = _clean_text(aggregated_row.get(f"trait_{slot}_name"))
        mean = aggregated_row.get(f"trait_{slot}_mean_1_5")
        std = aggregated_row.get(f"trait_{slot}_std_1_5")
        if name is None or _is_missing(mean):
            continue
        rows.append((slot, name, float(mean), None if _is_missing(std) else float(std)))
    return rows


def trait_card_fields(aggregated_row: dict[str, Any] | None) -> dict[str, Any]:
    trait_rows = _trait_rows(aggregated_row)
    if not trait_rows:
        return {
            "trait_consensus_summary": None,
            "top_trait_1_name": None,
            "top_trait_1_mean_1_5": None,
            "top_trait_2_name": None,
            "top_trait_2_mean_1_5": None,
            "most_volatile_trait_name": None,
            "most_volatile_trait_std_1_5": None,
        }

    ranked_traits = sorted(trait_rows, key=lambda item: (-item[2], item[1], item[0]))
    volatile_traits = [row for row in trait_rows if row[3] is not None]
    volatile_trait = None
    if volatile_traits:
        volatile_trait = max(volatile_traits, key=lambda item: (float(item[3]), item[1], -item[0]))

    top_trait_1 = ranked_traits[0]
    top_trait_2 = ranked_traits[1] if len(ranked_traits) > 1 else None

    summary_parts = []
    if top_trait_2 is not None:
        summary_parts.append(f"Top graded traits: {top_trait_1[1]} and {top_trait_2[1]}.")
    else:
        summary_parts.append(f"Top graded trait: {top_trait_1[1]}.")
    if volatile_trait is not None:
        summary_parts.append(f"Most variable trait: {volatile_trait[1]}.")

    return {
        "trait_consensus_summary": " ".join(summary_parts),
        "top_trait_1_name": top_trait_1[1],
        "top_trait_1_mean_1_5": top_trait_1[2],
        "top_trait_2_name": None if top_trait_2 is None else top_trait_2[1],
        "top_trait_2_mean_1_5": None if top_trait_2 is None else top_trait_2[2],
        "most_volatile_trait_name": None if volatile_trait is None else volatile_trait[1],
        "most_volatile_trait_std_1_5": None if volatile_trait is None else volatile_trait[3],
    }
