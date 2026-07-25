"""
scripts/run_scout_aggregation_v2.py

Scout aggregation pre-pass for Stage 3 v2.

Loads raw MVP scout reports from outputs/draft_mvp_*/,
adapts their schema to the v2 scout_reports format,
maps player_ids to the canonical IDs used by run_stage3_v2.py,
and runs aggregate_scout_reports() to produce processed aggregated scout rows.

Output written to:
  outputs/scout_aggregation_v2/aggregated_scouts.json
  outputs/scout_aggregation_v2/aggregation_meta.json

This file is the "processed aggregated scout source of truth" that
run_stage3_v2.py loads when activating the scout-anchor layer.

Run once before running run_stage3_v2.py (only needs re-run if scout data changes):
  python3 scripts/run_scout_aggregation_v2.py
"""

from __future__ import annotations

import csv
import json
import sys
from datetime import datetime
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from backend.app.scout_scoring import aggregate_scout_reports
from backend.app.schema_contract import (
    POSITION_VALUES,
    build_expected_player_ids,
    utc_now_naive,
)

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------

V2_DATA_DIR = REPO_ROOT / "outputs" / "draft_analytics_v2_20260420"
PLAYERS_V2_CSV = V2_DATA_DIR / "players_v2.csv"

MVP_SCOUT_REPORTS_CSV = REPO_ROOT / "outputs" / "draft_mvp_20260419" / "scout_reports.csv"
MVP_EXT_SCOUT_REPORTS_CSV = (
    REPO_ROOT / "outputs" / "draft_mvp_extension_20260419" / "new_scout_reports.csv"
)

OUTPUT_DIR = REPO_ROOT / "outputs" / "scout_aggregation_v2"
OUTPUT_JSON = OUTPUT_DIR / "aggregated_scouts.json"
META_JSON = OUTPUT_DIR / "aggregation_meta.json"

# Deterministic aggregation run identifier — used by run_stage3_v2.py to select rows.
AGGREGATION_RUN_ID = "agg_mvp_v2_20260421"
AGGREGATION_VERSION = "mvp_v1"

# Excluded positions (mirrors run_stage3_v2.py).
EXCLUDED_POSITIONS: frozenset[str] = frozenset({"K", "P", "LS"})

POSITION_TO_GROUP: dict[str, str] = {
    "QB": "QB", "RB": "SKILL", "WR": "SKILL", "TE": "SKILL",
    "OT": "OL", "IOL": "OL", "EDGE": "DL", "DT": "DL",
    "LB": "LB", "CB": "DB", "S": "DB",
}

CLASS_YEAR_MAP: dict[str, str] = {
    "Freshman": "FR", "Sophomore": "SO", "Junior": "JR", "Senior": "SR",
    "Redshirt Freshman": "FR", "Redshirt Sophomore": "RS_SO",
    "Redshirt Junior": "RS_JR", "Redshirt Senior": "RS_SR", "Graduate": "GR",
}

# The 5 trait names used for every position in this aggregation.
# Slots 1-3 map to the 3 real MVP traits; slots 4-5 are composite fill-ins.
TRAIT_NAMES: list[str] = [
    "athleticism",
    "technique",
    "intelligence",
    "composite_a",
    "composite_b",
]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def _clamp(value: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, value))


def _parse_mvp_strengths_concerns(raw: str) -> str:
    """Convert MVP JSON array strengths/concerns to a comma-separated string."""
    raw = raw.strip()
    if not raw:
        return ""
    try:
        items = json.loads(raw)
        if isinstance(items, list):
            return ", ".join(str(i) for i in items[:3])
    except (json.JSONDecodeError, TypeError):
        pass
    return raw


# ---------------------------------------------------------------------------
# Player normalization (mirrors run_stage3_v2.py)
# ---------------------------------------------------------------------------

def _normalize_players(
    raw_players: list[dict[str, str]],
    now: datetime,
) -> tuple[list[dict], dict[str, str]]:
    """Return (canonical_players, v2_to_canonical) mapping."""
    pre_canonical: list[dict] = []

    for row in raw_players:
        v2_id = row["player_id"].strip()
        position = row["position"].strip()
        if position in EXCLUDED_POSITIONS or position not in POSITION_VALUES:
            continue
        if POSITION_TO_GROUP.get(position) is None:
            continue
        draft_cycle_str = row.get("draft_cycle", "").strip()
        try:
            draft_cycle = int(draft_cycle_str)
        except ValueError:
            continue

        class_year = row.get("class_year", "").strip()
        academic_class = CLASS_YEAR_MAP.get(class_year)
        if academic_class not in {
            "FR", "SO", "JR", "SR", "RS_SO", "RS_JR", "RS_SR", "GR", None
        }:
            academic_class = None

        pre_canonical.append({
            "_v2_player_id": v2_id,
            "draft_cycle": draft_cycle,
            "player_name": row["player_name"].strip(),
            "position": position,
            "position_group": POSITION_TO_GROUP[position],
            "school": row["school"].strip(),
            "academic_class": academic_class,
            "is_active_player": True,
            "created_at": now,
            "updated_at": now,
        })

    if not pre_canonical:
        return [], {}

    seed_rows = [
        {
            "draft_cycle": r["draft_cycle"],
            "player_name": r["player_name"],
            "position": r["position"],
            "school": r["school"],
            "source_player_slug": None,
        }
        for r in pre_canonical
    ]
    canonical_ids = build_expected_player_ids(seed_rows)

    canonical_players: list[dict] = []
    v2_to_canonical: dict[str, str] = {}
    for v2_row, canonical_id in zip(pre_canonical, canonical_ids):
        v2_id = v2_row.pop("_v2_player_id")
        v2_row["player_id"] = canonical_id
        canonical_players.append(v2_row)
        v2_to_canonical[v2_id] = canonical_id

    return canonical_players, v2_to_canonical


