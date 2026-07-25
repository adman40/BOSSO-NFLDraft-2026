from __future__ import annotations

import csv
from dataclasses import dataclass
import html
import json
from pathlib import Path
import re
import ssl
from urllib.request import urlopen


BASE_DIR = Path("/Users/amanoni/Desktop/BOSSONFLProg/outputs/draft_mvp_20260419")
OUTPUT_DIR = Path("/Users/amanoni/Desktop/BOSSONFLProg/outputs/draft_mvp_extension_20260419")

SOURCE_URLS = {
    "miller_top_482": "https://www.espn.com/nfl/draft2026/story/_/id/47190881/2026-nfl-draft-rankings-matt-miller-top-prospects-players-positions",
    "reid_top_500": "https://www.espn.com/nfl/draft2026/story/_/id/47027232/2026-nfl-draft-rankings-jordan-reid-top-prospects-players-positions",
    "nfl_top_100": "https://www.nfl.com/news/eric-edholm-s-top-100-nfl-draft-prospects-2-0-ranking-the-best-players-in-the-2026-class",
}


@dataclass(frozen=True)
class Candidate:
    player_name: str
    school: str
    raw_position: str
    primary_rank: int
    primary_source: str
    source_ranks: dict[str, int]


def fetch_html(url: str) -> str:
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    with urlopen(url, timeout=30, context=ctx) as response:
        return response.read().decode("utf-8", errors="ignore")


def normalize_school(raw_school: str) -> str:
    cleaned = html.unescape(raw_school).strip().replace(".,", ".")
    replacements = {
        "Miami (FL)": "Miami",
        "Miami (Fla.)": "Miami",
        "NC State": "N.C. State",
        "North Carolina State": "N.C. State",
        "Connecticut": "UConn",
        "Central Florida": "UCF",
    }
    return replacements.get(cleaned, cleaned)


def normalize_name(name: str) -> str:
    cleaned = html.unescape(name).strip()
    cleaned = cleaned.replace(" Jr.", " Jr.").replace(" Jr", " Jr.")
    cleaned = cleaned.replace(" II.", " II").replace(" III.", " III")
    cleaned = cleaned.replace(" Jr..", " Jr.")
    cleaned = cleaned.replace(" Jr. ", " Jr. ")
    cleaned = cleaned.replace(" Jr", " Jr.")
    cleaned = cleaned.replace("George Gumbs Jr.", "George Gumbs Jr.")
    return cleaned


def normalize_name_key(name: str) -> str:
    lowered = normalize_name(name).lower()
    lowered = lowered.replace("jr.", "jr").replace("ii", "ii").replace("iii", "iii")
    lowered = re.sub(r"[^a-z0-9]+", "", lowered)
    return lowered


def slugify(value: str) -> str:
    slug = html.unescape(value).lower()
    slug = slug.replace("&", "and")
    slug = slug.replace("(fl)", "").replace("(fla.)", "")
    slug = slug.replace("(rs)", "")
    slug = slug.replace("uconn", "connecticut")
    slug = re.sub(r"[^a-z0-9]+", "_", slug)
    slug = re.sub(r"_+", "_", slug).strip("_")
    return slug


def normalize_position(raw_position: str) -> str | None:
    raw = html.unescape(raw_position).strip().upper()
    if raw in {"QB"}:
        return "QB"
    if raw in {"RB", "HB"}:
        return "RB"
    if raw in {"WR"}:
        return "WR"
    if raw in {"TE"}:
        return "TE"
    if raw in {"OT", "OG", "G", "C", "OL", "IOL"}:
        return "OL"
    if raw in {"EDGE", "DE"}:
        return "EDGE"
    if raw in {"DT", "DL", "NT"}:
        return "DL"
    if raw in {"LB"}:
        return "LB"
    if raw in {"CB", "NB", "DB"}:
        return "CB"
    if raw in {"S", "SAF"}:
        return "S"
    return None


def position_group(position: str) -> str:
    return "offense" if position in {"QB", "RB", "WR", "TE", "OL"} else "defense"


def parse_rank_section(html_text: str, start_rank: int, end_rank: int) -> list[tuple[int, str, str, str, int | None]]:
    pattern = re.compile(
        r'(\d+)\. <a [^>]*>([^<]+)</a>, ([^,]+), ([^<]+?)(?: \((\d+)\))?<br />'
    )
    rows: list[tuple[int, str, str, str, int | None]] = []
    for match in pattern.finditer(html_text):
        rank, player_name, raw_position, school, grade = match.groups()
        rank_int = int(rank)
        if not (start_rank <= rank_int <= end_rank):
            continue
        rows.append(
            (
                rank_int,
                normalize_name(player_name),
                raw_position.strip(),
                normalize_school(school),
                int(grade) if grade is not None else None,
            )
        )
    return rows


