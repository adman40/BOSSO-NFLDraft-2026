from __future__ import annotations

import csv
import json
import math
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from statistics import median, pstdev
from typing import Any

from .schema_contract import (
    POSITION_GROUP_VALUES,
    POSITION_VALUES,
    TABLE_SCHEMAS,
    build_expected_player_ids,
    utc_now_naive,
    validate_analytical_scores,
    validate_aggregated_scouts_processed,
)


CORE_FEATURES = ("production", "athleticism", "experience")
POSITION_TO_FAMILY = {
    "QB": "QB",
    "RB": "SKILL",
    "WR": "SKILL",
    "TE": "TE",
    "OT": "OL",
    "IOL": "OL",
    "EDGE": "FRONT",
    "DT": "FRONT",
    "LB": "LB",
    "CB": "DB",
    "S": "DB",
    "K": "ST",
    "P": "ST",
    "LS": "ST",
}
MIN_EXACT_POSITION_SAMPLE = 8
MISSING_NFL_GRADE_COMPLETENESS_PENALTY = 0.15
CONFIDENCE_FACTOR_FLOOR = 0.45
CONFIDENCE_FACTOR_SPREAD = 0.55
POSITION_BONUS_SLOPE = 0.0
POSITION_BONUS_CAP = 0.0
EXPERIENCE_PCTL_FLOOR = 25.0   # minimum experience_component; prevents evidence starvation for young/limited-game prospects
EXPERIENCE_PCTL_CEILING = 75.0  # maximum experience_component; prevents experience inflation in thin position pools
ELITE_ANCHOR_THRESHOLD = 58.0
ELITE_ANCHOR_ALPHA = 0.05
ELITE_ANCHOR_SHARE_CAP = 0.92

FAMILY_CONFIG: dict[str, dict[str, float]] = {
    "QB": {"production": 0.00, "athleticism": 0.00, "experience": 1.00, "anchor_share": 0.92},
    "SKILL": {"production": 0.42, "athleticism": 0.25, "experience": 0.33, "anchor_share": 0.64},
    "TE": {"production": 0.40, "athleticism": 0.35, "experience": 0.25, "anchor_share": 0.65},
    "OL": {"production": 0.00, "athleticism": 0.25, "experience": 0.75, "anchor_share": 0.84},
    "FRONT": {"production": 0.45, "athleticism": 0.25, "experience": 0.30, "anchor_share": 0.78},
    "LB": {"production": 0.25, "athleticism": 0.35, "experience": 0.40, "anchor_share": 0.79},
    "DB": {"production": 0.12, "athleticism": 0.50, "experience": 0.38, "anchor_share": 0.80},
    "ST": {"production": 0.00, "athleticism": 0.40, "experience": 0.60, "anchor_share": 0.60},
}

POSITION_PERCENTILE_COMPRESSION_CONFIG: dict[tuple[str, str], tuple[float, float]] = {
    ("WR", "production"): (80.0, 0.35),
    ("CB", "production"): (75.0, 0.30),
}

FAMILY_PERCENTILE_COMPRESSION_CONFIG: dict[tuple[str, str], tuple[float, float]] = {
    ("TE", "athleticism"): (85.0, 0.45),
    ("OL", "athleticism"): (75.0, 0.35),
    ("LB", "production"): (80.0, 0.40),
    ("DB", "production"): (80.0, 0.40),
    ("FRONT", "production"): (85.0, 0.60),
    ("FRONT", "athleticism"): (90.0, 0.60),
}

REDISTRIBUTION_RULES: dict[tuple[str, str], tuple[float, str | None]] = {
    ("QB", "production"): (0.25, None),
    ("QB", "athleticism"): (0.40, None),
    ("QB", "experience"): (0.50, None),
    ("SKILL", "production"): (0.25, None),
    ("SKILL", "athleticism"): (0.40, None),
    ("SKILL", "experience"): (0.50, None),
    ("TE", "production"): (0.25, None),
    ("TE", "athleticism"): (0.40, None),
    ("TE", "experience"): (0.50, None),
    ("FRONT", "production"): (0.25, None),
    ("FRONT", "athleticism"): (0.40, None),
    ("FRONT", "experience"): (0.50, None),
    ("LB", "production"): (0.25, None),
    ("LB", "athleticism"): (0.40, None),
    ("LB", "experience"): (0.50, None),
    ("DB", "production"): (0.25, None),
    ("DB", "athleticism"): (0.40, None),
    ("DB", "experience"): (0.50, None),
    ("OL", "athleticism"): (0.35, "experience"),
    ("OL", "experience"): (0.35, "athleticism"),
    ("ST", "athleticism"): (0.35, "experience"),
    ("ST", "experience"): (0.35, "athleticism"),
}

DIAGNOSTIC_COLUMNS = [
    "player_id",
    "player_name",
    "position",
    "score_family",
    "anchor_score",
    "anchor_for_blend",
    "anchor_share",
    "effective_anchor_share",
    "scouting_score_raw",
    "scout_anchor_delta",
    "effective_scout_weight",
    "effective_scout_delta_cap",
    "scout_layer_key",
    "scout_confidence_mult",
    "scout_coverage_mult",
    "scout_unique_scout_mult",
    "scout_reliability_mult",
    "scout_disagreement_mult",
    "scout_support_mult",
    "scout_delta_capped",
    "production_percentile_raw",
    "athleticism_percentile_raw",
    "production_component",
    "athleticism_component",
    "experience_component",
    "core_evidence_score",
    "weighted_completeness",
    "confidence_factor",
    "exact_position_sample_size",
    "exact_position_percentile",
    "family_percentile",
    "position_percentile_mode",
    "position_score_index",
    "position_bonus",
    "raw_blend_score",
    "confidence_adjusted_score",
    "base_score_v2_pre_scale",
    "base_score_v2",
    "shrinkage_amount",
    "model_uncertainty",
    "missing_production",
    "missing_athleticism",
    "missing_experience",
    "missing_nfl_grade",
    "missing_consensus_proxy",
    "missing_feature_rule_ids",
    "redistributed_weight_total",
    "shrinkage_weight_total",
]


@dataclass(frozen=True)
class RedistributionResult:
    redistributed_weights: dict[str, float]
    shrinkage_loss_weight: float
    completeness_penalty: float
    rule_id: str


@dataclass(frozen=True)
class AnalyticalScoringResult:
    analytical_scores: list[dict[str, Any]]
    diagnostics_rows: list[dict[str, Any]]
    validation_summary: dict[str, Any]
    row_validation_errors: list[dict[str, Any]]
    acceptance_failures: list[dict[str, Any]]


@dataclass(frozen=True)
class ScoutLayerConfig:
    overall_weight: float
    trait_weight: float
    scout_weight: float
    delta_cap_pts: float


SCOUT_LAYER_DEFAULT = ScoutLayerConfig(
    overall_weight=0.65,
    trait_weight=0.35,
    scout_weight=0.15,
    delta_cap_pts=6.0,
)

