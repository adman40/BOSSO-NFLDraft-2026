"""
scripts/run_stage3_v2.py

End-to-end Stage 3 runner: v2 CSV dataset → analytical scoring → analytics-only final board.

Inputs (from outputs/draft_analytics_v2_20260420/):
  players_v2.csv
  analytics_inputs_v2.csv

Normalization performed:
  - Positions not in the schema (K, P, LS) are excluded with a logged warning
  - position_group values are mapped from position (not from the raw v2 "offense"/"defense" strings)
  - Canonical player_ids are generated via build_expected_player_ids()
  - Required schema fields (is_active_player, created_at, updated_at) are injected

Outputs written to artifacts/<run_id>/ and artifacts/current_run/:
  final_board.csv
  top_100_board.csv
  analytical_score_diagnostics.csv
  analytical_validation_summary.json
  run_summary.json
"""

from __future__ import annotations

import csv
import json
import sys
from datetime import datetime
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from backend.app.analytical_scoring import build_analytical_scores
from backend.app.board_builder import build_final_board
from backend.app.schema_contract import (
    ACADEMIC_CLASS_VALUES,
    POSITION_VALUES,
    build_expected_player_ids,
    utc_now_naive,
)


# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------

V2_DATA_DIR = REPO_ROOT / "outputs" / "draft_analytics_v2_20260420"
PLAYERS_V2_CSV = V2_DATA_DIR / "players_v2.csv"
ANALYTICS_INPUTS_V2_CSV = V2_DATA_DIR / "analytics_inputs_v2.csv"
ARTIFACTS_ROOT = REPO_ROOT / "artifacts"
CURRENT_RUN_DIR = ARTIFACTS_ROOT / "current_run"

SCOUT_AGGREGATION_DIR = REPO_ROOT / "outputs" / "scout_aggregation_v2"


# ---------------------------------------------------------------------------
# Normalization constants
# ---------------------------------------------------------------------------

# Positions excluded because they are not in schema_contract.POSITION_VALUES.
EXCLUDED_POSITIONS: frozenset[str] = frozenset({"K", "P", "LS"})