# ---------------------------------------------------------------------------
# Position trait map
# ---------------------------------------------------------------------------

def _build_position_trait_map(now: datetime) -> list[dict]:
    """
    Build a minimal position_trait_map for aggregate_scout_reports().

    Uses the same 5 trait slots for all canonical positions:
      1 = athleticism, 2 = technique, 3 = intelligence,
      4 = composite_a,  5 = composite_b
    """
    rows: list[dict] = []
    for position in sorted(POSITION_VALUES):
        for slot_idx, trait_name in enumerate(TRAIT_NAMES, start=1):
            rows.append({
                "position": position,
                "trait_slot": slot_idx,
                "trait_name": trait_name,
                "trait_label": trait_name.replace("_", " ").title(),
                "trait_description": None,
                "is_active": True,
                "created_at": now,
                "updated_at": now,
            })
    return rows


# ---------------------------------------------------------------------------
# MVP schema adapter
# ---------------------------------------------------------------------------

def _adapt_mvp_reports(
    raw_reports: list[dict[str, str]],
    v2_to_canonical: dict[str, str],
    canonical_position_by_id: dict[str, str],
    now: datetime,
) -> list[dict]:
    """
    Convert MVP-schema scout reports to the format expected by aggregate_scout_reports().

    Grade conversions:
      overall_grade (0-100) → overall_grade_1_7 (1.0-7.0)
      trait_grade_*  (0-100) → trait_*_grade_1_5 (1.0-5.0)

    Slots 4 and 5 are filled with the mean of the 3 real trait grades
    so that aggregate_scout_reports() receives a complete 5-trait report.
    """
    adapted: list[dict] = []

    for row in raw_reports:
        mvp_player_id = row["player_id"].strip()
        canonical_id = v2_to_canonical.get(mvp_player_id)
        if canonical_id is None:
            continue  # Player not in v2 dataset — skip

        position = canonical_position_by_id.get(canonical_id)
        if position is None:
            continue

        # Grade conversions
        try:
            overall_grade_raw = float(row["overall_grade"])
        except (ValueError, KeyError):
            continue

        overall_grade_1_7 = _clamp(1.0 + (overall_grade_raw / 100.0) * 6.0, 1.0, 7.0)

        try:
            ath = _clamp(1.0 + (float(row["trait_grade_athleticism"]) / 100.0) * 4.0, 1.0, 5.0)
            tec = _clamp(1.0 + (float(row["trait_grade_technique"]) / 100.0) * 4.0, 1.0, 5.0)
            intel = _clamp(1.0 + (float(row["trait_grade_intelligence"]) / 100.0) * 4.0, 1.0, 5.0)
        except (ValueError, KeyError):
            continue

        composite = (ath + tec + intel) / 3.0

        strengths = _parse_mvp_strengths_concerns(row.get("strengths", ""))
        concerns = _parse_mvp_strengths_concerns(row.get("concerns", ""))

        scout_id = str(row.get("scout_name", "unknown_scout")).strip()
        report_id = f"{row['report_id']}_v2agg"

        adapted.append({
            "report_id": report_id,
            "player_id": canonical_id,
            "scout_id": scout_id,
            "report_date": now,
            "draft_cycle": 2026,
            "position": position,
            "overall_grade_1_7": overall_grade_1_7,
            "confidence_1_3": 2,
            "trait_1_name": TRAIT_NAMES[0],
            "trait_1_grade_1_5": ath,
            "trait_2_name": TRAIT_NAMES[1],
            "trait_2_grade_1_5": tec,
            "trait_3_name": TRAIT_NAMES[2],
            "trait_3_grade_1_5": intel,
            "trait_4_name": TRAIT_NAMES[3],
            "trait_4_grade_1_5": composite,
            "trait_5_name": TRAIT_NAMES[4],
            "trait_5_grade_1_5": composite,
            "role_projection": "NFL Contributor",
            "strengths": strengths or "N/A",
            "concerns": concerns or "N/A",
            "evidence_notes": None,
            "early_field_reason": None,
            "early_field_blockers": None,
            "is_complete_report": False,
            "missing_trait_count": 0,
            "created_at": now,
        })

    return adapted