def score_from_board_rank(board_rank: int) -> float:
    if board_rank <= 110:
        return round(79.0 - (board_rank - 101) * 0.4, 1)
    if board_rank <= 150:
        return round(75.0 - (board_rank - 111) * 0.36, 1)
    return round(61.0 - (board_rank - 151) * (11.0 / 49.0), 1)


POSITION_PROFILE = {
    "QB": {
        "strengths": ["arm talent flashes", "functional mobility", "downfield aggressiveness", "pocket toughness"],
        "concerns": ["consistency from snap to snap", "decision-making under pressure", "accuracy volatility"],
        "role": "developmental backup with upside",
        "ath_boost": 0.5,
        "tech_boost": -1.0,
        "int_boost": -0.5,
    },
    "RB": {
        "strengths": ["one-cut burst", "passing-down utility", "contact balance", "special teams/rotation value"],
        "concerns": ["long-speed ceiling", "pass-pro refinement", "workload projection"],
        "role": "committee back / developmental RB2",
        "ath_boost": 1.0,
        "tech_boost": -0.5,
        "int_boost": -0.5,
    },
    "WR": {
        "strengths": ["vertical speed element", "ball-tracking flashes", "alignment flexibility", "return-game upside"],
        "concerns": ["route-tree development", "play-strength ceiling", "consistency at the catch point"],
        "role": "rotational receiver / sub-package target",
        "ath_boost": 1.0,
        "tech_boost": -0.5,
        "int_boost": -0.5,
    },
    "TE": {
        "strengths": ["move-tight-end traits", "red-zone matchup value", "athletic upside", "special teams utility"],
        "concerns": ["in-line blocking floor", "route detail", "overall polish"],
        "role": "TE2/TE3 with receiving upside",
        "ath_boost": 0.5,
        "tech_boost": -1.0,
        "int_boost": -0.5,
    },
    "OL": {
        "strengths": ["size and length", "positional flexibility", "play strength", "experienced reps"],
        "concerns": ["leverage consistency", "foot-speed ceiling", "hand-placement refinement"],
        "role": "reserve lineman with developmental starter traits",
        "ath_boost": -0.5,
        "tech_boost": -0.5,
        "int_boost": 0.0,
    },
    "EDGE": {
        "strengths": ["get-off flashes", "motor", "sub-package rush potential", "frame to develop"],
        "concerns": ["run-defense consistency", "rush-plan development", "play-strength ceiling"],
        "role": "developmental pass-rush specialist",
        "ath_boost": 1.0,
        "tech_boost": -1.0,
        "int_boost": -0.5,
    },
    "DL": {
        "strengths": ["interior power", "length and mass", "early-down value", "rotation upside"],
        "concerns": ["pass-rush ceiling", "pad-level consistency", "snap-to-snap impact"],
        "role": "rotational front-seven piece",
        "ath_boost": -0.5,
        "tech_boost": -1.0,
        "int_boost": -0.5,
    },
    "LB": {
        "strengths": ["run-and-hit temperament", "special teams projection", "range flashes", "sub-package versatility"],
        "concerns": ["block deconstruction", "coverage discipline", "processing consistency"],
        "role": "core special teamer / developmental linebacker",
        "ath_boost": 0.5,
        "tech_boost": -1.0,
        "int_boost": -0.5,
    },
    "CB": {
        "strengths": ["competitive coverage temperament", "length or speed traits", "special teams value", "outside/slot optionality"],
        "concerns": ["ball production consistency", "technique discipline", "play strength in traffic"],
        "role": "developmental coverage depth",
        "ath_boost": 0.5,
        "tech_boost": -1.0,
        "int_boost": -0.5,
    },
    "S": {
        "strengths": ["special teams floor", "range flashes", "alignment versatility", "physical temperament"],
        "concerns": ["play processing", "man-coverage matchups", "tackling consistency"],
        "role": "depth safety with teams value",
        "ath_boost": 0.0,
        "tech_boost": -1.0,
        "int_boost": -0.5,
    },
}


