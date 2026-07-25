from __future__ import annotations

from collections import Counter, defaultdict
from typing import Any

from .schema_contract import TRAIT_SLOT_VALUES, validate_aggregated_scouts, validate_dataset, utc_now_naive


CONFIDENCE_WEIGHTS = {
    1: 0.75,
    2: 1.00,
    3: 1.20,
}
REPORT_SCORE_OVERALL_WEIGHT = 0.55
REPORT_SCORE_TRAIT_WEIGHT = 0.45
RELIABILITY_K = 3.0
DISAGREEMENT_LOW_THRESHOLD = 0.075
DISAGREEMENT_HIGH_THRESHOLD = 0.150
DISAGREEMENT_FLOOR = 0.50
DISAGREEMENT_SLOPE = 1.25
SCOUT_ADJUSTMENT_ALPHA = 8.0
SCOUT_ADJUSTMENT_CAP = 4.0
MIN_POSITION_CENTERING_SAMPLE = 3


def _build_position_trait_lookup(position_trait_map: list[dict[str, Any]]) -> dict[tuple[str, int], str]:
    return {
        (str(row["position"]), int(row["trait_slot"])): str(row["trait_name"])
        for row in position_trait_map
        if row["is_active"]
    }


def _confidence_weight(confidence_1_3: int) -> float:
    return CONFIDENCE_WEIGHTS[int(confidence_1_3)]


def _normalize_overall_grade(overall_grade_1_7: float) -> float:
    return (float(overall_grade_1_7) - 1.0) / 6.0


def _normalize_trait_grade(trait_grade_1_5: float) -> float:
    return (float(trait_grade_1_5) - 1.0) / 4.0


def _mean(values: list[float]) -> float | None:
    if not values:
        return None
    return sum(values) / len(values)


def _weighted_mean(values: list[float], weights: list[float]) -> float | None:
    if not values:
        return None
    return sum(value * weight for value, weight in zip(values, weights, strict=True)) / sum(weights)


def _weighted_std(values: list[float], weights: list[float]) -> float | None:
    if not values:
        return None
    if len(values) == 1:
        return 0.0
    weighted_avg = _weighted_mean(values, weights)
    variance = (
        sum(weight * ((value - weighted_avg) ** 2) for value, weight in zip(values, weights, strict=True))
        / sum(weights)
    )
    return variance**0.5


def _clip(value: float, lower: float, upper: float) -> float:
    return max(lower, min(upper, value))


def _prepare_report_row(report: dict[str, Any]) -> dict[str, Any]:
    row = dict(report)
    confidence_weight = _confidence_weight(int(row["confidence_1_3"]))
    overall_norm = _normalize_overall_grade(float(row["overall_grade_1_7"]))
    trait_norms: list[float] = []
    for slot in TRAIT_SLOT_VALUES:
        trait_norm = _normalize_trait_grade(float(row[f"trait_{slot}_grade_1_5"]))
        row[f"trait_{slot}_norm"] = trait_norm
        trait_norms.append(trait_norm)

    trait_norm_mean = _mean(trait_norms)
    row["confidence_weight"] = confidence_weight
    row["overall_norm"] = overall_norm
    row["trait_norm_mean"] = trait_norm_mean
    row["report_score"] = (
        REPORT_SCORE_OVERALL_WEIGHT * overall_norm
        + REPORT_SCORE_TRAIT_WEIGHT * trait_norm_mean
    )
    return row


