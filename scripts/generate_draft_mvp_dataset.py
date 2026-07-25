from __future__ import annotations

import csv
from dataclasses import dataclass
import html
import json
from pathlib import Path
import re
import ssl
from urllib.request import urlopen


OUTPUT_DIR = Path("/Users/amanoni/Desktop/BOSSONFLProg/outputs/draft_mvp_20260419")

SOURCE_URLS = {
    "nfl_top_100": "https://www.nfl.com/news/eric-edholm-s-top-100-nfl-draft-prospects-2-0-ranking-the-best-players-in-the-2026-class",
    "consensus_top_100": "https://www.arrowheadpride.com/kansas-city-chiefs-draft/199021/consensus-top-100-nfl-draft-prospects-rankings",
    "espn_top_150": "https://www.espn.com/nfl/draft2026/story/_/id/47590505/2026-nfl-draft-rankings-board-top-prospects-best-positional-field-yates",
}


@dataclass(frozen=True)
class PlayerSourceRow:
    rank: int
    player_name: str
    school: str
    raw_position: str
    blurb: str


def fetch_html(url: str) -> str:
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    with urlopen(url, timeout=30, context=ctx) as response:
        return response.read().decode("utf-8", errors="ignore")


def normalize_school(raw_school: str) -> str:
    cleaned = html.unescape(raw_school).strip()
    replacements = {
        "Miami (FL)": "Miami",
        "MIssouri": "Missouri",
        "Kentrucky": "Kentucky",
        "Connecticut": "UConn",
        "Central Florida": "UCF",
    }
    return replacements.get(cleaned, cleaned)


def normalize_name_for_match(name: str) -> str:
    lowered = html.unescape(name).lower()
    lowered = lowered.replace("jr.", "jr").replace("ii", "ii").replace("iii", "iii")
    lowered = re.sub(r"[^a-z0-9]+", "", lowered)
    return lowered


def slugify(value: str) -> str:
    slug = html.unescape(value).lower()
    slug = slug.replace("&", "and")
    slug = slug.replace("(fl)", "").replace("(rs)", "")
    slug = slug.replace("uconn", "connecticut")
    slug = re.sub(r"[^a-z0-9]+", "_", slug)
    slug = re.sub(r"_+", "_", slug).strip("_")
    return slug


def normalize_position(raw_position: str) -> str:
    raw = html.unescape(raw_position).strip().upper()
    raw = raw.replace("·", "|")
    if raw.startswith("LB/EDGE"):
        return "EDGE"
    if raw.startswith("QB"):
        return "QB"
    if raw.startswith("RB"):
        return "RB"
    if raw.startswith("WR"):
        return "WR"
    if raw.startswith("TE"):
        return "TE"
    if raw.startswith("EDGE"):
        return "EDGE"
    if raw.startswith("DT"):
        return "DL"
    if raw.startswith("LB"):
        return "LB"
    if raw.startswith("CB") or raw.startswith("NB") or raw.startswith("DB"):
        return "CB"
    if raw.startswith("S"):
        return "S"
    if raw.startswith("OT") or raw.startswith("OG") or raw.startswith("C") or raw.startswith("OL") or raw == "G":
        return "OL"
    raise ValueError(f"Unhandled position: {raw_position}")


def position_group(position: str) -> str:
    return "offense" if position in {"QB", "RB", "WR", "TE", "OL"} else "defense"


def height_to_inches(height_text: str | None) -> int | None:
    if not height_text:
        return None
    match = re.fullmatch(r"(\d+)-(\d+)", height_text)
    if not match:
        return None
    feet, inches = match.groups()
    return int(feet) * 12 + int(inches)


def clean_html_text(value: str) -> str:
    text = re.sub(r"<[^>]+>", "", value)
    text = html.unescape(text)
    text = text.replace("\xa0", " ")
    text = re.sub(r"\s+", " ", text).strip()
    return text