def build_candidates(existing_names: set[str]) -> list[Candidate]:
    miller_html = fetch_html(SOURCE_URLS["miller_top_482"])
    reid_html = fetch_html(SOURCE_URLS["reid_top_500"])

    miller_rows = parse_rank_section(miller_html, 101, 200)
    reid_rows = parse_rank_section(reid_html, 101, 200)

    candidates_by_key: dict[str, Candidate] = {}

    for source_name, rows in (("miller", miller_rows), ("reid", reid_rows)):
        for rank, player_name, raw_position, school, _grade in rows:
            if player_name in existing_names:
                continue
            normalized = normalize_position(raw_position)
            if normalized is None:
                continue
            key = normalize_name_key(player_name)
            existing = candidates_by_key.get(key)
            if existing is None:
                candidates_by_key[key] = Candidate(
                    player_name=player_name,
                    school=school,
                    raw_position=raw_position,
                    primary_rank=rank,
                    primary_source=source_name,
                    source_ranks={source_name: rank},
                )
            else:
                source_ranks = dict(existing.source_ranks)
                source_ranks[source_name] = rank
                primary_rank = existing.primary_rank
                primary_source = existing.primary_source
                if source_name == "miller" and existing.primary_source != "miller":
                    primary_rank = rank
                    primary_source = "miller"
                elif source_name == existing.primary_source:
                    primary_rank = min(primary_rank, rank)
                candidates_by_key[key] = Candidate(
                    player_name=existing.player_name,
                    school=existing.school,
                    raw_position=existing.raw_position,
                    primary_rank=primary_rank,
                    primary_source=primary_source,
                    source_ranks=source_ranks,
                )

    candidates = list(candidates_by_key.values())

    def sort_key(candidate: Candidate) -> tuple[int, int, int, str]:
        miller_rank = candidate.source_ranks.get("miller", 999)
        reid_rank = candidate.source_ranks.get("reid", 999)
        source_priority = 0 if "miller" in candidate.source_ranks else 1
        return (source_priority, min(miller_rank, reid_rank), reid_rank, candidate.player_name)

    ordered = sorted(candidates, key=sort_key)
    if len(ordered) < 100:
        raise ValueError(f"Need at least 100 candidates, found {len(ordered)}")
    return ordered[:100]


def build_summary(player_name: str, position: str, role: str, strengths: list[str], concerns: list[str], board_rank: int) -> str:
    tier = "fringe top-100" if board_rank <= 120 else "Day 2" if board_rank <= 160 else "Day 3/developmental"
    return (
        f"{player_name} is viewed as a {tier} {position} prospect with {strengths[0]} and {strengths[1]} helping him stay in the draftable pool. "
        f"The recurring questions center on {concerns[0]}, which is why the projection is closer to a {role} profile."
    )


def build_alternate_summary(player_name: str, position: str, strengths: list[str], concerns: list[str]) -> str:
    return (
        f"Public boards keep {player_name} in the mix because of {strengths[0]} and {strengths[1]}, but the profile still looks more developmental than finished. "
        f"{concerns[0].capitalize()} keeps the grade in the depth range."
    )


def clamp(value: float) -> float:
    return round(max(50.0, min(80.0, value)), 1)


def write_csv(path: Path, rows: list[dict[str, object]], fieldnames: list[str]) -> None:
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({key: ("NULL" if value is None else value) for key, value in row.items()})