def _prepare_reports(scout_reports: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [_prepare_report_row(report) for report in scout_reports]


def prepare_report_scores(scout_reports: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return _prepare_reports(scout_reports)


def _group_reports_by_player(prepared_reports: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    by_player: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for report in prepared_reports:
        by_player[str(report["player_id"])].append(report)
    return dict(by_player)


def _deterministic_mode(values: list[str | None]) -> str | None:
    cleaned = [str(value).strip() for value in values if value and str(value).strip()]
    if not cleaned:
        return None
    counts = Counter(cleaned).most_common(2)
    if len(counts) > 1 and counts[0][1] == counts[1][1]:
        return None
    return counts[0][0]


def _collapse_same_scout_reports(player_reports: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not player_reports:
        return []

    by_scout: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for report in player_reports:
        by_scout[str(report["scout_id"])].append(report)

    collapsed: list[dict[str, Any]] = []
    for scout_id, scout_reports in by_scout.items():
        if len(scout_reports) == 1:
            collapsed.append(dict(scout_reports[0]))
            continue

        representative = max(scout_reports, key=lambda report: report["report_date"])
        collapsed_row = dict(representative)
        numeric_fields = [
            "overall_grade_1_7",
            "overall_norm",
            "trait_norm_mean",
            "report_score",
            "confidence_weight",
        ]
        for slot in TRAIT_SLOT_VALUES:
            numeric_fields.append(f"trait_{slot}_grade_1_5")
            numeric_fields.append(f"trait_{slot}_norm")

        for field in numeric_fields:
            collapsed_row[field] = _mean([float(report[field]) for report in scout_reports])

        collapsed_row["confidence_weight"] = _mean(
            [float(report["confidence_weight"]) for report in scout_reports]
        )
        collapsed_row["scout_id"] = scout_id
        text_fields = (
            "role_projection",
            "strengths",
            "concerns",
            "evidence_notes",
            "early_field_reason",
            "early_field_blockers",
        )
        for field in text_fields:
            unique_values = {
                str(report[field]).strip()
                for report in scout_reports
                if report.get(field) and str(report[field]).strip()
            }
            collapsed_row[field] = unique_values.pop() if len(unique_values) == 1 else None
        collapsed.append(collapsed_row)
    return collapsed


def _compute_coverage_status(report_count: int) -> str:
    if report_count <= 0:
        return "unscouted"
    if report_count <= 2:
        return "partially_scouted"
    return "scouted"


def _compute_reliability_factor(scout_report_count: int, k: float = RELIABILITY_K) -> float:
    if scout_report_count <= 0:
        return 0.0
    return scout_report_count / (scout_report_count + k)


def _aggregate_player_numeric(
    raw_player_reports: list[dict[str, Any]],
    collapsed_player_reports: list[dict[str, Any]],
) -> dict[str, Any]:
    scout_report_count = len(raw_player_reports)
    unique_scout_count = len({str(report["scout_id"]) for report in raw_player_reports})
    avg_confidence = _mean([float(report["confidence_1_3"]) for report in raw_player_reports])
    reliability_factor = _compute_reliability_factor(scout_report_count)

    if not collapsed_player_reports:
        return {
            "has_scout_reports": False,
            "coverage_status": _compute_coverage_status(scout_report_count),
            "scout_report_count": scout_report_count,
            "unique_scout_count": unique_scout_count,
            "avg_confidence_1_3": avg_confidence,
            "reliability_factor": reliability_factor,
            "scout_mean_score": None,
            "scout_score_std": None,
            "scout_score_min": None,
            "scout_score_max": None,
            "scout_overall_grade_mean_1_7": None,
            "scout_overall_grade_std_1_7": None,
            **{
                f"trait_{slot}_mean_1_5": None
                for slot in TRAIT_SLOT_VALUES
            },
            **{
                f"trait_{slot}_std_1_5": None
                for slot in TRAIT_SLOT_VALUES
            },
        }

    weights = [float(report["confidence_weight"]) for report in collapsed_player_reports]
    report_scores = [float(report["report_score"]) for report in collapsed_player_reports]
    overall_grades = [float(report["overall_grade_1_7"]) for report in collapsed_player_reports]

    aggregated = {
        "has_scout_reports": True,
        "coverage_status": _compute_coverage_status(scout_report_count),
        "scout_report_count": scout_report_count,
        "unique_scout_count": unique_scout_count,
        "avg_confidence_1_3": avg_confidence,
        "reliability_factor": reliability_factor,
        "scout_mean_score": _weighted_mean(report_scores, weights),
        "scout_score_std": _weighted_std(report_scores, weights),
        "scout_score_min": min(report_scores),
        "scout_score_max": max(report_scores),
        "scout_overall_grade_mean_1_7": _weighted_mean(overall_grades, weights),
        "scout_overall_grade_std_1_7": _weighted_std(overall_grades, weights),
    }
    for slot in TRAIT_SLOT_VALUES:
        slot_values = [float(report[f"trait_{slot}_grade_1_5"]) for report in collapsed_player_reports]
        aggregated[f"trait_{slot}_mean_1_5"] = _weighted_mean(slot_values, weights)
        aggregated[f"trait_{slot}_std_1_5"] = _weighted_std(slot_values, weights)
    return aggregated


def _build_position_baselines(
    player_numeric_rows: list[dict[str, Any]],
    min_scouted_players: int = MIN_POSITION_CENTERING_SAMPLE,
) -> dict[str, float | None]:
    by_position: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in player_numeric_rows:
        if row["scout_mean_score"] is not None:
            by_position[str(row["position"])].append(row)

    baselines: dict[str, float | None] = {}
    for position, rows in by_position.items():
        if len(rows) < min_scouted_players:
            baselines[position] = None
            continue
        scores = [float(row["scout_mean_score"]) for row in rows]
        weights = [float(row["reliability_factor"]) for row in rows]
        baselines[position] = _weighted_mean(scores, weights)
    return baselines


def _compute_centered_signal(
    position: str,
    scout_mean_score: float | None,
    baselines: dict[str, float | None],
) -> float | None:
    if scout_mean_score is None:
        return None
    baseline = baselines.get(position)
    if baseline is None:
        return 0.0
    return scout_mean_score - baseline


def _compute_disagreement_penalty(scout_score_std: float | None) -> float | None:
    if scout_score_std is None:
        return None
    return max(DISAGREEMENT_FLOOR, 1 - DISAGREEMENT_SLOPE * scout_score_std)


def _compute_disagreement_level(scout_score_std: float | None) -> str | None:
    if scout_score_std is None:
        return None
    if scout_score_std < DISAGREEMENT_LOW_THRESHOLD:
        return "low"
    if scout_score_std < DISAGREEMENT_HIGH_THRESHOLD:
        return "medium"
    return "high"


def _compute_effective_scout_signal(
    centered_signal: float,
    reliability_factor: float,
    disagreement_penalty: float,
) -> float:
    return centered_signal * reliability_factor * disagreement_penalty


def _compute_scout_adjustment(
    effective_signal: float,
    alpha: float = SCOUT_ADJUSTMENT_ALPHA,
    cap: float = SCOUT_ADJUSTMENT_CAP,
) -> float:
    return _clip(alpha * effective_signal, -cap, cap)


def _build_text_outputs(
    collapsed_player_reports: list[dict[str, Any]],
    include_optional_text: bool = False,
) -> dict[str, Any]:
    outputs = {
        "consensus_role_projection": _deterministic_mode(
            [report.get("role_projection") for report in collapsed_player_reports]
        ),
        "strengths_summary": None,
        "concerns_summary": None,
        "evidence_summary": None,
        "early_field_summary": None,
        "early_blockers_summary": None,
    }
    if not include_optional_text:
        return outputs

    outputs.update(
        {
            "strengths_summary": _deterministic_mode([report.get("strengths") for report in collapsed_player_reports]),
            "concerns_summary": _deterministic_mode([report.get("concerns") for report in collapsed_player_reports]),
            "evidence_summary": _deterministic_mode(
                [report.get("evidence_notes") for report in collapsed_player_reports]
            ),
            "early_field_summary": _deterministic_mode(
                [report.get("early_field_reason") for report in collapsed_player_reports]
            ),
            "early_blockers_summary": _deterministic_mode(
                [report.get("early_field_blockers") for report in collapsed_player_reports]
            ),
        }
    )
    return outputs


def _base_row(
    player: dict[str, Any],
    trait_lookup: dict[tuple[str, int], str],
    aggregation_run_id: str,
    aggregation_version: str,
    created_at: Any,
) -> dict[str, Any]:
    row: dict[str, Any] = {
        "player_id": player["player_id"],
        "aggregation_run_id": aggregation_run_id,
        "aggregation_version": aggregation_version,
        "draft_cycle": player["draft_cycle"],
        "position": player["position"],
        "created_at": created_at,
        "consensus_role_projection": None,
        "strengths_summary": None,
        "concerns_summary": None,
        "evidence_summary": None,
        "early_field_summary": None,
        "early_blockers_summary": None,
        "disagreement_level": None,
        "scout_interpretation_flag": None,
    }
    for slot in TRAIT_SLOT_VALUES:
        row[f"trait_{slot}_name"] = trait_lookup[(player["position"], slot)]
    return row


def _build_unscouted_row(
    player: dict[str, Any],
    trait_lookup: dict[tuple[str, int], str],
    aggregation_run_id: str,
    aggregation_version: str,
    created_at: Any,
) -> dict[str, Any]:
    row = _base_row(player, trait_lookup, aggregation_run_id, aggregation_version, created_at)
    row.update(
        {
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
        }
    )
    for slot in TRAIT_SLOT_VALUES:
        row[f"trait_{slot}_mean_1_5"] = None
        row[f"trait_{slot}_std_1_5"] = None
    return row


def _build_scouted_row(
    player: dict[str, Any],
    trait_lookup: dict[tuple[str, int], str],
    numeric_agg: dict[str, Any],
    centered_signal: float,
    text_outputs: dict[str, Any],
    aggregation_run_id: str,
    aggregation_version: str,
    created_at: Any,
) -> dict[str, Any]:
    row = _base_row(player, trait_lookup, aggregation_run_id, aggregation_version, created_at)
    disagreement_penalty = _compute_disagreement_penalty(numeric_agg["scout_score_std"])
    effective_signal = _compute_effective_scout_signal(
        centered_signal,
        float(numeric_agg["reliability_factor"]),
        float(disagreement_penalty),
    )
    scout_adjustment = _compute_scout_adjustment(effective_signal)

    row.update(numeric_agg)
    row.update(
        {
            "scout_signal_centered": centered_signal,
            "disagreement_penalty": disagreement_penalty,
            "effective_scout_signal": effective_signal,
            "scout_adjustment": scout_adjustment,
            "disagreement_level": _compute_disagreement_level(numeric_agg["scout_score_std"]),
        }
    )
    row.update(text_outputs)
    return row


def _build_player_row(
    player: dict[str, Any],
    trait_lookup: dict[tuple[str, int], str],
    numeric_agg: dict[str, Any],
    centered_signal: float | None,
    text_outputs: dict[str, Any],
    aggregation_run_id: str,
    aggregation_version: str,
    created_at: Any,
) -> dict[str, Any]:
    if not numeric_agg["has_scout_reports"]:
        return _build_unscouted_row(player, trait_lookup, aggregation_run_id, aggregation_version, created_at)
    return _build_scouted_row(
        player,
        trait_lookup,
        numeric_agg,
        float(centered_signal),
        text_outputs,
        aggregation_run_id,
        aggregation_version,
        created_at,
    )


def _validate_aggregated_output(rows: list[dict[str, Any]], position_trait_map: list[dict[str, Any]]) -> None:
    validate_aggregated_scouts(rows, position_trait_map)


def aggregate_scout_reports(
    players: list[dict[str, Any]],
    position_trait_map: list[dict[str, Any]],
    scout_reports: list[dict[str, Any]],
    aggregation_run_id: str,
    aggregation_version: str,
    reliability_k: float = RELIABILITY_K,
    alpha: float = SCOUT_ADJUSTMENT_ALPHA,
    adjustment_cap: float = SCOUT_ADJUSTMENT_CAP,
    created_at=None,
    include_optional_text: bool = False,
) -> list[dict[str, Any]]:
    created_at = created_at or utc_now_naive()
    validate_dataset(
        players=players,
        position_trait_map=position_trait_map,
        scout_reports=scout_reports,
    )
    if reliability_k != RELIABILITY_K or alpha != SCOUT_ADJUSTMENT_ALPHA or adjustment_cap != SCOUT_ADJUSTMENT_CAP:
        raise ValueError("aggregate_scout_reports currently requires default v1 scoring constants.")

    trait_lookup = _build_position_trait_lookup(position_trait_map)
    prepared_reports = _prepare_reports(scout_reports)
    raw_reports_by_player = _group_reports_by_player(prepared_reports)

    player_numeric_rows: list[dict[str, Any]] = []
    collapsed_reports_by_player: dict[str, list[dict[str, Any]]] = {}
    for player in players:
        player_id = str(player["player_id"])
        raw_player_reports = raw_reports_by_player.get(player_id, [])
        collapsed_player_reports = _collapse_same_scout_reports(raw_player_reports)
        collapsed_reports_by_player[player_id] = collapsed_player_reports
        player_numeric = {
            "player_id": player_id,
            "position": player["position"],
            **_aggregate_player_numeric(raw_player_reports, collapsed_player_reports),
        }
        player_numeric_rows.append(player_numeric)

    position_baselines = _build_position_baselines(player_numeric_rows)
    numeric_by_player = {row["player_id"]: row for row in player_numeric_rows}

    aggregated_rows: list[dict[str, Any]] = []
    for player in players:
        player_id = str(player["player_id"])
        numeric_agg = numeric_by_player[player_id]
        centered_signal = _compute_centered_signal(
            str(player["position"]),
            numeric_agg["scout_mean_score"],
            position_baselines,
        )
        text_outputs = _build_text_outputs(
            collapsed_reports_by_player[player_id],
            include_optional_text=include_optional_text,
        )
        aggregated_rows.append(
            _build_player_row(
                player,
                trait_lookup,
                numeric_agg,
                centered_signal,
                text_outputs,
                aggregation_run_id,
                aggregation_version,
                created_at,
            )
        )

    _validate_aggregated_output(aggregated_rows, position_trait_map)
    return aggregated_rows