# ---------------------------------------------------------------------------
# JSON serialization helpers
# ---------------------------------------------------------------------------

def _serialize_row(row: dict) -> dict:
    """Convert datetime values to ISO strings for JSON storage."""
    out = {}
    for key, val in row.items():
        if isinstance(val, datetime):
            out[key] = val.isoformat()
        else:
            out[key] = val
    return out


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def run() -> None:
    now = utc_now_naive()
    print(f"[run_scout_aggregation_v2] Starting  aggregation_run_id={AGGREGATION_RUN_ID}")

    # -----------------------------------------------------------------------
    # 1. Load and normalize v2 players to get canonical IDs
    # -----------------------------------------------------------------------
    raw_players = _read_csv(PLAYERS_V2_CSV)
    canonical_players, v2_to_canonical = _normalize_players(raw_players, now)
    canonical_position_by_id = {p["player_id"]: p["position"] for p in canonical_players}
    print(f"[run_scout_aggregation_v2] Canonical players: {len(canonical_players)}")

    # -----------------------------------------------------------------------
    # 2. Load MVP scout reports from both datasets
    # -----------------------------------------------------------------------
    raw_reports: list[dict[str, str]] = []
    for path in (MVP_SCOUT_REPORTS_CSV, MVP_EXT_SCOUT_REPORTS_CSV):
        if path.exists():
            rows = _read_csv(path)
            raw_reports.extend(rows)
            print(f"[run_scout_aggregation_v2] Loaded {len(rows)} reports from {path.name}")
        else:
            print(f"[run_scout_aggregation_v2] WARNING: {path} not found — skipping")

    print(f"[run_scout_aggregation_v2] Total raw reports: {len(raw_reports)}")

    # -----------------------------------------------------------------------
    # 3. Adapt MVP schema → aggregate_scout_reports() format
    # -----------------------------------------------------------------------
    adapted_reports = _adapt_mvp_reports(raw_reports, v2_to_canonical, canonical_position_by_id, now)
    scouted_players = len({r["player_id"] for r in adapted_reports})
    print(f"[run_scout_aggregation_v2] Adapted reports: {len(adapted_reports)} covering {scouted_players} players")

    # -----------------------------------------------------------------------
    # 4. Build position_trait_map
    # -----------------------------------------------------------------------
    position_trait_map = _build_position_trait_map(now)
    print(f"[run_scout_aggregation_v2] Position-trait map: {len(position_trait_map)} rows ({len(POSITION_VALUES)} positions × 5 slots)")

    # -----------------------------------------------------------------------
    # 5. Run aggregate_scout_reports()
    # -----------------------------------------------------------------------
    print("[run_scout_aggregation_v2] Running aggregate_scout_reports()...")
    aggregated_scouts = aggregate_scout_reports(
        players=canonical_players,
        position_trait_map=position_trait_map,
        scout_reports=adapted_reports,
        aggregation_run_id=AGGREGATION_RUN_ID,
        aggregation_version=AGGREGATION_VERSION,
        created_at=now,
    )

    n_scouted = sum(1 for r in aggregated_scouts if r["has_scout_reports"])
    n_unscouted = sum(1 for r in aggregated_scouts if not r["has_scout_reports"])
    print(f"[run_scout_aggregation_v2] Aggregated rows: {len(aggregated_scouts)} ({n_scouted} scouted, {n_unscouted} unscouted)")

    # -----------------------------------------------------------------------
    # 6. Save outputs
    # -----------------------------------------------------------------------
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    serialized_rows = [_serialize_row(row) for row in aggregated_scouts]
    OUTPUT_JSON.write_text(
        json.dumps(serialized_rows, indent=2, default=str),
        encoding="utf-8",
    )
    print(f"[run_scout_aggregation_v2] Written: {OUTPUT_JSON}")

    meta = {
        "aggregation_run_id": AGGREGATION_RUN_ID,
        "aggregation_version": AGGREGATION_VERSION,
        "created_at": now.isoformat(),
        "player_count": len(canonical_players),
        "scouted_player_count": n_scouted,
        "unscouted_player_count": n_unscouted,
        "adapted_report_count": len(adapted_reports),
        "source_files": [
            str(MVP_SCOUT_REPORTS_CSV.relative_to(REPO_ROOT)),
            str(MVP_EXT_SCOUT_REPORTS_CSV.relative_to(REPO_ROOT)),
        ],
    }
    META_JSON.write_text(json.dumps(meta, indent=2), encoding="utf-8")
    print(f"[run_scout_aggregation_v2] Written: {META_JSON}")
    print(f"[run_scout_aggregation_v2] Done. aggregation_run_id={AGGREGATION_RUN_ID}")


if __name__ == "__main__":
    run()