SCOUT_LAYER_OVERRIDES: dict[str, ScoutLayerConfig] = {
    "SKILL": ScoutLayerConfig(0.60, 0.40, 0.12, 4.5),
    "TE": ScoutLayerConfig(0.65, 0.35, 0.22, 7.0),
    "LB": ScoutLayerConfig(0.65, 0.35, 0.22, 7.0),
    "DB": ScoutLayerConfig(0.65, 0.35, 0.20, 6.0),
    "CB": ScoutLayerConfig(0.60, 0.40, 0.18, 6.0),
    "S": ScoutLayerConfig(0.70, 0.30, 0.24, 8.0),
    "OL": ScoutLayerConfig(0.70, 0.30, 0.22, 7.0),
    "OT": ScoutLayerConfig(0.75, 0.25, 0.24, 8.0),
    "IOL": ScoutLayerConfig(0.65, 0.35, 0.18, 6.0),
    "FRONT": ScoutLayerConfig(0.60, 0.40, 0.20, 7.0),
    "QB": ScoutLayerConfig(0.75, 0.25, 0.28, 9.0),
}

SCOUT_POSITION_OVERRIDE_KEYS = frozenset({"CB", "S", "OT", "IOL"})


def _clamp(value: float, lower: float, upper: float) -> float:
    return max(lower, min(upper, value))


def _compress_percentile(percentile: float, knee: float, slope: float) -> float:
    if percentile <= knee:
        return _clamp(percentile, 0.0, 100.0)
    return _clamp(knee + (slope * (percentile - knee)), 0.0, 100.0)


def _apply_feature_compression(position: str, family: str, feature: str, percentile: float | None) -> float | None:
    if percentile is None:
        return None
    config = POSITION_PERCENTILE_COMPRESSION_CONFIG.get((position, feature))
    if config is None:
        config = FAMILY_PERCENTILE_COMPRESSION_CONFIG.get((family, feature))
    if config is None:
        return percentile
    knee, slope = config
    return _compress_percentile(float(percentile), knee, slope)


def _effective_anchor_share(base_anchor_share: float, anchor_score: float) -> float:
    amplified = base_anchor_share + (ELITE_ANCHOR_ALPHA * max(0.0, anchor_score - ELITE_ANCHOR_THRESHOLD))
    return _clamp(amplified, 0.0, ELITE_ANCHOR_SHARE_CAP)


def _select_run_rows(rows: list[dict[str, Any]], run_field: str, run_id: str, table_name: str) -> list[dict[str, Any]]:
    selected = [row for row in rows if str(row.get(run_field)) == run_id]
    if not selected:
        raise ValueError(f"{table_name} does not contain any rows for {run_field}='{run_id}'.")
    keys = [str(row["player_id"]) for row in selected]
    if len(keys) != len(set(keys)):
        raise ValueError(
            f"{table_name} contains duplicate rows for the same player within {run_field}='{run_id}'."
        )
    return selected


def _scout_layer_key(position: str, family: str) -> str:
    if position in SCOUT_POSITION_OVERRIDE_KEYS:
        return position
    if family in SCOUT_LAYER_OVERRIDES:
        return family
    return "DEFAULT"


def _scout_layer_config(position: str, family: str) -> tuple[str, ScoutLayerConfig]:
    key = _scout_layer_key(position, family)
    return key, SCOUT_LAYER_OVERRIDES.get(key, SCOUT_LAYER_DEFAULT)


def _safe_float(value: Any, default: float = 0.0) -> float:
    if value is None:
        return default
    return float(value)


def _sign(value: float) -> int:
    if value > 0:
        return 1
    if value < 0:
        return -1
    return 0


def _confidence_multiplier(avg_confidence_1_3: float | None) -> float:
    if avg_confidence_1_3 is None:
        return 0.35
    if avg_confidence_1_3 <= 1.5:
        return 0.35
    if avg_confidence_1_3 <= 2.25:
        return 0.65
    return 1.0


def _coverage_multiplier(coverage_status: str | None) -> float:
    if coverage_status == "scouted":
        return 1.0
    if coverage_status == "partially_scouted":
        return 0.55
    return 0.0


def _unique_scout_multiplier(unique_scout_count: int | None) -> float:
    if unique_scout_count is None:
        return 0.60
    if int(unique_scout_count) <= 1:
        return 0.60
    return 1.0


def _is_missing(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, str) and not value.strip():
        return True
    return False


def _validate_dtype(value: Any, dtype: str) -> bool:
    if dtype == "string":
        return isinstance(value, str)
    if dtype == "Int64":
        return isinstance(value, int) and not isinstance(value, bool)
    if dtype == "Float64":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if dtype == "boolean":
        return isinstance(value, bool)
    if dtype == "datetime64[ns]":
        return isinstance(value, datetime)
    return True


def _coerce_optional_float(value: Any) -> tuple[float | None, bool]:
    if value is None:
        return None, False
    if isinstance(value, (int, float)):
        if math.isnan(float(value)) or math.isinf(float(value)):
            return None, True
        return float(value), False
    text = str(value).strip()
    if not text or text.upper() == "NULL":
        return None, False
    try:
        coerced = float(text)
    except ValueError:
        return None, True
    if math.isnan(coerced) or math.isinf(coerced):
        return None, True
    return coerced, False


def _json_default(value: Any) -> Any:
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return str(value)