# Maps each canonical position to its schema position_group.
# Must match POSITION_GROUP_VALUES in schema_contract.
POSITION_TO_GROUP: dict[str, str] = {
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

# Maps v2 class_year strings to schema academic_class codes (optional field).
CLASS_YEAR_MAP: dict[str, str] = {
    "Freshman": "FR",
    "Sophomore": "SO",
    "Junior": "JR",
    "Senior": "SR",
    "Redshirt Freshman": "FR",
    "Redshirt Sophomore": "RS_SO",
    "Redshirt Junior": "RS_JR",
    "Redshirt Senior": "RS_SR",
    "Graduate": "GR",
}


# ---------------------------------------------------------------------------
# CSV helpers
# ---------------------------------------------------------------------------

def _read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def _write_csv_dicts(path: Path, rows: list[dict], fieldnames: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({col: row.get(col, "") for col in fieldnames})


def _coerce_optional_float(value: str) -> float | None:
    stripped = value.strip()
    if not stripped or stripped.upper() == "NULL":
        return None
    try:
        return float(stripped)
    except ValueError:
        return None


# ---------------------------------------------------------------------------
# Scout aggregation loader
# ---------------------------------------------------------------------------

def _load_aggregated_scouts() -> tuple[list[dict] | None, str | None]:
    """
    Load pre-computed processed aggregated scouts from SCOUT_AGGREGATION_DIR.

    Returns (aggregated_scouts, aggregation_run_id) when a valid scout run is
    found, or (None, None) to indicate analytics-only fallback.

    The aggregated scouts file is produced by run_scout_aggregation_v2.py.
    It must exist before running this runner with scout-anchor active.
    """
    scouts_json = SCOUT_AGGREGATION_DIR / "aggregated_scouts.json"
    meta_json = SCOUT_AGGREGATION_DIR / "aggregation_meta.json"

    if not scouts_json.exists():
        print(
            f"[run_stage3_v2] No scout aggregation found at {scouts_json}. "
            "Running in analytics-only mode."
        )
        return None, None

    if not meta_json.exists():
        print(
            f"[run_stage3_v2] Scout data missing meta file {meta_json}. "
            "Running in analytics-only mode."
        )
        return None, None

    try:
        meta = json.loads(meta_json.read_text(encoding="utf-8"))
        aggregation_run_id: str = meta["aggregation_run_id"]

        raw_rows: list[dict] = json.loads(scouts_json.read_text(encoding="utf-8"))

        # Re-hydrate datetime fields that were serialized as ISO strings.
        aggregated_scouts: list[dict] = []
        for row in raw_rows:
            hydrated = dict(row)
            for field in ("created_at",):
                val = hydrated.get(field)
                if isinstance(val, str) and val:
                    try:
                        hydrated[field] = datetime.fromisoformat(val)
                    except ValueError:
                        pass
            aggregated_scouts.append(hydrated)

        print(
            f"[run_stage3_v2] Loaded {len(aggregated_scouts)} aggregated scout rows "
            f"(aggregation_run_id={aggregation_run_id})"
        )
        return aggregated_scouts, aggregation_run_id

    except Exception as exc:  # noqa: BLE001
        print(
            f"[run_stage3_v2] Failed to load scout aggregation: {exc}. "
            "Running in analytics-only mode."
        )
        return None, None


# ---------------------------------------------------------------------------
# Player normalization
# ---------------------------------------------------------------------------

def _normalize_players(
    raw_players: list[dict[str, str]],
    now: datetime,
) -> tuple[list[dict], list[dict], dict[str, str]]:
    """
    Convert v2 player rows into schema-compliant player dicts.

    Returns:
      canonical_players  — list of validated player dicts with canonical player_ids
      excluded_rows      — list of {v2_player_id, reason} for excluded players
      v2_to_canonical    — mapping from v2 player_id → canonical player_id
    """
    pre_canonical: list[dict] = []
    excluded: list[dict] = []

    for row in raw_players:
        v2_id = row["player_id"].strip()
        position = row["position"].strip()

        if position in EXCLUDED_POSITIONS:
            excluded.append({
                "v2_player_id": v2_id,
                "player_name": row["player_name"].strip(),
                "position": position,
                "reason": f"Position '{position}' is not in schema POSITION_VALUES; excluded from scoring.",
            })
            continue

        if position not in POSITION_VALUES:
            excluded.append({
                "v2_player_id": v2_id,
                "player_name": row["player_name"].strip(),
                "position": position,
                "reason": f"Unknown position '{position}'.",
            })
            continue

        position_group = POSITION_TO_GROUP.get(position)
        if position_group is None:
            excluded.append({
                "v2_player_id": v2_id,
                "player_name": row["player_name"].strip(),
                "position": position,
                "reason": f"No position_group mapping for position '{position}'.",
            })
            continue

        draft_cycle_str = row.get("draft_cycle", "").strip()
        try:
            draft_cycle = int(draft_cycle_str)
        except ValueError:
            excluded.append({
                "v2_player_id": v2_id,
                "player_name": row["player_name"].strip(),
                "position": position,
                "reason": f"Invalid draft_cycle '{draft_cycle_str}'.",
            })
            continue

        player_name = row["player_name"].strip()
        school = row["school"].strip()
        class_year = row.get("class_year", "").strip()
        academic_class = CLASS_YEAR_MAP.get(class_year)
        if academic_class not in ACADEMIC_CLASS_VALUES:
            academic_class = None

        pre_canonical.append({
            "_v2_player_id": v2_id,
            "draft_cycle": draft_cycle,
            "player_name": player_name,
            "position": position,
            "position_group": position_group,
            "school": school,
            "academic_class": academic_class,
            "is_active_player": True,
            "created_at": now,
            "updated_at": now,
        })

    if not pre_canonical:
        return [], excluded, {}

    # Generate canonical player_ids using the deterministic algorithm.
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

    return canonical_players, excluded, v2_to_canonical


# ---------------------------------------------------------------------------
# Analytics input normalization
# ---------------------------------------------------------------------------

def _normalize_analytics_inputs(
    raw_analytics: list[dict[str, str]],
    v2_to_canonical: dict[str, str],
) -> tuple[list[dict], list[dict]]:
    """
    Remap v2 analytics rows to canonical player_ids and coerce numeric fields.

    Returns:
      analytics_inputs  — list of dicts ready for build_analytical_scores()
      skipped_rows      — list of {v2_player_id, reason} for rows that couldn't be mapped
    """
    analytics_inputs: list[dict] = []
    skipped: list[dict] = []

    for row in raw_analytics:
        v2_id = row["player_id"].strip()
        canonical_id = v2_to_canonical.get(v2_id)
        if canonical_id is None:
            skipped.append({
                "v2_player_id": v2_id,
                "reason": "No canonical player_id mapping (player excluded or unknown).",
            })
            continue

        analytics_inputs.append({
            "player_id": canonical_id,
            "experience_score": _coerce_optional_float(row.get("experience_score", "")),
            "production_score_v2": _coerce_optional_float(row.get("production_score_v2", "")),
            "athleticism_score_v2": _coerce_optional_float(row.get("athleticism_score_v2", "")),
            "consensus_rank_proxy_v2": _coerce_optional_float(row.get("consensus_rank_proxy_v2", "")),
            "nfl_com_grade_normalized": _coerce_optional_float(row.get("nfl_com_grade_normalized", "")),
            "base_score_inputs_completeness": _coerce_optional_float(row.get("base_score_inputs_completeness", "")),
        })

    return analytics_inputs, skipped


# ---------------------------------------------------------------------------
# Board output helpers
# ---------------------------------------------------------------------------

FINAL_BOARD_COLUMNS = [
    "final_rank",
    "player_id",
    "player_name",
    "position",
    "position_group",
    "school",
    "final_score",
    "base_score",
    "scout_adjustment",
    "base_rank",
    "rank_delta_from_scouting",
    "has_scout_reports",
    "coverage_status",
    "model_uncertainty",
    "board_run_id",
    "model_run_id",
    "draft_cycle",
    "created_at",
]


def _board_to_csv_rows(board_rows: list[dict]) -> list[dict]:
    output = []
    for row in board_rows:
        output.append({col: row.get(col, "") for col in FINAL_BOARD_COLUMNS})
    return output


# ---------------------------------------------------------------------------
# Main runner
# ---------------------------------------------------------------------------

def run(*, dry_run: bool = False) -> None:
    now = utc_now_naive()
    run_id = f"v2_{now.strftime('%Y%m%d_%H%M%S')}"
    artifact_dir = ARTIFACTS_ROOT / run_id

    print(f"[run_stage3_v2] Starting run_id={run_id}")
    print(f"[run_stage3_v2] Loading v2 data from {V2_DATA_DIR}")

    # ------------------------------------------------------------------
    # 1. Load raw CSVs
    # ------------------------------------------------------------------
    raw_players = _read_csv(PLAYERS_V2_CSV)
    raw_analytics = _read_csv(ANALYTICS_INPUTS_V2_CSV)
    print(f"[run_stage3_v2] Loaded {len(raw_players)} player rows, {len(raw_analytics)} analytics rows")

    # ------------------------------------------------------------------
    # 2. Normalize players
    # ------------------------------------------------------------------
    canonical_players, excluded_players, v2_to_canonical = _normalize_players(raw_players, now)

    if excluded_players:
        print(f"[run_stage3_v2] Excluded {len(excluded_players)} player(s) during normalization:")
        for exc in excluded_players:
            print(f"  - {exc['player_name']} ({exc['v2_player_id']}): {exc['reason']}")

    print(f"[run_stage3_v2] Canonical players: {len(canonical_players)}")

    if not canonical_players:
        print("[run_stage3_v2] ERROR: No canonical players after normalization. Aborting.")
        sys.exit(1)

    # ------------------------------------------------------------------
    # 3a. Load processed aggregated scouts (scout-anchor activation)
    # ------------------------------------------------------------------
    aggregated_scouts, aggregation_run_id = _load_aggregated_scouts()
    scout_anchor_active = aggregated_scouts is not None

    # ------------------------------------------------------------------
    # 3. Normalize analytics inputs
    # ------------------------------------------------------------------
    analytics_inputs, skipped_analytics = _normalize_analytics_inputs(raw_analytics, v2_to_canonical)

    if skipped_analytics:
        print(f"[run_stage3_v2] Skipped {len(skipped_analytics)} analytics row(s) (no player mapping):")
        for s in skipped_analytics:
            print(f"  - {s['v2_player_id']}: {s['reason']}")

    print(f"[run_stage3_v2] Analytics inputs: {len(analytics_inputs)}")

    if dry_run:
        print("[run_stage3_v2] Dry run — stopping before scoring.")
        return

    # ------------------------------------------------------------------
    # 4. Build analytical scores (Stage 3)
    # ------------------------------------------------------------------
    scout_mode = f"scout-anchor active (aggregation_run_id={aggregation_run_id})" if scout_anchor_active else "analytics-only"
    print(f"[run_stage3_v2] Running build_analytical_scores() [{scout_mode}] → artifact_dir={artifact_dir}")
    scoring_result = build_analytical_scores(
        canonical_players,
        analytics_inputs,
        model_run_id=run_id,
        model_version="base_score_v2",
        feature_set_version="v2",
        input_data_cutoff_date=now,
        created_at=now,
        artifact_dir=artifact_dir,
        aggregated_scouts=aggregated_scouts,
        aggregation_run_id=aggregation_run_id,
    )

    n_scored = len(scoring_result.analytical_scores)
    n_errors = len(scoring_result.row_validation_errors)
    n_acceptance = len(scoring_result.acceptance_failures)
    is_promotable = scoring_result.validation_summary.get("is_promotable", False)

    print(f"[run_stage3_v2] Scored rows: {n_scored}, row errors: {n_errors}, acceptance failures: {n_acceptance}")
    print(f"[run_stage3_v2] is_promotable: {is_promotable}")

    if scoring_result.row_validation_errors:
        print("[run_stage3_v2] Row validation errors:")
        for err in scoring_result.row_validation_errors:
            print(f"  [{err.get('code')}] player_id={err.get('player_id')}: {err.get('message')}")

    if scoring_result.acceptance_failures:
        print("[run_stage3_v2] Acceptance failures:")
        for fail in scoring_result.acceptance_failures:
            print(f"  [{fail.get('code')}]: {fail.get('message')}")

    if not scoring_result.analytical_scores:
        print("[run_stage3_v2] ERROR: No analytical scores produced. Aborting board build.")
        sys.exit(1)

    # ------------------------------------------------------------------
    # 5. Build final board (Stage 4)
    #
    # apply_scout_adjustment=False prevents the old downstream additive
    # scout path from double-counting the scout signal that is already
    # baked into base_score via the scout-anchor layer above.
    # ------------------------------------------------------------------
    board_mode = "scout-anchor mode" if scout_anchor_active else "analytics-only mode"
    print(f"[run_stage3_v2] Running build_final_board() ({board_mode}, apply_scout_adjustment=False)")
    final_board = build_final_board(
        players=canonical_players,
        analytical_scores=scoring_result.analytical_scores,
        aggregated_scouts=aggregated_scouts,
        board_run_id=run_id,
        board_version="v2",
        model_run_id=run_id,
        aggregation_run_id=aggregation_run_id,
        apply_scout_adjustment=False,
        created_at=now,
    )

    print(f"[run_stage3_v2] Final board: {len(final_board)} rows")

    # ------------------------------------------------------------------
    # 6. Write outputs
    # ------------------------------------------------------------------
    board_csv_rows = _board_to_csv_rows(final_board)
    top_100_rows = _board_to_csv_rows([r for r in final_board if r["final_rank"] <= 100])

    # Write to timestamped artifact directory
    _write_csv_dicts(artifact_dir / "final_board.csv", board_csv_rows, FINAL_BOARD_COLUMNS)
    _write_csv_dicts(artifact_dir / "top_100_board.csv", top_100_rows, FINAL_BOARD_COLUMNS)
    print(f"[run_stage3_v2] Written: {artifact_dir / 'final_board.csv'}")
    print(f"[run_stage3_v2] Written: {artifact_dir / 'top_100_board.csv'}")

    # Overwrite artifacts/current_run/ (matches existing convention)
    CURRENT_RUN_DIR.mkdir(parents=True, exist_ok=True)
    _write_csv_dicts(CURRENT_RUN_DIR / "final_board.csv", board_csv_rows, FINAL_BOARD_COLUMNS)
    _write_csv_dicts(CURRENT_RUN_DIR / "top_100_board.csv", top_100_rows, FINAL_BOARD_COLUMNS)
    print(f"[run_stage3_v2] Updated current_run/ outputs")

    # ------------------------------------------------------------------
    # 7. Write run summary
    # ------------------------------------------------------------------
    validation_summary = scoring_result.validation_summary
    scout_anchor_diagnostics = validation_summary.get("scout_anchor_diagnostics", {})

    run_summary = {
        "run_id": run_id,
        "model_version": "base_score_v2",
        "feature_set_version": "v2",
        "input_data_dir": str(V2_DATA_DIR),
        "artifact_dir": str(artifact_dir),
        "raw_player_count": len(raw_players),
        "excluded_player_count": len(excluded_players),
        "excluded_players": excluded_players,
        "canonical_player_count": len(canonical_players),
        "analytics_input_count": len(analytics_inputs),
        "skipped_analytics_count": len(skipped_analytics),
        "scored_row_count": n_scored,
        "final_board_row_count": len(final_board),
        "row_validation_error_count": n_errors,
        "acceptance_failure_count": n_acceptance,
        "is_promotable": is_promotable,
        "acceptance_failures": scoring_result.acceptance_failures,
        "scout_anchor_active": scout_anchor_active,
        "aggregation_run_id_used": aggregation_run_id,
        "apply_scout_adjustment": False,
        "scout_anchor_diagnostics": scout_anchor_diagnostics,
        "score_distribution": validation_summary.get("score_distribution"),
        "family_counts": validation_summary.get("family_counts"),
        "position_counts": validation_summary.get("position_counts"),
        "completeness_summary": validation_summary.get("completeness_summary"),
        "middle_board_spread_metrics": validation_summary.get("middle_board_spread_metrics"),
        "variance_dominance_checks": validation_summary.get("variance_dominance_checks"),
        "correlation_vs_nfl_com_grade_normalized": validation_summary.get("correlation_vs_nfl_com_grade_normalized"),
        "correlation_vs_consensus_rank_proxy_v2": validation_summary.get("correlation_vs_consensus_rank_proxy_v2"),
    }

    def _json_default(val):
        if hasattr(val, "isoformat"):
            return val.isoformat()
        return str(val)

    summary_path = artifact_dir / "run_summary.json"
    summary_path.write_text(
        json.dumps(run_summary, indent=2, default=_json_default),
        encoding="utf-8",
    )
    print(f"[run_stage3_v2] Written: {summary_path}")

    # ------------------------------------------------------------------
    # 8. Print top-10 preview
    # ------------------------------------------------------------------
    print("\n[run_stage3_v2] Top 10 by final_rank:")
    print(f"  {'Rank':>4}  {'Name':<25} {'Pos':>5}  {'School':<22} {'Score':>7}")
    print(f"  {'-'*4}  {'-'*25} {'-'*5}  {'-'*22} {'-'*7}")
    for row in final_board[:10]:
        print(
            f"  {row['final_rank']:>4}  {row['player_name']:<25} {row['position']:>5}"
            f"  {row['school']:<22} {float(row['final_score']):>7.2f}"
        )

    print(f"\n[run_stage3_v2] Run complete. is_promotable={is_promotable}")
    if not is_promotable:
        print("[run_stage3_v2] NOTE: This run is NOT promotable. Review acceptance_failures in run_summary.json.")


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Stage 3 v2 runner")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Normalize and validate inputs without running the scorer.",
    )
    args = parser.parse_args()
    run(dry_run=args.dry_run)