def parse_nfl_top_100(html_text: str) -> list[PlayerSourceRow]:
    pattern = re.compile(
        r'nfl-o-ranked-item__label--second">(\d+)</div>.*?'
        r'nfl-o-ranked-item__title"><a[^>]*>([^<]+)</a></div>'
        r'<div class="nfl-o-ranked-item__info"><span>([^<]+)</span> <span> &middot; </span> <span>([^<]+)</span></div>.*?'
        r'<div class="nfl-c-body-part--text"><p>(.*?)</p></div>',
        re.S,
    )
    rows: list[PlayerSourceRow] = []
    for match in pattern.finditer(html_text):
        rank, name, school, raw_position, blurb = match.groups()
        rows.append(
            PlayerSourceRow(
                rank=int(rank),
                player_name=clean_html_text(name),
                school=normalize_school(school),
                raw_position=clean_html_text(raw_position),
                blurb=clean_html_text(blurb),
            )
        )
    if len(rows) != 100:
        raise ValueError(f"Expected 100 NFL prospects, found {len(rows)}")
    return rows


def parse_consensus_ranks(html_text: str) -> dict[str, int]:
    pattern = re.compile(
        r"<tr[^>]*>\s*<td[^>]*>\s*(\d+)\s*</td>\s*"
        r"<td[^>]*>\s*([A-Z]+)<br[^>]*>\((\d+)\)</td>\s*"
        r"<td[^>]*>.*?<span[^>]*>([^<]+)<br></span><span[^>]*>([^<]+)</span></td>\s*</tr>",
        re.S,
    )
    rows: dict[str, int] = {}
    for match in pattern.finditer(html_text):
        rank, _pos, _pos_rank, player_name, school = match.groups()
        key = normalize_name_for_match(clean_html_text(player_name))
        rows[key] = int(rank)
    if len(rows) != 100:
        raise ValueError(f"Expected 100 consensus ranks, found {len(rows)}")
    return rows


def parse_espn_measurements_and_blurbs(html_text: str) -> dict[str, dict[str, object]]:
    pattern = re.compile(
        r"<h2>(\d+)\. <a [^>]*>([^<]+)</a>, ([^,]+), ([^<]+)</h2>(.*?)<hr>",
        re.S,
    )
    rows: dict[str, dict[str, object]] = {}
    for match in pattern.finditer(html_text):
        rank, player_name, raw_position, school, block = match.groups()
        hw = re.search(
            r"<strong>Height:</strong> ([0-9-]+) \| <strong>Weight:</strong> (\d+) \| <strong>Grade:</strong> ([^<]+)</p>",
            block,
        )
        if not hw:
            continue
        paragraphs = [clean_html_text(p) for p in re.findall(r"<p>(.*?)</p>", block, re.S)]
        key = normalize_name_for_match(player_name)
        rows[key] = {
            "rank": int(rank),
            "height_inches": height_to_inches(hw.group(1)),
            "weight_lbs": int(hw.group(2)),
            "espn_position": raw_position.strip(),
            "school": normalize_school(school),
            "blurbs": paragraphs[1:],
        }
    return rows


def score_from_rank(rank: int) -> float:
    if rank <= 10:
        return round(100.0 - (rank - 1) * 1.0, 1)
    if rank <= 32:
        return round(89.0 - (rank - 11) * (9.0 / 21.0), 1)
    return round(79.0 - (rank - 33) * (19.0 / 67.0), 1)