def _write_csv(path: Path, rows: list[dict[str, Any]], fieldnames: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({field: row.get(field) for field in fieldnames})


def _family_for_position(position: str) -> str:
    family = POSITION_TO_FAMILY.get(position)
    if family is None:
        raise ValueError(f"Unknown analytical family for position '{position}'.")
    return family


def _collect_player_validation_errors(players: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    errors: list[dict[str, Any]] = []
    schema = TABLE_SCHEMAS["players"]
    row_validity: list[bool] = [True] * len(players)

    for row_index, row in enumerate(players):
        if not isinstance(row, dict):
            errors.append(
                {
                    "player_id": None,
                    "row_index": row_index,
                    "code": "invalid_player_row_type",
                    "message": "Player row must be a dict.",
                }
            )
            row_validity[row_index] = False
            continue

        for column, spec in schema.items():
            if column not in row:
                if spec.required:
                    errors.append(
                        {
                            "player_id": row.get("player_id"),
                            "row_index": row_index,
                            "code": "missing_player_column",
                            "message": f"Player row is missing required column '{column}'.",
                        }
                    )
                    row_validity[row_index] = False
                continue

            value = row[column]
            if spec.required and _is_missing(value):
                errors.append(
                    {
                        "player_id": row.get("player_id"),
                        "row_index": row_index,
                        "code": "missing_player_value",
                        "message": f"Player row has blank required column '{column}'.",
                    }
                )
                row_validity[row_index] = False
                continue
            if not _is_missing(value) and not _validate_dtype(value, spec.dtype):
                errors.append(
                    {
                        "player_id": row.get("player_id"),
                        "row_index": row_index,
                        "code": "invalid_player_dtype",
                        "message": f"Player row column '{column}' expected {spec.dtype}.",
                    }
                )
                row_validity[row_index] = False

        if "position" in row and not _is_missing(row.get("position")) and row["position"] not in POSITION_VALUES:
            errors.append(
                {
                    "player_id": row.get("player_id"),
                    "row_index": row_index,
                    "code": "invalid_player_position",
                    "message": f"Player row has invalid position '{row['position']}'.",
                }
            )
            row_validity[row_index] = False
        if "position_group" in row and not _is_missing(row.get("position_group")) and row["position_group"] not in POSITION_GROUP_VALUES:
            errors.append(
                {
                    "player_id": row.get("player_id"),
                    "row_index": row_index,
                    "code": "invalid_player_position_group",
                    "message": f"Player row has invalid position_group '{row['position_group']}'.",
                }
            )
            row_validity[row_index] = False

    player_id_to_indexes: dict[str, list[int]] = {}
    for row_index, row in enumerate(players):
        player_id = row.get("player_id") if isinstance(row, dict) else None
        if _is_missing(player_id):
            continue
        player_id_to_indexes.setdefault(str(player_id), []).append(row_index)
    for player_id, indexes in player_id_to_indexes.items():
        if len(indexes) <= 1:
            continue
        for row_index in indexes:
            errors.append(
                {
                    "player_id": player_id,
                    "row_index": row_index,
                    "code": "duplicate_player_id",
                    "message": "players.player_id must be unique.",
                }
            )
            row_validity[row_index] = False

    eligible_rows = [row for row_index, row in enumerate(players) if row_validity[row_index]]
    if eligible_rows:
        try:
            expected_ids = build_expected_player_ids(eligible_rows)
        except ValueError as exc:
            errors.append(
                {
                    "player_id": None,
                    "row_index": None,
                    "code": "player_id_generation_failure",
                    "message": str(exc),
                }
            )
            return [], errors
        eligible_iter = iter(expected_ids)
        for row_index, row in enumerate(players):
            if not row_validity[row_index]:
                continue
            expected = next(eligible_iter)
            if row["player_id"] != expected:
                errors.append(
                    {
                        "player_id": row["player_id"],
                        "row_index": row_index,
                        "code": "unexpected_player_id",
                        "message": f"players.player_id '{row['player_id']}' does not match deterministic expected id '{expected}'.",
                    }
                )

    valid_players = [dict(row) for row_index, row in enumerate(players) if row_validity[row_index]]
    return valid_players, errors


def resolve_missing_core_feature(
    family: str,
    missing_feature: str,
    present_features: list[str],
    base_weights: dict[str, float],
) -> RedistributionResult:
    if (family, missing_feature) not in REDISTRIBUTION_RULES:
        raise ValueError(f"No redistribution rule for family='{family}' missing_feature='{missing_feature}'.")

    redistribute_ratio, preferred_target = REDISTRIBUTION_RULES[(family, missing_feature)]
    missing_weight = float(base_weights[missing_feature])
    redistributed_total = missing_weight * redistribute_ratio
    shrinkage_loss_weight = missing_weight - redistributed_total

    redistributed_weights: dict[str, float] = {}
    target_features = [feature for feature in present_features if feature != missing_feature and base_weights[feature] > 0.0]
    if preferred_target is not None:
        target_features = [feature for feature in target_features if feature == preferred_target]

    if target_features and redistributed_total > 0.0:
        total_target_weight = sum(base_weights[feature] for feature in target_features)
        for feature in target_features:
            redistributed_weights[feature] = redistributed_total * (base_weights[feature] / total_target_weight)

    rule_id = f"{family.lower()}_{missing_feature}_missing"
    return RedistributionResult(
        redistributed_weights=redistributed_weights,
        shrinkage_loss_weight=shrinkage_loss_weight,
        completeness_penalty=0.0,
        rule_id=rule_id,
    )


def continuous_monotonic_piecewise_scale(value: float) -> float:
    if value <= 40.0:
        return 0.95 * value
    if value <= 75.0:
        return 38.0 + 1.08 * (value - 40.0)
    return 75.8 + 0.97 * (value - 75.0)


def _percentile_map(items: list[dict[str, Any]], value_key: str) -> dict[str, float]:
    if not items:
        return {}

    ordered = sorted(
        items,
        key=lambda row: (
            float(row[value_key]),
            str(row["player_name"]),
            str(row["player_id"]),
        ),
    )
    if len(ordered) == 1:
        return {str(ordered[0]["player_id"]): 50.0}

    percentiles: dict[str, float] = {}
    start_index = 0
    total = len(ordered)
    while start_index < total:
        tie_value = float(ordered[start_index][value_key])
        end_index = start_index
        while end_index + 1 < total and float(ordered[end_index + 1][value_key]) == tie_value:
            end_index += 1
        average_rank = ((start_index + 1) + (end_index + 1)) / 2.0
        percentile = 100.0 * (average_rank - 1.0) / (total - 1.0)
        for idx in range(start_index, end_index + 1):
            percentiles[str(ordered[idx]["player_id"])] = percentile
        start_index = end_index + 1
    return percentiles


def _pearson(values_a: list[float], values_b: list[float]) -> float | None:
    if len(values_a) != len(values_b) or len(values_a) < 2:
        return None
    mean_a = sum(values_a) / len(values_a)
    mean_b = sum(values_b) / len(values_b)
    numerator = sum((a - mean_a) * (b - mean_b) for a, b in zip(values_a, values_b, strict=True))
    denom_a = sum((a - mean_a) ** 2 for a in values_a)
    denom_b = sum((b - mean_b) ** 2 for b in values_b)
    denominator = math.sqrt(denom_a * denom_b)
    if denominator == 0.0:
        return None
    return numerator / denominator


def _paired_numeric_values(rows: list[dict[str, Any]], key_a: str, key_b: str) -> tuple[list[float], list[float]]:
    values_a: list[float] = []
    values_b: list[float] = []
    for row in rows:
        value_a = row.get(key_a)
        value_b = row.get(key_b)
        if value_a is None or value_b is None:
            continue
        values_a.append(float(value_a))
        values_b.append(float(value_b))
    return values_a, values_b


def _spearman(rows: list[dict[str, Any]], key_a: str, key_b: str) -> float | None:
    filtered = [
        row
        for row in rows
        if row.get(key_a) is not None and row.get(key_b) is not None
    ]
    if len(filtered) < 2:
        return None
    rank_a = _percentile_map([{**row, "metric": float(row[key_a])} for row in filtered], "metric")
    rank_b = _percentile_map([{**row, "metric": float(row[key_b])} for row in filtered], "metric")
    values_a = [rank_a[str(row["player_id"])] for row in filtered]
    values_b = [rank_b[str(row["player_id"])] for row in filtered]
    return _pearson(values_a, values_b)


def _one_factor_r_squared(rows: list[dict[str, Any]], dependent_key: str, independent_key: str) -> float | None:
    values_a, values_b = _paired_numeric_values(rows, dependent_key, independent_key)
    correlation = _pearson(values_a, values_b)
    if correlation is None:
        return None
    return correlation**2


def _nearest_percentile(values: list[float], percentile: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    if len(ordered) == 1:
        return ordered[0]
    index = math.ceil((percentile / 100.0) * len(ordered)) - 1
    index = max(0, min(len(ordered) - 1, index))
    return ordered[index]


def _score_gaps(rows: list[dict[str, Any]], score_key: str, start_rank: int, end_rank: int) -> dict[str, float | None]:
    ordered = sorted(rows, key=lambda row: -float(row[score_key]))
    if not ordered:
        return {"span": None, "median_adjacent_gap": None, "p90_adjacent_gap": None}
    start_index = min(max(start_rank - 1, 0), len(ordered) - 1)
    end_index = min(max(end_rank - 1, start_index), len(ordered) - 1)
    window = ordered[start_index : end_index + 1]
    if not window:
        return {"span": None, "median_adjacent_gap": None, "p90_adjacent_gap": None}
    scores = [float(row[score_key]) for row in window]
    gaps = [scores[idx] - scores[idx + 1] for idx in range(len(scores) - 1)]
    return {
        "span": scores[0] - scores[-1],
        "median_adjacent_gap": None if not gaps else median(gaps),
        "p90_adjacent_gap": None if not gaps else _nearest_percentile(gaps, 90.0),
    }


def _rank_map(rows: list[dict[str, Any]], score_key: str) -> dict[str, int]:
    ordered = sorted(
        rows,
        key=lambda row: (
            -(float(row[score_key]) if row.get(score_key) is not None else float("-inf")),
            str(row["player_name"]),
            str(row["player_id"]),
        ),
    )
    return {str(row["player_id"]): idx for idx, row in enumerate(ordered, start=1)}


def _movement_counts(
    model_rank_map: dict[str, int],
    reference_rank_map: dict[str, int],
    thresholds: tuple[int, ...] = (5, 10),
) -> dict[str, int]:
    counts: dict[str, int] = {}
    for threshold in thresholds:
        counts[f"moved_{threshold}_plus"] = sum(
            1
            for player_id, model_rank in model_rank_map.items()
            if abs(model_rank - reference_rank_map[player_id]) >= threshold
        )
    return counts


def _blend_position_percentile(
    exact_position_sample_size: int,
    exact_position_percentile: float | None,
    family_percentile: float,
    min_exact_position_sample: int = MIN_EXACT_POSITION_SAMPLE,
) -> tuple[float, str]:
    if exact_position_sample_size <= 0 or exact_position_percentile is None:
        return family_percentile, "family_fallback_zero_sample"
    if exact_position_sample_size >= min_exact_position_sample:
        return exact_position_percentile, "exact"
    weight = exact_position_sample_size / float(min_exact_position_sample)
    blended = (weight * exact_position_percentile) + ((1.0 - weight) * family_percentile)
    return blended, "shrunk_to_family"


def _analytical_rank_sort_key(row: dict[str, Any]) -> tuple[Any, ...]:
    return (
        -float(row["base_score_v2"]),
        -float(row["base_score_v2_pre_scale"]),
        -float(row["core_evidence_score"]),
        -float(row["anchor_score"]),
        str(row["player_name"]),
        str(row["player_id"]),
    )


def _expected_core_features(family: str) -> list[str]:
    weights = FAMILY_CONFIG[family]
    return [feature for feature in CORE_FEATURES if weights[feature] > 0.0]


def _build_validation_summary(
    diagnostics_rows: list[dict[str, Any]],
    row_validation_errors: list[dict[str, Any]],
    *,
    proxy_baseline_rows: list[dict[str, Any]] | None = None,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    valid_row_count = len(diagnostics_rows)
    invalid_row_count = len(row_validation_errors)
    summary: dict[str, Any] = {
        "row_validation_errors": row_validation_errors,
        "acceptance_failures": [],
        "movement_counts_are_informational_only": True,
        "proxy_baseline_definition": "explicit_proxy_baseline_input",
        "proxy_baseline_supplied": proxy_baseline_rows is not None,
        "valid_row_count": valid_row_count,
        "invalid_row_count": invalid_row_count,
        "total_row_count": valid_row_count + invalid_row_count,
        "is_promotable": True,
        "consensus_proxy_usage": {
            "used_only_in_anchor_score": True,
        },
    }
    acceptance_failures: list[dict[str, Any]] = []
    if row_validation_errors:
        acceptance_failures.append(
            {
                "code": "row_validation_errors_present",
                "message": "Row validation errors are present; the run is not promotable.",
            }
        )
        summary["is_promotable"] = False
    if not diagnostics_rows:
        acceptance_failures.append(
            {
                "code": "no_valid_rows_scored",
                "message": "No valid analytical rows were available for scoring.",
            }
        )
        summary["acceptance_failures"] = acceptance_failures
        return summary, acceptance_failures

    diagnostics_rows = sorted(diagnostics_rows, key=_analytical_rank_sort_key)
    family_counts: dict[str, int] = {}
    position_counts: dict[str, int] = {}
    for row in diagnostics_rows:
        family_counts[str(row["score_family"])] = family_counts.get(str(row["score_family"]), 0) + 1
        position_counts[str(row["position"])] = position_counts.get(str(row["position"]), 0) + 1

    base_scores = [float(row["base_score_v2"]) for row in diagnostics_rows]
    completeness_values = [float(row["weighted_completeness"]) for row in diagnostics_rows]
    shrinkage_values = [float(row["shrinkage_amount"]) for row in diagnostics_rows]
    uncertainty_values = [float(row["model_uncertainty"]) for row in diagnostics_rows]

    summary["score_distribution"] = {
        "count": len(base_scores),
        "min": min(base_scores),
        "max": max(base_scores),
        "mean": sum(base_scores) / len(base_scores),
        "stddev": pstdev(base_scores),
    }
    summary["family_counts"] = family_counts
    summary["position_counts"] = position_counts
    summary["completeness_summary"] = {
        "min": min(completeness_values),
        "max": max(completeness_values),
        "mean": sum(completeness_values) / len(completeness_values),
    }
    summary["shrinkage_summary"] = {
        "min": min(shrinkage_values),
        "max": max(shrinkage_values),
        "mean": sum(shrinkage_values) / len(shrinkage_values),
    }
    summary["uncertainty_summary"] = {
        "min": min(uncertainty_values),
        "max": max(uncertainty_values),
        "mean": sum(uncertainty_values) / len(uncertainty_values),
    }

    correlation_nfl = {
        "spearman": _spearman(diagnostics_rows, "base_score_v2", "nfl_com_grade_normalized"),
        "pearson": _pearson(*_paired_numeric_values(diagnostics_rows, "base_score_v2", "nfl_com_grade_normalized")),
    }
    correlation_consensus = {
        "spearman": _spearman(diagnostics_rows, "base_score_v2", "consensus_rank_proxy_v2"),
        "pearson": _pearson(*_paired_numeric_values(diagnostics_rows, "base_score_v2", "consensus_rank_proxy_v2")),
    }
    summary["correlation_vs_nfl_com_grade_normalized"] = correlation_nfl
    summary["correlation_vs_consensus_rank_proxy_v2"] = correlation_consensus

    variance_checks = {
        "anchor_score_r2": _one_factor_r_squared(diagnostics_rows, "base_score_v2_pre_scale", "anchor_score"),
        "anchor_for_blend_r2": _one_factor_r_squared(diagnostics_rows, "base_score_v2_pre_scale", "anchor_for_blend"),
        "production_component_r2": _one_factor_r_squared(diagnostics_rows, "base_score_v2_pre_scale", "production_component"),
        "athleticism_component_r2": _one_factor_r_squared(diagnostics_rows, "base_score_v2_pre_scale", "athleticism_component"),
        "experience_component_r2": _one_factor_r_squared(diagnostics_rows, "base_score_v2_pre_scale", "experience_component"),
        "position_bonus_r2": _one_factor_r_squared(diagnostics_rows, "base_score_v2_pre_scale", "position_bonus"),
    }
    summary["variance_dominance_checks"] = variance_checks

    model_middle = _score_gaps(diagnostics_rows, "base_score_v2", 70, 120)
    baseline_middle = None if proxy_baseline_rows is None else _score_gaps(proxy_baseline_rows, "base_score", 70, 120)
    summary["middle_board_spread_metrics"] = {
        "model": model_middle,
        "proxy_baseline": baseline_middle,
    }

    model_rank_map = _rank_map(diagnostics_rows, "base_score_v2")
    nfl_rank_map = _rank_map(diagnostics_rows, "nfl_com_grade_normalized")
    consensus_rank_map = _rank_map(diagnostics_rows, "consensus_rank_proxy_v2")
    summary["movement_count_diagnostics"] = {
        "vs_nfl_com_grade_normalized": _movement_counts(model_rank_map, nfl_rank_map),
        "vs_consensus_rank_proxy_v2": _movement_counts(model_rank_map, consensus_rank_map),
    }

    top_100 = diagnostics_rows[:100]
    summary["top_100_representation"] = {
        "families": {
            family: sum(1 for row in top_100 if row["score_family"] == family)
            for family in sorted(family_counts)
        },
        "positions": {
            position: sum(1 for row in top_100 if row["position"] == position)
            for position in sorted(position_counts)
        },
    }

    scout_effect_rows = [
        row for row in diagnostics_rows
        if row.get("scout_anchor_delta") is not None and not math.isclose(float(row["scout_anchor_delta"]), 0.0)
    ]
    scout_deltas = [abs(float(row["scout_anchor_delta"])) for row in diagnostics_rows if row.get("scout_anchor_delta") is not None]
    sorted_scout_deltas = sorted(scout_deltas)
    p95_index = int(0.95 * (len(sorted_scout_deltas) - 1)) if sorted_scout_deltas else None
    summary["scout_anchor_diagnostics"] = {
        "nonzero_scout_effect_count": len(scout_effect_rows),
        "mean_abs_scout_anchor_delta": (sum(scout_deltas) / len(scout_deltas)) if scout_deltas else 0.0,
        "p95_abs_scout_anchor_delta": (sorted_scout_deltas[p95_index] if p95_index is not None else 0.0),
        "pct_hitting_delta_cap": (
            sum(1 for row in diagnostics_rows if bool(row.get("scout_delta_capped"))) / len(diagnostics_rows)
            if diagnostics_rows else 0.0
        ),
        "by_family": {
            family: {
                "count": sum(1 for row in diagnostics_rows if row["score_family"] == family and not math.isclose(float(row.get("scout_anchor_delta") or 0.0), 0.0)),
                "mean_abs_delta": (
                    sum(abs(float(row["scout_anchor_delta"])) for row in diagnostics_rows if row["score_family"] == family and row.get("scout_anchor_delta") is not None)
                    / max(1, sum(1 for row in diagnostics_rows if row["score_family"] == family and row.get("scout_anchor_delta") is not None))
                ),
            }
            for family in sorted(family_counts)
        },
        "by_coverage_status": {
            status: {
                "count": sum(
                    1 for row in diagnostics_rows
                    if (
                        (status == "unscouted" and math.isclose(float(row.get("scout_coverage_mult") or 0.0), 0.0))
                        or (status == "partially_scouted" and math.isclose(float(row.get("scout_coverage_mult") or 0.0), 0.55))
                        or (status == "scouted" and math.isclose(float(row.get("scout_coverage_mult") or 0.0), 1.0))
                    )
                )
            }
            for status in ("unscouted", "partially_scouted", "scouted")
        },
        "by_confidence_bucket": {
            "low": sum(1 for row in diagnostics_rows if math.isclose(float(row.get("scout_confidence_mult") or 0.0), 0.35)),
            "medium": sum(1 for row in diagnostics_rows if math.isclose(float(row.get("scout_confidence_mult") or 0.0), 0.65)),
            "high": sum(1 for row in diagnostics_rows if math.isclose(float(row.get("scout_confidence_mult") or 0.0), 1.0)),
        },
    }

    if correlation_nfl["spearman"] is not None and correlation_nfl["spearman"] >= 0.985:
        acceptance_failures.append({"code": "high_nfl_correlation", "message": "base_score_v2 is too correlated with nfl_com_grade_normalized."})
    if correlation_consensus["spearman"] is not None and correlation_consensus["spearman"] >= 0.985:
        acceptance_failures.append({"code": "high_consensus_correlation", "message": "base_score_v2 is too correlated with consensus_rank_proxy_v2."})

    for key, value in variance_checks.items():
        if value is None:
            continue
        if key == "anchor_score_r2" and value > 0.75:
            acceptance_failures.append({"code": "anchor_variance_dominance", "message": "anchor_score dominates score variance."})
        elif value > 0.85:
            acceptance_failures.append({"code": f"{key}_variance_dominance", "message": f"{key} dominates score variance."})

    model_span = model_middle["span"]
    baseline_span = None if baseline_middle is None else baseline_middle["span"]
    if model_span is not None and baseline_span is not None and model_span <= baseline_span:
        acceptance_failures.append({"code": "middle_board_span_not_improved", "message": "The middle-board span did not improve against the proxy baseline."})
    model_median_gap = model_middle["median_adjacent_gap"]
    baseline_median_gap = None if baseline_middle is None else baseline_middle["median_adjacent_gap"]
    if model_median_gap is not None and baseline_median_gap is not None and model_median_gap <= baseline_median_gap:
        acceptance_failures.append({"code": "middle_board_gap_not_improved", "message": "The middle-board median adjacent gap did not improve against the proxy baseline."})
    model_p90_gap = model_middle["p90_adjacent_gap"]
    if model_p90_gap is not None and model_p90_gap >= 1.25:
        acceptance_failures.append({"code": "middle_board_gap_too_wide", "message": "The middle-board p90 adjacent gap is too large for scout adjustments to matter."})

    if acceptance_failures:
        summary["is_promotable"] = False
    summary["acceptance_failures"] = acceptance_failures
    return summary, acceptance_failures


def _prepare_rows(
    players: list[dict[str, Any]],
    analytics_inputs: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    valid_players, player_validation_errors = _collect_player_validation_errors(players)
    players_by_id = {str(row["player_id"]): dict(row) for row in valid_players}

    working_rows: list[dict[str, Any]] = []
    row_validation_errors: list[dict[str, Any]] = list(player_validation_errors)
    seen_player_ids: set[str] = set()

    for row in analytics_inputs:
        player_id = str(row.get("player_id", "")).strip()
        if not player_id:
            row_validation_errors.append({"player_id": None, "code": "missing_player_id", "message": "Analytics row is missing player_id."})
            continue
        if player_id in seen_player_ids:
            row_validation_errors.append({"player_id": player_id, "code": "duplicate_player_id", "message": "Duplicate analytical input row for player_id."})
            continue
        seen_player_ids.add(player_id)

        player = players_by_id.get(player_id)
        if player is None:
            row_validation_errors.append({"player_id": player_id, "code": "unknown_player_id", "message": "Analytics row references unknown player_id."})
            continue

        position = str(player["position"])
        family = POSITION_TO_FAMILY.get(position)
        if family is None:
            row_validation_errors.append({"player_id": player_id, "code": "unknown_position_family", "message": f"Unknown analytical family for position '{position}'."})
            continue

        numeric_values: dict[str, float | None] = {}
        invalid_numeric = False
        for key in (
            "experience_score",
            "production_score_v2",
            "athleticism_score_v2",
            "consensus_rank_proxy_v2",
            "nfl_com_grade_normalized",
        ):
            numeric_values[key], invalid = _coerce_optional_float(row.get(key))
            invalid_numeric = invalid_numeric or invalid
        if invalid_numeric:
            row_validation_errors.append({"player_id": player_id, "code": "invalid_numeric_value", "message": "Analytics row contains an impossible numeric value."})
            continue

        if numeric_values["nfl_com_grade_normalized"] is None and numeric_values["consensus_rank_proxy_v2"] is None:
            row_validation_errors.append({"player_id": player_id, "code": "missing_anchor_inputs", "message": "Analytics row is missing both anchor inputs."})
            continue

        working_rows.append(
            {
                "player_id": player_id,
                "player_name": str(player["player_name"]),
                "position": position,
                "score_family": family,
                "production_raw": numeric_values["production_score_v2"],
                "athleticism_raw": numeric_values["athleticism_score_v2"],
                "experience_raw": numeric_values["experience_score"],
                "consensus_rank_proxy_v2": numeric_values["consensus_rank_proxy_v2"],
                "nfl_com_grade_normalized": numeric_values["nfl_com_grade_normalized"],
            }
        )

    missing_player_ids = sorted(set(players_by_id) - seen_player_ids)
    for player_id in missing_player_ids:
        row_validation_errors.append({"player_id": player_id, "code": "missing_analytics_input", "message": "No analytics input row was supplied for player_id."})

    return working_rows, row_validation_errors


def build_analytical_scores(
    players: list[dict[str, Any]],
    analytics_inputs: list[dict[str, Any]],
    *,
    model_run_id: str,
    model_version: str,
    feature_set_version: str,
    input_data_cutoff_date: Any,
    created_at: Any | None = None,
    artifact_dir: str | Path | None = None,
    proxy_baseline_scores: list[dict[str, Any]] | None = None,
    aggregated_scouts: list[dict[str, Any]] | None = None,
    aggregation_run_id: str | None = None,
) -> AnalyticalScoringResult:
    created_at = created_at or utc_now_naive()
    working_rows, row_validation_errors = _prepare_rows(players, analytics_inputs)
    scouts_by_player: dict[str, dict[str, Any]] = {}
    if aggregated_scouts is not None:
        validate_aggregated_scouts_processed(aggregated_scouts)
        if aggregation_run_id is None:
            raise ValueError("aggregation_run_id is required when aggregated_scouts are supplied.")
        selected_scout_rows = _select_run_rows(
            aggregated_scouts,
            run_field="aggregation_run_id",
            run_id=aggregation_run_id,
            table_name="aggregated_scouts",
        )
        scouts_by_player = {str(row["player_id"]): row for row in selected_scout_rows}
    elif aggregation_run_id is not None:
        raise ValueError("aggregated_scouts are required when aggregation_run_id is supplied.")

    production_groups: dict[str, list[dict[str, Any]]] = {}
    athleticism_groups: dict[str, list[dict[str, Any]]] = {}
    experience_groups: dict[str, list[dict[str, Any]]] = {}
    for row in working_rows:
        family = str(row["score_family"])
        position = str(row["position"])
        if row["production_raw"] is not None and FAMILY_CONFIG[family]["production"] > 0.0:
            production_groups.setdefault(position, []).append({"player_id": row["player_id"], "player_name": row["player_name"], "value": row["production_raw"]})
        if row["athleticism_raw"] is not None and FAMILY_CONFIG[family]["athleticism"] > 0.0:
            athleticism_groups.setdefault(family, []).append({"player_id": row["player_id"], "player_name": row["player_name"], "value": row["athleticism_raw"]})
        if row["experience_raw"] is not None and FAMILY_CONFIG[family]["experience"] > 0.0:
            experience_groups.setdefault(family, []).append({"player_id": row["player_id"], "player_name": row["player_name"], "value": row["experience_raw"]})

    production_percentiles = {
        position: _percentile_map([{**item, "metric": float(item["value"])} for item in items], "metric")
        for position, items in production_groups.items()
    }
    athleticism_percentiles = {
        family: _percentile_map([{**item, "metric": float(item["value"])} for item in items], "metric")
        for family, items in athleticism_groups.items()
    }
    experience_percentiles = {
        family: _percentile_map([{**item, "metric": float(item["value"])} for item in items], "metric")
        for family, items in experience_groups.items()
    }

    late_row_errors: list[dict[str, Any]] = []
    scored_working_rows: list[dict[str, Any]] = []
    for row in working_rows:
        family = str(row["score_family"])
        position = str(row["position"])
        production_raw_percentile = production_percentiles.get(position, {}).get(str(row["player_id"]))
        athleticism_raw_percentile = athleticism_percentiles.get(family, {}).get(str(row["player_id"]))
        row["production_percentile_raw"] = production_raw_percentile
        row["athleticism_percentile_raw"] = athleticism_raw_percentile
        row["production_component"] = _apply_feature_compression(position, family, "production", production_raw_percentile)
        row["athleticism_component"] = _apply_feature_compression(position, family, "athleticism", athleticism_raw_percentile)
        _exp_raw_pctl = experience_percentiles.get(family, {}).get(str(row["player_id"]))
        row["experience_component"] = (
            EXPERIENCE_PCTL_FLOOR + (_exp_raw_pctl / 100.0) * (EXPERIENCE_PCTL_CEILING - EXPERIENCE_PCTL_FLOOR)
            if _exp_raw_pctl is not None else None
        )

        base_weights = {feature: FAMILY_CONFIG[family][feature] for feature in CORE_FEATURES}
        effective_weights = dict(base_weights)
        weighted_completeness = 1.0
        redistributed_weight_total = 0.0
        shrinkage_weight_total = 0.0
        missing_feature_rule_ids: list[str] = []
        missing_feature_count = 0

        missing_feature_flags = {
            "production": row["production_component"] is None and base_weights["production"] > 0.0,
            "athleticism": row["athleticism_component"] is None and base_weights["athleticism"] > 0.0,
            "experience": row["experience_component"] is None and base_weights["experience"] > 0.0,
            "nfl_grade": row["nfl_com_grade_normalized"] is None,
            "consensus": row["consensus_rank_proxy_v2"] is None,
        }

        for feature in CORE_FEATURES:
            if not missing_feature_flags[feature]:
                continue
            missing_feature_count += 1
            present_features = [present_feature for present_feature in CORE_FEATURES if present_feature != feature and row[f"{present_feature}_component"] is not None and base_weights[present_feature] > 0.0]
            redistribution = resolve_missing_core_feature(family, feature, present_features, base_weights)
            effective_weights[feature] = 0.0
            for target, amount in redistribution.redistributed_weights.items():
                effective_weights[target] += amount
                redistributed_weight_total += amount
            shrinkage_weight_total += redistribution.shrinkage_loss_weight
            weighted_completeness -= redistribution.shrinkage_loss_weight
            weighted_completeness -= redistribution.completeness_penalty
            missing_feature_rule_ids.append(redistribution.rule_id)

        if missing_feature_flags["nfl_grade"]:
            missing_feature_count += 1
            weighted_completeness -= MISSING_NFL_GRADE_COMPLETENESS_PENALTY
        if missing_feature_flags["consensus"]:
            missing_feature_count += 1

        weighted_completeness = _clamp(weighted_completeness, 0.0, 1.0)

        component_values = {
            "production": row["production_component"],
            "athleticism": row["athleticism_component"],
            "experience": row["experience_component"],
        }
        present_weight_total = sum(
            effective_weights[feature]
            for feature in CORE_FEATURES
            if component_values[feature] is not None and effective_weights[feature] > 0.0
        )
        if present_weight_total <= 0.0:
            late_row_errors.append({"player_id": row["player_id"], "code": "missing_all_core_features", "message": "Analytics row is missing all expected core features."})
            continue

        core_evidence_score = sum(
            float(component_values[feature]) * effective_weights[feature]
            for feature in CORE_FEATURES
            if component_values[feature] is not None and effective_weights[feature] > 0.0
        ) / present_weight_total

        nfl_grade = row["nfl_com_grade_normalized"]
        consensus_proxy = row["consensus_rank_proxy_v2"]
        if nfl_grade is not None and consensus_proxy is not None:
            anchor_score = (0.90 * float(nfl_grade)) + (0.10 * float(consensus_proxy))
        elif nfl_grade is not None:
            anchor_score = float(nfl_grade)
        else:
            anchor_score = float(consensus_proxy)

        scout_row = scouts_by_player.get(str(row["player_id"]))
        anchor_for_blend = anchor_score
        scouting_score_raw = None
        effective_scout_weight = 0.0
        effective_delta_cap = 0.0
        scout_anchor_delta = 0.0
        scout_layer_key = None
        scout_confidence_mult = 0.0
        scout_coverage_mult = 0.0
        scout_unique_scout_mult = 0.0
        scout_reliability_mult = 0.0
        scout_disagreement_mult = 0.0
        scout_support_mult = 0.0
        scout_delta_capped = False

        if scout_row is not None and bool(scout_row["has_scout_reports"]):
            scout_layer_key, scout_cfg = _scout_layer_config(position, family)
            scouting_score_raw = 100.0 * float(scout_row["scout_mean_score"])
            scout_confidence_mult = _confidence_multiplier(_safe_float(scout_row.get("avg_confidence_1_3"), None))
            scout_coverage_mult = _coverage_multiplier(str(scout_row.get("coverage_status")))
            scout_unique_scout_mult = _unique_scout_multiplier(int(scout_row.get("unique_scout_count", 0)))
            scout_reliability_mult = math.sqrt(max(0.0, float(scout_row["reliability_factor"])))
            scout_disagreement_mult = float(scout_row["disagreement_penalty"])
            anchor_gap = anchor_score - core_evidence_score
            scout_gap = scouting_score_raw - core_evidence_score
            scout_support_mult = 1.0 if _sign(anchor_gap) == _sign(scout_gap) else 0.55
            effective_scout_weight = (
                scout_cfg.scout_weight
                * scout_confidence_mult
                * scout_coverage_mult
                * scout_unique_scout_mult
                * scout_reliability_mult
                * scout_disagreement_mult
                * scout_support_mult
            )
            effective_delta_cap = (
                scout_cfg.delta_cap_pts
                * scout_confidence_mult
                * scout_coverage_mult
                * scout_unique_scout_mult
            )
            unclamped_scout_anchor_delta = (scouting_score_raw - anchor_score) * effective_scout_weight
            scout_anchor_delta = _clamp(unclamped_scout_anchor_delta, -effective_delta_cap, effective_delta_cap)
            scout_delta_capped = not math.isclose(unclamped_scout_anchor_delta, scout_anchor_delta)
            anchor_for_blend = anchor_score + scout_anchor_delta

        anchor_share = FAMILY_CONFIG[family]["anchor_share"]
        effective_anchor_share = _effective_anchor_share(anchor_share, anchor_score)
        raw_blend_score = ((1.0 - effective_anchor_share) * core_evidence_score) + (effective_anchor_share * anchor_for_blend)
        confidence_factor = CONFIDENCE_FACTOR_FLOOR + (CONFIDENCE_FACTOR_SPREAD * weighted_completeness)
        confidence_adjusted_score = anchor_for_blend + (confidence_factor * (raw_blend_score - anchor_for_blend))

        row.update(
            {
                "core_evidence_score": core_evidence_score,
                "anchor_score": anchor_score,
                "anchor_for_blend": anchor_for_blend,
                "anchor_share": anchor_share,
                "effective_anchor_share": effective_anchor_share,
                "scouting_score_raw": scouting_score_raw,
                "scout_anchor_delta": scout_anchor_delta,
                "effective_scout_weight": effective_scout_weight,
                "effective_scout_delta_cap": effective_delta_cap,
                "scout_layer_key": scout_layer_key,
                "scout_confidence_mult": scout_confidence_mult,
                "scout_coverage_mult": scout_coverage_mult,
                "scout_unique_scout_mult": scout_unique_scout_mult,
                "scout_reliability_mult": scout_reliability_mult,
                "scout_disagreement_mult": scout_disagreement_mult,
                "scout_support_mult": scout_support_mult,
                "scout_delta_capped": scout_delta_capped,
                "weighted_completeness": weighted_completeness,
                "confidence_factor": confidence_factor,
                "raw_blend_score": raw_blend_score,
                "confidence_adjusted_score": confidence_adjusted_score,
                "missing_feature_count": missing_feature_count,
                "missing_feature_rule_ids": ",".join(missing_feature_rule_ids),
                "redistributed_weight_total": redistributed_weight_total,
                "shrinkage_weight_total": shrinkage_weight_total,
                "missing_production": missing_feature_flags["production"],
                "missing_athleticism": missing_feature_flags["athleticism"],
                "missing_experience": missing_feature_flags["experience"],
                "missing_nfl_grade": missing_feature_flags["nfl_grade"],
                "missing_consensus_proxy": missing_feature_flags["consensus"],
            }
        )
        scored_working_rows.append(row)

    row_validation_errors = row_validation_errors + late_row_errors
    working_rows = scored_working_rows

    family_percentile_map = {
        family: _percentile_map([{**row, "metric": float(row["core_evidence_score"])} for row in rows], "metric")
        for family, rows in {
            family: [row for row in working_rows if row["score_family"] == family]
            for family in sorted({str(row["score_family"]) for row in working_rows})
        }.items()
    }
    position_percentile_map = {
        position: _percentile_map([{**row, "metric": float(row["core_evidence_score"])} for row in rows], "metric")
        for position, rows in {
            position: [row for row in working_rows if row["position"] == position]
            for position in sorted({str(row["position"]) for row in working_rows})
        }.items()
    }

    for row in working_rows:
        family = str(row["score_family"])
        position = str(row["position"])
        exact_position_rows = [peer for peer in working_rows if peer["position"] == position]
        family_rows = [peer for peer in working_rows if peer["score_family"] == family]
        exact_position_percentile = position_percentile_map.get(position, {}).get(str(row["player_id"]))
        family_percentile = family_percentile_map[family][str(row["player_id"])]
        position_score_index, position_percentile_mode = _blend_position_percentile(
            exact_position_sample_size=len(exact_position_rows),
            exact_position_percentile=exact_position_percentile,
            family_percentile=family_percentile,
        )
        position_bonus = _clamp((position_score_index - 50.0) * POSITION_BONUS_SLOPE, -POSITION_BONUS_CAP, POSITION_BONUS_CAP)
        base_score_v2_pre_scale = float(row["confidence_adjusted_score"]) + position_bonus
        base_score_v2 = continuous_monotonic_piecewise_scale(base_score_v2_pre_scale)
        shrinkage_amount = abs(float(row["raw_blend_score"]) - float(row["confidence_adjusted_score"]))
        normalized_shrinkage = min(1.0, shrinkage_amount / 20.0)
        missingness_uncertainty = 1.0 - float(row["weighted_completeness"])
        model_uncertainty = min(1.0, (0.60 * missingness_uncertainty) + (0.40 * normalized_shrinkage))

        row.update(
            {
                "exact_position_sample_size": len(exact_position_rows),
                "exact_position_percentile": exact_position_percentile,
                "family_percentile": family_percentile,
                "position_percentile_mode": position_percentile_mode,
                "position_score_index": position_score_index,
                "position_bonus": position_bonus,
                "base_score_v2_pre_scale": base_score_v2_pre_scale,
                "base_score_v2": base_score_v2,
                "shrinkage_amount": shrinkage_amount,
                "model_uncertainty": model_uncertainty,
            }
        )

    ranked_rows = sorted(working_rows, key=_analytical_rank_sort_key)
    for base_rank, row in enumerate(ranked_rows, start=1):
        row["base_rank"] = base_rank

    position_rank_maps: dict[str, dict[str, int]] = {}
    for position in sorted({str(row["position"]) for row in working_rows}):
        position_rows = sorted((row for row in working_rows if row["position"] == position), key=_analytical_rank_sort_key)
        position_rank_maps[position] = {
            str(row["player_id"]): rank
            for rank, row in enumerate(position_rows, start=1)
        }

    analytical_scores: list[dict[str, Any]] = []
    diagnostics_rows: list[dict[str, Any]] = []
    for row in ranked_rows:
        analytical_scores.append(
            {
                "player_id": row["player_id"],
                "model_run_id": model_run_id,
                "model_version": model_version,
                "feature_set_version": feature_set_version,
                "input_data_cutoff_date": input_data_cutoff_date,
                "base_score": row["base_score_v2"],
                "base_rank": row["base_rank"],
                "position_rank_analytical": position_rank_maps[str(row["position"])][str(row["player_id"])],
                "production_score": row["production_component"],
                "athleticism_score": row["athleticism_component"],
                "size_score": None,
                "age_score": None,
                "competition_score": None,
                "model_uncertainty": row["model_uncertainty"],
                "missing_feature_count": row["missing_feature_count"],
                "has_imputed_features": False,
                "created_at": created_at,
            }
        )
        diagnostics_row = {column: row.get(column) for column in DIAGNOSTIC_COLUMNS}
        diagnostics_row["player_name"] = row["player_name"]
        diagnostics_row["nfl_com_grade_normalized"] = row["nfl_com_grade_normalized"]
        diagnostics_row["consensus_rank_proxy_v2"] = row["consensus_rank_proxy_v2"]
        diagnostics_rows.append(diagnostics_row)

    if analytical_scores:
        validate_analytical_scores(analytical_scores)

    normalized_proxy_baseline_rows: list[dict[str, Any]] | None = None
    proxy_baseline_errors: list[dict[str, Any]] = []
    if proxy_baseline_scores is not None:
        player_name_by_id = {str(row["player_id"]): str(row["player_name"]) for row in diagnostics_rows}
        baseline_lookup: dict[str, dict[str, Any]] = {}
        for row in proxy_baseline_scores:
            player_id = str(row.get("player_id", "")).strip()
            if not player_id:
                proxy_baseline_errors.append({"code": "invalid_proxy_baseline_row", "message": "Proxy baseline row is missing player_id."})
                continue
            base_score, invalid = _coerce_optional_float(row.get("base_score"))
            if invalid or base_score is None:
                proxy_baseline_errors.append({"code": "invalid_proxy_baseline_row", "message": f"Proxy baseline row for '{player_id}' is missing a valid base_score."})
                continue
            baseline_lookup[player_id] = {
                "player_id": player_id,
                "player_name": player_name_by_id.get(player_id, player_id),
                "base_score": base_score,
            }

        missing_baseline_players = sorted(
            player_id
            for player_id in player_name_by_id
            if player_id not in baseline_lookup
        )
        if missing_baseline_players:
            proxy_baseline_errors.append(
                {
                    "code": "proxy_baseline_missing_players",
                    "message": f"Proxy baseline is missing player_ids: {missing_baseline_players}",
                }
            )
        if not proxy_baseline_errors:
            normalized_proxy_baseline_rows = [baseline_lookup[str(row["player_id"])] for row in diagnostics_rows]

    validation_summary, acceptance_failures = _build_validation_summary(
        diagnostics_rows,
        row_validation_errors,
        proxy_baseline_rows=normalized_proxy_baseline_rows,
    )
    if proxy_baseline_errors:
        acceptance_failures = acceptance_failures + proxy_baseline_errors
        validation_summary["acceptance_failures"] = acceptance_failures
        validation_summary["is_promotable"] = False

    if artifact_dir is not None:
        artifact_path = Path(artifact_dir)
        _write_csv(artifact_path / "analytical_score_diagnostics.csv", diagnostics_rows, DIAGNOSTIC_COLUMNS)
        (artifact_path / "analytical_validation_summary.json").write_text(
            json.dumps(validation_summary, indent=2, default=_json_default),
            encoding="utf-8",
        )

    return AnalyticalScoringResult(
        analytical_scores=analytical_scores,
        diagnostics_rows=diagnostics_rows,
        validation_summary=validation_summary,
        row_validation_errors=row_validation_errors,
        acceptance_failures=acceptance_failures,
    )