def main() -> None:
    existing_players = list(csv.DictReader((BASE_DIR / "players.csv").open()))
    existing_names = {row["player_name"] for row in existing_players}
    existing_ids = {row["player_id"] for row in existing_players}

    candidates = build_candidates(existing_names)

    new_players: list[dict[str, object]] = []
    new_analytics: list[dict[str, object]] = []
    new_reports: list[dict[str, object]] = []

    seen_names: set[str] = set()
    seen_ids: set[str] = set(existing_ids)

    for index, candidate in enumerate(candidates, start=101):
        position = normalize_position(candidate.raw_position)
        assert position is not None

        player_id = f"{slugify(candidate.player_name)}_{position.lower()}_{slugify(candidate.school)}"
        if player_id in seen_ids:
            raise ValueError(f"Duplicate player_id: {player_id}")
        if candidate.player_name in seen_names:
            raise ValueError(f"Duplicate candidate name: {candidate.player_name}")
        seen_ids.add(player_id)
        seen_names.add(candidate.player_name)

        profile = POSITION_PROFILE[position]
        base_score = score_from_board_rank(index)

        dual_source_bonus = 1.2 if len(candidate.source_ranks) == 2 else 0.0
        miller_bonus = 0.8 if candidate.primary_source == "miller" else 0.0
        athleticism_score = clamp(base_score + profile["ath_boost"] + dual_source_bonus)
        production_score = clamp(base_score - 1.5 + miller_bonus + (0.6 if len(candidate.source_ranks) == 2 else 0.0))

        strengths = profile["strengths"]
        concerns = profile["concerns"]

        report_a_overall = clamp(base_score + 1.5 + dual_source_bonus)
        report_b_overall = clamp(base_score - 1.2 + (0.4 if len(candidate.source_ranks) == 2 else 0.0))

        trait_ath_base = clamp(base_score + profile["ath_boost"] + 1.0)
        trait_tech_base = clamp(base_score + profile["tech_boost"])
        trait_int_base = clamp(base_score + profile["int_boost"] + (0.6 if len(candidate.source_ranks) == 2 else 0.0))

        new_players.append(
            {
                "player_id": player_id,
                "player_name": candidate.player_name,
                "position": position,
                "position_group": position_group(position),
                "school": candidate.school,
                "draft_cycle": "2026",
            }
        )
        new_analytics.append(
            {
                "player_id": player_id,
                "height_inches": None,
                "weight_lbs": None,
                "production_score": production_score,
                "athleticism_score": athleticism_score,
                "base_score_proxy": base_score,
            }
        )
        new_reports.append(
            {
                "report_id": f"{player_id}_scout_a",
                "player_id": player_id,
                "scout_name": "scout_a",
                "overall_grade": report_a_overall,
                "trait_grade_athleticism": clamp(trait_ath_base + 0.5),
                "trait_grade_technique": clamp(trait_tech_base + 0.8),
                "trait_grade_intelligence": clamp(trait_int_base + 0.6),
                "summary": build_summary(candidate.player_name, position, profile["role"], strengths, concerns, index),
                "strengths": json.dumps(strengths[:3]),
                "concerns": json.dumps(concerns[:2]),
            }
        )
        new_reports.append(
            {
                "report_id": f"{player_id}_scout_b",
                "player_id": player_id,
                "scout_name": "scout_b",
                "overall_grade": report_b_overall,
                "trait_grade_athleticism": clamp(trait_ath_base - 0.6),
                "trait_grade_technique": clamp(trait_tech_base - 0.4),
                "trait_grade_intelligence": clamp(trait_int_base - 0.5),
                "summary": build_alternate_summary(candidate.player_name, position, strengths, concerns),
                "strengths": json.dumps([strengths[2], strengths[1], strengths[0]]),
                "concerns": json.dumps(concerns[:3]),
            }
        )

    if len(new_players) != 100:
        raise ValueError(f"Expected 100 new players, found {len(new_players)}")
    if len({row['player_id'] for row in new_players}) != 100:
        raise ValueError("New player_ids are not unique")
    if len({row['player_name'] for row in new_players}) != 100:
        raise ValueError("New player names are not unique")
    if any(row["player_name"] in existing_names for row in new_players):
        raise ValueError("Overlap with existing player names")
    if any(row["player_id"] in existing_ids for row in new_players):
        raise ValueError("Overlap with existing player ids")

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    write_csv(
        OUTPUT_DIR / "new_players.csv",
        new_players,
        ["player_id", "player_name", "position", "position_group", "school", "draft_cycle"],
    )
    write_csv(
        OUTPUT_DIR / "new_analytics_inputs.csv",
        new_analytics,
        ["player_id", "height_inches", "weight_lbs", "production_score", "athleticism_score", "base_score_proxy"],
    )
    write_csv(
        OUTPUT_DIR / "new_scout_reports.csv",
        new_reports,
        [
            "report_id",
            "player_id",
            "scout_name",
            "overall_grade",
            "trait_grade_athleticism",
            "trait_grade_technique",
            "trait_grade_intelligence",
            "summary",
            "strengths",
            "concerns",
        ],
    )

    summary = {
        "new_players": len(new_players),
        "new_analytics_inputs": len(new_analytics),
        "new_scout_reports": len(new_reports),
        "min_base_score": min(row["base_score_proxy"] for row in new_analytics),
        "max_base_score": max(row["base_score_proxy"] for row in new_analytics),
        "output_dir": str(OUTPUT_DIR),
    }
    (OUTPUT_DIR / "validation_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