def detect_flags(text: str) -> dict[str, bool]:
    lowered = text.lower()
    return {
        "explosive": any(word in lowered for word in ["explosive", "burst", "speed", "quickness", "dynamic", "fluid", "range", "get-off", "accelerat", "athletic"]),
        "polished": any(word in lowered for word in ["polished", "savvy", "instinct", "feel", "smooth", "reliable", "disciplined", "steady", "football iq", "communicator", "poise"]),
        "productive": any(word in lowered for word in ["productive", "production", "career", "touchdown", "sack", "pressure", "interception", "pass break", "forced fumble", "starts", "resume"]),
        "versatile": any(word in lowered for word in ["versatile", "hybrid", "inside", "outside", "slot", "box", "multiple", "alignment", "joker", "detached", "all over"]),
        "power": any(word in lowered for word in ["power", "strong", "strength", "violent", "mass", "thick", "nasty", "bull-rush", "forklift", "mauling"]),
        "medical": bool(
            re.search(
                r"\binjur(?:y|ies)?\b|\bacl\b|\bsurgery\b|\bmedical\b|\bhamstring\b|\bdurability\b|\breadiness\b|\btorn\b|foot injury|foot surgery",
                lowered,
            )
        ),
        "developmental": any(word in lowered for word in ["develop", "inexperience", "unfinished", "raw", "new to football", "needs time", "upside"]),
        "consistency": any(word in lowered for word in ["inconsistent", "consistency", "quiet", "questions", "worry", "risk", "lack", "ordinary traits", "limited"]),
        "size": any(
            phrase in lowered
            for phrase in [
                "short arms",
                "smaller frame",
                "undersized",
                "size limitations",
                "lack of elite speed",
                "sawed-off",
                "smaller, lighter frame",
                "sub-31-inch arms",
                "ordinary physical traits",
            ]
        ),
        "blocking": any(word in lowered for word in ["blocker", "blocking is", "blocking limitation", "doesn't offer much as a blocker", "below-average blocking"]),
        "tackling": any(
            phrase in lowered
            for phrase in [
                "tackling issues",
                "tackling concerns",
                "improve his tackling",
                "open-field tackling",
            ]
        ),
        "penalties": "penalty" in lowered or "flagged" in lowered,
        "older": bool(re.search(r"\b25\b|\bturn(?:ing)? 24\b|\bturn(?:ing)? 25\b|\bolder\b", lowered)),
    }


POSITION_DEFAULT_STRENGTHS = {
    "QB": ["ball placement", "functional mobility", "poise under pressure"],
    "RB": ["burst to daylight", "receiving value", "contact balance"],
    "WR": ["ball skills", "route pacing", "body control"],
    "TE": ["mismatch receiving value", "seam flexibility", "catch-point comfort"],
    "OL": ["pass-pro balance", "play strength", "movement skills"],
    "EDGE": ["get-off", "rush upside", "motor"],
    "DL": ["block destruction", "run-game power", "interior quickness"],
    "LB": ["range", "run-and-hit temperament", "coverage awareness"],
    "CB": ["mirror ability", "competitive ball skills", "coverage versatility"],
    "S": ["range", "trigger downhill", "alignment versatility"],
}

POSITION_DEFAULT_CONCERNS = {
    "QB": ["handling muddy pockets", "consistency outside structure"],
    "RB": ["inside-run consistency", "long-term workload projection"],
    "WR": ["separation consistency", "play-strength ceiling"],
    "TE": ["in-line blocking floor", "route-detail refinement"],
    "OL": ["leverage consistency", "length/anchor questions"],
    "EDGE": ["run-defense consistency", "counter development"],
    "DL": ["pass-rush plan", "down-to-down consistency"],
    "LB": ["taking on blocks", "coverage spacing discipline"],
    "CB": ["penalty risk", "run-support consistency"],
    "S": ["tackling consistency", "man-coverage matchups"],
}


def strength_candidates(position: str, flags: dict[str, bool]) -> list[str]:
    phrases: list[str] = []
    if flags["explosive"]:
        phrases.append(
            {
                "QB": "functional movement skills",
                "RB": "explosive acceleration",
                "WR": "vertical acceleration",
                "TE": "movement mismatch ability",
                "OL": "light-footed movement",
                "EDGE": "explosive first step",
                "DL": "interior burst",
                "LB": "sideline-to-sideline range",
                "CB": "closing speed",
                "S": "play range",
            }[position]
        )
    if flags["polished"]:
        phrases.append(
            {
                "QB": "ball placement and poise",
                "RB": "tempo and vision",
                "WR": "route polish",
                "TE": "savvy receiving feel",
                "OL": "hand usage and balance",
                "EDGE": "rush feel",
                "DL": "hand discipline",
                "LB": "instinctive processing",
                "CB": "coverage feel",
                "S": "processing and communication",
            }[position]
        )
    if flags["productive"]:
        phrases.append(
            {
                "QB": "high-end production profile",
                "RB": "proven production profile",
                "WR": "playmaking production",
                "TE": "receiving production",
                "OL": "experienced starting profile",
                "EDGE": "disruptive production",
                "DL": "impact-play flashes",
                "LB": "playmaking production",
                "CB": "ball production",
                "S": "ball production",
            }[position]
        )
    if flags["versatile"]:
        phrases.append(
            {
                "QB": "play-creation flexibility",
                "RB": "three-down usage potential",
                "WR": "alignment versatility",
                "TE": "detach-and-move versatility",
                "OL": "scheme versatility",
                "EDGE": "alignment versatility",
                "DL": "front versatility",
                "LB": "hybrid deployment value",
                "CB": "slot/outside flexibility",
                "S": "alignment versatility",
            }[position]
        )
    if flags["power"]:
        phrases.append(
            {
                "QB": "toughness through contact",
                "RB": "finishing power",
                "WR": "catch-point strength",
                "TE": "play strength",
                "OL": "play strength",
                "EDGE": "power through contact",
                "DL": "block-moving power",
                "LB": "strike power",
                "CB": "press competitiveness",
                "S": "downhill physicality",
            }[position]
        )
    for fallback in POSITION_DEFAULT_STRENGTHS[position]:
        if fallback not in phrases:
            phrases.append(fallback)
    return phrases[:4]


def concern_candidates(position: str, flags: dict[str, bool]) -> list[str]:
    phrases: list[str] = []
    if flags["medical"]:
        phrases.append("medical history to vet")
    if flags["developmental"]:
        phrases.append(
            {
                "QB": "consistency still developing",
                "RB": "processing details still developing",
                "WR": "route-tree refinement",
                "TE": "all-around game still developing",
                "OL": "technique refinement still needed",
                "EDGE": "pass-rush plan still developing",
                "DL": "rush plan still developing",
                "LB": "processing refinement still needed",
                "CB": "technique refinement still needed",
                "S": "role definition still developing",
            }[position]
        )
    if flags["consistency"]:
        phrases.append("down-to-down consistency")
    if flags["size"]:
        phrases.append(
            {
                "QB": "physical ceiling questions",
                "RB": "size/workload questions",
                "WR": "play-strength ceiling",
                "TE": "play-strength ceiling",
                "OL": "length or leverage questions",
                "EDGE": "frame/length questions",
                "DL": "body-type variance",
                "LB": "size profile vs. traffic",
                "CB": "boundary size profile",
                "S": "top-end traits ceiling",
            }[position]
        )
    if flags["blocking"] and position in {"TE", "WR"}:
        phrases.append("blocking floor")
    if flags["tackling"] and position in {"CB", "S", "LB"}:
        phrases.append("tackle consistency in space")
    if flags["penalties"] and position == "CB":
        phrases.append("penalty discipline")
    if flags["older"]:
        phrases.append("older rookie profile")
    for fallback in POSITION_DEFAULT_CONCERNS[position]:
        if fallback not in phrases:
            phrases.append(fallback)
    return phrases[:3]


def build_trait_scores(position: str, base_score: float, flags: dict[str, bool]) -> tuple[float, float, float]:
    athleticism = base_score - 1.0
    technique = base_score - 3.0
    intelligence = base_score - 2.0

    position_ath = {"QB": -4, "RB": 2, "WR": 1, "TE": 0, "OL": -2, "EDGE": 2, "DL": -1, "LB": 2, "CB": 2, "S": 1}
    athleticism += position_ath[position]

    if flags["explosive"]:
        athleticism += 5
    if flags["power"]:
        athleticism += 1.5
    if flags["size"]:
        athleticism -= 3
    if flags["medical"]:
        athleticism -= 2.5

    if flags["polished"]:
        technique += 4
        intelligence += 4
    if flags["versatile"]:
        intelligence += 2.5
    if flags["productive"]:
        technique += 1.5
    if flags["developmental"]:
        technique -= 4.5
        intelligence -= 1
    if flags["consistency"]:
        technique -= 2
    if flags["older"]:
        intelligence += 0.5

    def clamp(value: float) -> float:
        return round(max(55.0, min(99.0, value)), 1)

    return clamp(athleticism), clamp(technique), clamp(intelligence)


def clamp_score(value: float) -> float:
    return round(max(55.0, min(99.0, value)), 1)


def build_summary(player_name: str, position: str, strengths: list[str], concerns: list[str], overall: float, optimistic: bool) -> str:
    tier_phrase = "top-of-board" if overall >= 90 else "early-round" if overall >= 80 else "Day 2/3"
    if optimistic:
        return (
            f"{player_name} profiles as a {tier_phrase} {position} prospect with {strengths[0]} and {strengths[1]} driving the projection. "
            f"The biggest question is {concerns[0]}."
        )
    return (
        f"{player_name}'s appeal is built on {strengths[0]} and {strengths[1]}, which gives him a clear NFL role. "
        f"{concerns[0].capitalize()} keeps the grade a notch lower."
    )


def build_dataset() -> tuple[list[dict[str, object]], list[dict[str, object]], list[dict[str, object]]]:
    nfl_html = fetch_html(SOURCE_URLS["nfl_top_100"])
    consensus_html = fetch_html(SOURCE_URLS["consensus_top_100"])
    espn_html = fetch_html(SOURCE_URLS["espn_top_150"])

    nfl_rows = parse_nfl_top_100(nfl_html)
    consensus_ranks = parse_consensus_ranks(consensus_html)
    espn_rows = parse_espn_measurements_and_blurbs(espn_html)

    players: list[dict[str, object]] = []
    analytics: list[dict[str, object]] = []
    scout_reports: list[dict[str, object]] = []

    seen_player_ids: set[str] = set()

    for row in nfl_rows:
        match_key = normalize_name_for_match(row.player_name)
        position = normalize_position(row.raw_position)
        school = normalize_school(row.school)
        player_id = f"{slugify(row.player_name)}_{position.lower()}_{slugify(school)}"
        if player_id in seen_player_ids:
            raise ValueError(f"Duplicate player id: {player_id}")
        seen_player_ids.add(player_id)

        espn_info = espn_rows.get(match_key, {})
        combined_text = row.blurb
        if espn_info.get("blurbs"):
            combined_text += " " + " ".join(str(blurp) for blurp in espn_info["blurbs"])
        flags = detect_flags(combined_text)

        consensus_rank = consensus_ranks.get(match_key)
        effective_rank = consensus_rank if consensus_rank is not None else min(100, row.rank + 7)
        base_score = score_from_rank(effective_rank)

        athleticism_trait, technique_trait, intelligence_trait = build_trait_scores(position, base_score, flags)
        production_score = clamp_score(base_score - 4 + (5 if flags["productive"] else 0) + (2 if flags["polished"] else 0) - (3 if flags["medical"] else 0) - (2 if flags["consistency"] else 0))
        athleticism_score = clamp_score(base_score - 2 + (6 if flags["explosive"] else 0) + (2 if flags["power"] else 0) - (3 if flags["size"] else 0) - (2 if flags["medical"] else 0))

        strengths = strength_candidates(position, flags)
        concerns = concern_candidates(position, flags)

        players.append(
            {
                "player_id": player_id,
                "player_name": row.player_name,
                "position": position,
                "position_group": position_group(position),
                "school": school,
                "draft_cycle": "2026",
            }
        )
        analytics.append(
            {
                "player_id": player_id,
                "height_inches": espn_info.get("height_inches"),
                "weight_lbs": espn_info.get("weight_lbs"),
                "production_score": production_score,
                "athleticism_score": athleticism_score,
                "base_score_proxy": base_score,
            }
        )

        scout_a_overall = clamp_score(base_score + (1.5 if flags["polished"] else 0.0) + (1.5 if flags["explosive"] else 0.0) - (1.0 if flags["medical"] else 0.0))
        scout_b_overall = clamp_score(base_score - 1.5 - (1.0 if flags["consistency"] else 0.0))

        scout_reports.append(
            {
                "report_id": f"{player_id}_scout_a",
                "player_id": player_id,
                "scout_name": "scout_a",
                "overall_grade": scout_a_overall,
                "trait_grade_athleticism": clamp_score(athleticism_trait + 1.0),
                "trait_grade_technique": clamp_score(technique_trait + 0.5),
                "trait_grade_intelligence": clamp_score(intelligence_trait + 1.0),
                "summary": build_summary(row.player_name, position, strengths, concerns, scout_a_overall, optimistic=True),
                "strengths": json.dumps(strengths[:3]),
                "concerns": json.dumps(concerns[:2]),
            }
        )
        scout_reports.append(
            {
                "report_id": f"{player_id}_scout_b",
                "player_id": player_id,
                "scout_name": "scout_b",
                "overall_grade": scout_b_overall,
                "trait_grade_athleticism": clamp_score(athleticism_trait - 1.0),
                "trait_grade_technique": clamp_score(technique_trait - 0.5),
                "trait_grade_intelligence": clamp_score(intelligence_trait - 0.5),
                "summary": build_summary(row.player_name, position, strengths, concerns, scout_b_overall, optimistic=False),
                "strengths": json.dumps(list(reversed(strengths[:3]))),
                "concerns": json.dumps(concerns[:3]),
            }
        )

    return players, analytics, scout_reports


def write_csv(path: Path, rows: list[dict[str, object]], fieldnames: list[str]) -> None:
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            normalized = {key: ("NULL" if value is None else value) for key, value in row.items()}
            writer.writerow(normalized)


def validate(players: list[dict[str, object]], analytics: list[dict[str, object]], scout_reports: list[dict[str, object]]) -> None:
    if len(players) != 100:
        raise ValueError(f"Expected 100 players, found {len(players)}")
    if len({row['player_id'] for row in players}) != 100:
        raise ValueError("Player ids are not unique")
    if len(analytics) != 100:
        raise ValueError(f"Expected 100 analytics rows, found {len(analytics)}")
    if len(scout_reports) != 200:
        raise ValueError(f"Expected 200 scout reports, found {len(scout_reports)}")

    player_ids = {row["player_id"] for row in players}
    analytics_ids = {row["player_id"] for row in analytics}
    report_ids = {row["player_id"] for row in scout_reports}
    if player_ids != analytics_ids or player_ids != report_ids:
        raise ValueError("Player ids do not align across datasets")

    counts: dict[str, int] = {}
    for row in scout_reports:
        counts[row["player_id"]] = counts.get(row["player_id"], 0) + 1
        if row["report_id"] in {"", None}:
            raise ValueError("Blank report id")
        for field in [
            "overall_grade",
            "trait_grade_athleticism",
            "trait_grade_technique",
            "trait_grade_intelligence",
        ]:
            value = float(row[field])
            if not 0 <= value <= 100:
                raise ValueError(f"Out-of-range scout value for {row['report_id']}: {field}={value}")
    if any(count < 2 for count in counts.values()):
        raise ValueError("Each player must have at least two scout reports")

    for row in analytics:
        for field in ["production_score", "athleticism_score", "base_score_proxy"]:
            value = float(row[field])
            if not 0 <= value <= 100:
                raise ValueError(f"Out-of-range analytics value for {row['player_id']}: {field}={value}")


def main() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    players, analytics, scout_reports = build_dataset()
    validate(players, analytics, scout_reports)

    players_path = OUTPUT_DIR / "players.csv"
    analytics_path = OUTPUT_DIR / "analytics_inputs.csv"
    reports_path = OUTPUT_DIR / "scout_reports.csv"

    write_csv(
        players_path,
        players,
        ["player_id", "player_name", "position", "position_group", "school", "draft_cycle"],
    )
    write_csv(
        analytics_path,
        analytics,
        ["player_id", "height_inches", "weight_lbs", "production_score", "athleticism_score", "base_score_proxy"],
    )
    write_csv(
        reports_path,
        scout_reports,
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
        "players": len(players),
        "analytics_inputs": len(analytics),
        "scout_reports": len(scout_reports),
        "output_dir": str(OUTPUT_DIR),
    }
    (OUTPUT_DIR / "validation_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
