from __future__ import annotations

import csv
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
import html
from io import StringIO
import json
import math
from pathlib import Path
import re
import ssl
import urllib.parse
from urllib.request import Request, urlopen

import pandas as pd


OUTPUT_DIR = Path("/Users/amanoni/Desktop/BOSSONFLProg/outputs/draft_analytics_v2_20260420")

NFL_BASE = "https://www.nfl.com/draft/tracker/2026/prospects"
ESPN_SEARCH_URL = "https://site.api.espn.com/apis/search/v2?query={query}"

LOCKED_POSITIONS = {"QB", "RB", "WR", "TE", "OT", "IOL", "EDGE", "DT", "LB", "CB", "S", "K", "P", "LS"}
LOCKED_POSITION_GROUPS = {"offense", "defense", "special_teams"}

NFL_POSITION_PATHS = {
    "QB": "qb_all",
    "RB": "rb_all",
    "WR": "wr_all",
    "TE": "te_all",
    "OT": "ot_all",
    "IOL_G": "g_all",
    "IOL_C": "c_all",
    "EDGE": "edge_all",
    "DT": "dt_all",
    "LB": "lb_all",
    "CB": "cb_all",
    "S": "saf_all",
    "K": "k_all",
    "P": "p_all",
    "LS": "ls_all",
}

RAW_POSITION_MAP = {
    "QB": "QB",
    "RB": "RB",
    "WR": "WR",
    "TE": "TE",
    "OT": "OT",
    "G": "IOL",
    "C": "IOL",
    "EDGE": "EDGE",
    "DT": "DT",
    "LB": "LB",
    "CB": "CB",
    "SAF": "S",
    "K": "K",
    "P": "P",
    "LS": "LS",
}

POSITION_GROUP_MAP = {
    "QB": "offense",
    "RB": "offense",
    "WR": "offense",
    "TE": "offense",
    "OT": "offense",
    "IOL": "offense",
    "EDGE": "defense",
    "DT": "defense",
    "LB": "defense",
    "CB": "defense",
    "S": "defense",
    "K": "special_teams",
    "P": "special_teams",
    "LS": "special_teams",
}

SCHOOL_DISPLAY_MAP = {
    "ALABAMA": "Alabama",
    "ARIZONA STATE": "Arizona State",
    "ARKANSAS": "Arkansas",
    "AUBURN": "Auburn",
    "BOSTON COLLEGE": "Boston College",
    "BOISE STATE": "Boise State",
    "BUFFALO": "Buffalo",
    "BYU": "BYU",
    "CALIFORNIA": "California",
    "CINCINNATI": "Cincinnati",
    "CLEMSON": "Clemson",
    "CONNECTICUT": "UConn",
    "DUKE": "Duke",
    "FLORIDA": "Florida",
    "GEORGIA": "Georgia",
    "GEORGIA SOUTHERN": "Georgia Southern",
    "GEORGIA TECH": "Georgia Tech",
    "ILLINOIS": "Illinois",
    "INDIANA": "Indiana",
    "IOWA": "Iowa",
    "KANSAS STATE": "Kansas State",
    "KENTUCKY": "Kentucky",
    "LSU": "LSU",
    "MEMPHIS": "Memphis",
    "MIAMI": "Miami",
    "MICHIGAN": "Michigan",
    "MISSISSIPPI": "Ole Miss",
    "MISSOURI": "Missouri",
    "MONTANA": "Montana",
    "N.C. STATE": "N.C. State",
    "NAVY": "Navy",
    "NEBRASKA": "Nebraska",
    "NORTH DAKOTA STATE": "North Dakota State",
    "NORTHWESTERN": "Northwestern",
    "NOTRE DAME": "Notre Dame",
    "OHIO STATE": "Ohio State",
    "OKLAHOMA": "Oklahoma",
    "OREGON": "Oregon",
    "OREGON STATE": "Oregon State",
    "PENN STATE": "Penn State",
    "SAN DIEGO STATE": "San Diego State",
    "SMU": "SMU",
    "SOUTH ALABAMA": "South Alabama",
    "SOUTH CAROLINA": "South Carolina",
    "SOUTHEASTERN LOUISIANA": "Southeastern Louisiana",
    "STANFORD": "Stanford",
    "STEPHEN F. AUSTIN": "Stephen F. Austin",
    "TCU": "TCU",
    "TENNESSEE": "Tennessee",
    "TEXAS": "Texas",
    "TEXAS A&M": "Texas A&M",
    "TEXAS TECH": "Texas Tech",
    "TOLEDO": "Toledo",
    "UCF": "UCF",
    "UCLA": "UCLA",
    "USC": "USC",
    "UTAH": "Utah",
    "WASHINGTON": "Washington",
    "WAKE FOREST": "Wake Forest",
    "WESTERN MICHIGAN": "Western Michigan",
    "WISCONSIN": "Wisconsin",
    "WYOMING": "Wyoming",
}

SCHOOL_ALIASES = {
    "Alabama": {"alabama"},
    "Arizona State": {"arizona state"},
    "Arkansas": {"arkansas"},
    "Auburn": {"auburn"},
    "Boston College": {"boston college"},
    "Boise State": {"boise state"},
    "Buffalo": {"buffalo"},
    "BYU": {"byu", "brigham young"},
    "California": {"california", "cal"},
    "Cincinnati": {"cincinnati"},
    "Clemson": {"clemson"},
    "UConn": {"uconn", "connecticut"},
    "Duke": {"duke"},
    "Florida": {"florida"},
    "Georgia": {"georgia"},
    "Georgia Southern": {"georgia southern"},
    "Georgia Tech": {"georgia tech"},
    "Illinois": {"illinois"},
    "Indiana": {"indiana"},
    "Iowa": {"iowa"},
    "Kansas State": {"kansas state"},
    "Kentucky": {"kentucky"},
    "LSU": {"lsu", "louisiana state"},
    "Memphis": {"memphis"},
    "Miami": {"miami", "miami hurricanes"},
    "Michigan": {"michigan"},
    "Missouri": {"missouri"},
    "Montana": {"montana"},
    "N.C. State": {"nc state", "n c state", "north carolina state"},
    "Navy": {"navy"},
    "Nebraska": {"nebraska"},
    "North Dakota State": {"north dakota state"},
    "Northwestern": {"northwestern"},
    "Notre Dame": {"notre dame"},
    "Ohio State": {"ohio state"},
    "Oklahoma": {"oklahoma"},
    "Ole Miss": {"ole miss", "mississippi"},
    "Oregon": {"oregon"},
    "Oregon State": {"oregon state"},
    "Penn State": {"penn state"},
    "San Diego State": {"san diego state"},
    "SMU": {"smu", "southern methodist"},
    "South Alabama": {"south alabama"},
    "South Carolina": {"south carolina"},
    "Southeastern Louisiana": {"southeastern louisiana"},
    "Stanford": {"stanford"},
    "Stephen F. Austin": {"stephen f austin", "stephen f. austin"},
    "TCU": {"tcu", "texas christian"},
    "Tennessee": {"tennessee"},
    "Texas": {"texas"},
    "Texas A&M": {"texas a&m", "texas am"},
    "Texas Tech": {"texas tech"},
    "Toledo": {"toledo"},
    "UCF": {"ucf", "central florida"},
    "UCLA": {"ucla"},
    "USC": {"usc", "southern california"},
    "Utah": {"utah"},
    "Wake Forest": {"wake forest"},
    "Washington": {"washington"},
    "Western Michigan": {"western michigan"},
    "Wisconsin": {"wisconsin"},
    "Wyoming": {"wyoming"},
}

CLASS_SCORE_MAP = {
    "Redshirt Sophomore": 40.0,
    "Sophomore": 35.0,
    "Junior": 50.0,
    "Redshirt Junior": 58.0,
    "Senior": 70.0,
    "Redshirt Senior": 78.0,
    "Graduate Student": 82.0,
}

SIZE_PROFILE = {
    "QB": (76, 220, 4, 35),
    "RB": (71, 215, 3, 30),
    "WR": (74, 200, 4, 25),
    "TE": (77, 250, 3, 30),
    "OT": (78, 315, 3, 35),
    "IOL": (76, 310, 3, 35),
    "EDGE": (76, 255, 3, 30),
    "DT": (75, 305, 3, 40),
    "LB": (74, 235, 3, 25),
    "CB": (72, 190, 3, 20),
    "S": (72, 205, 3, 20),
    "K": (72, 200, 4, 30),
    "P": (74, 210, 4, 30),
    "LS": (74, 240, 3, 25),
}


@dataclass(frozen=True)
class Prospect:
    player_name: str
    raw_position: str
    position: str
    school: str
    class_year: str | None
    nfl_com_grade: float | None
    source_url_identity: str
    position_page_rank: int | None
    position_page_total: int | None


@dataclass
class EspnResolution:
    search_url: str
    player_url: str | None
    stats_url: str | None
    gamelog_url: str | None
    matched_subtitle: str | None
    athlete_id: str | None
    query_used: str


@dataclass
class PlayerEnrichment:
    class_year: str | None
    height_inches: int | None
    weight_lbs: int | None
    latest_season: int | None
    contribution_years: int
    games_played: int | None
    latest_stats: dict[str, dict[str, float | int | None]]
    resolution: EspnResolution


SSL_CONTEXT = ssl.create_default_context()
SSL_CONTEXT.check_hostname = False
SSL_CONTEXT.verify_mode = ssl.CERT_NONE


def fetch_text(url: str) -> str:
    request = Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urlopen(request, timeout=12, context=SSL_CONTEXT) as response:
        return response.read().decode("utf-8", errors="ignore")


def fetch_json(url: str) -> dict[str, object]:
    return json.loads(fetch_text(url))


def html_unescape(value: str | None) -> str | None:
    if value is None:
        return None
    return html.unescape(value).strip()


def normalize_name_key(name: str) -> str:
    text = html.unescape(name).lower()
    text = text.replace("jr.", "jr").replace("sr.", "sr").replace("ii", "ii").replace("iii", "iii")
    text = re.sub(r"[^a-z0-9]+", "", text)
    return text


def normalize_player_display_name(name: str) -> str:
    cleaned = html.unescape(name).strip()
    titled = cleaned.title()
    replacements = {
        " Ii": " II",
        " Iii": " III",
        " Iv": " IV",
        " Jr.": " Jr.",
        " Sr.": " Sr.",
        " Jr": " Jr.",
        " Sr": " Sr.",
    }
    for old, new in replacements.items():
        titled = titled.replace(old, new)
    return titled


def normalize_search_query(name: str) -> list[str]:
    variants = [name]
    stripped_periods = name.replace(".", "")
    stripped_apostrophes = stripped_periods.replace("'", "")
    no_hyphen = stripped_apostrophes.replace("-", " ")
    compact = re.sub(r"\s+", " ", no_hyphen).strip()
    for variant in (stripped_periods, stripped_apostrophes, compact):
        if variant and variant not in variants:
            variants.append(variant)
    return variants


def slugify(value: str) -> str:
    slug = html.unescape(value).lower()
    slug = slug.replace("&", "and")
    slug = slug.replace("'", "")
    slug = re.sub(r"[^a-z0-9]+", "_", slug)
    slug = re.sub(r"_+", "_", slug).strip("_")
    return slug


def normalize_school_display(raw_school: str) -> str:
    cleaned = raw_school.strip().upper()
    if cleaned in SCHOOL_DISPLAY_MAP:
        return SCHOOL_DISPLAY_MAP[cleaned]
    return cleaned.title()


def normalize_school_key(school: str) -> str:
    lowered = school.lower().replace("&", "and")
    lowered = lowered.replace(".", "").replace("'", "")
    lowered = lowered.replace("(", " ").replace(")", " ").replace("-", " ")
    lowered = re.sub(r"\s+", " ", lowered).strip()
    replacements = {
        "n c state": "nc state",
        "texas a m": "texas and m",
    }
    return replacements.get(lowered, lowered)


def school_aliases(school: str) -> set[str]:
    aliases = set(SCHOOL_ALIASES.get(school, set()))
    aliases.add(normalize_school_key(school))
    return aliases


def normalize_position(raw_position: str) -> str | None:
    normalized = RAW_POSITION_MAP.get(raw_position.strip().upper())
    if normalized in LOCKED_POSITIONS:
        return normalized
    return None


def parse_nfl_position_page(url: str) -> list[Prospect]:
    html_text = fetch_text(url)
    row_pattern = re.compile(
        r'data-analytics="(?P<analytics>[^"]*Draft Player Tile[^"]*)"[^>]*>'
        r'.*?<p class="display-5 italic text-black text-left">(?P<name>[^<]+)</p>'
        r'.*?<span aria-hidden="false" class="misc-1-stats font-medium text-ls-600 text-left flex-shrink-0 whitespace-nowrap">(?P<raw_pos>[^<]+)</span>'
        r'.*?<span aria-hidden="false" class="misc-1-stats font-medium text-ls-600 text-left flex-1 min-w-0 wrap-normal">(?P<school>[^<]+)</span>'
        r'(?:.*?<span aria-hidden="true" class="misc-1-stats font-medium text-ls-600 text-left flex-shrink-0 whitespace-nowrap hidden md:block">(?P<class_abbr>[^<]+)</span>'
        r'<span class="sr-only" data-testid="accessibility-label">(?P<class_name>[^<]+)</span>)?'
        r'.*?<span class="body-2-sans font-bold text-black">(?P<grade>[0-9.]+)</span>',
        re.S,
    )
    prospects: list[Prospect] = []
    for match in row_pattern.finditer(html_text):
        raw_pos = html_unescape(match.group("raw_pos")) or ""
        normalized_position = normalize_position(raw_pos)
        if normalized_position is None:
            continue
        analytics = json.loads(html.unescape(match.group("analytics")))
        rank_part = str(analytics.get("linkPosition", ""))
        page_rank = None
        page_total = None
        if ":" in rank_part:
            start_str, total_str = rank_part.split(":", 1)
            if start_str.isdigit():
                page_rank = int(start_str)
            if total_str.isdigit():
                page_total = int(total_str)
        prospects.append(
            Prospect(
                player_name=normalize_player_display_name(html_unescape(match.group("name")) or ""),
                raw_position=raw_pos,
                position=normalized_position,
                school=normalize_school_display(html_unescape(match.group("school")) or ""),
                class_year=html_unescape(match.group("class_name")),
                nfl_com_grade=float(match.group("grade")),
                source_url_identity=url,
                position_page_rank=page_rank,
                position_page_total=page_total,
            )
        )
    return prospects


def fetch_all_nfl_prospects() -> list[Prospect]:
    collected: dict[tuple[str, str, str], Prospect] = {}
    for path in NFL_POSITION_PATHS.values():
        page = 1
        expected_total: int | None = None
        while True:
            url = f"{NFL_BASE}/{path}?collegeClass=all&page={page}&status=all"
            rows = parse_nfl_position_page(url)
            if not rows:
                break
            if expected_total is None:
                expected_total = rows[0].position_page_total
            for row in rows:
                key = (normalize_name_key(row.player_name), row.position, normalize_school_key(row.school))
                if key not in collected:
                    collected[key] = row
            if expected_total is None or page * 50 >= expected_total:
                break
            page += 1
    prospects = sorted(
        collected.values(),
        key=lambda row: (
            -(row.nfl_com_grade or 0.0),
            row.player_name,
            row.school,
            row.position,
        ),
    )
    return prospects


def resolve_espn_player(prospect: Prospect) -> EspnResolution:
    aliases = school_aliases(prospect.school)
    last_response_url = ""
    for query in normalize_search_query(prospect.player_name):
        search_url = ESPN_SEARCH_URL.format(query=urllib.parse.quote(query))
        last_response_url = search_url
        data = fetch_json(search_url)
        player_groups = [row for row in data.get("results", []) if row.get("type") == "player"]
        if not player_groups:
            continue
        contents = []
        for group in player_groups:
            contents.extend(group.get("contents", []))
        exact_ncaaf = []
        for content in contents:
            if content.get("description") != "NCAAF":
                continue
            if normalize_name_key(str(content.get("displayName", ""))) != normalize_name_key(prospect.player_name):
                continue
            exact_ncaaf.append(content)
        if not exact_ncaaf:
            continue
        school_matches = []
        for content in exact_ncaaf:
            subtitle = normalize_school_key(str(content.get("subtitle", "")))
            if any(alias in subtitle for alias in aliases):
                school_matches.append(content)
        candidates = school_matches or exact_ncaaf
        if len(candidates) == 1:
            selected = candidates[0]
        else:
            selected = candidates[0]
        athlete_uid = str(selected.get("uid", ""))
        athlete_id = athlete_uid.rsplit(":", 1)[-1] if ":" in athlete_uid else None
        player_url = str(selected.get("link", {}).get("web")) if selected.get("link") else None
        stats_url = player_url.replace("/player/_/", "/player/stats/_/") if player_url else None
        gamelog_url = player_url.replace("/player/_/", "/player/gamelog/_/") if player_url else None
        return EspnResolution(
            search_url=search_url,
            player_url=player_url,
            stats_url=stats_url,
            gamelog_url=gamelog_url,
            matched_subtitle=str(selected.get("subtitle")) if selected.get("subtitle") else None,
            athlete_id=athlete_id,
            query_used=query,
        )
    return EspnResolution(
        search_url=last_response_url or ESPN_SEARCH_URL.format(query=urllib.parse.quote(prospect.player_name)),
        player_url=None,
        stats_url=None,
        gamelog_url=None,
        matched_subtitle=None,
        athlete_id=None,
        query_used=prospect.player_name,
    )


def parse_class_and_measurables(player_html: str) -> tuple[str | None, int | None, int | None]:
    class_match = re.search(r">Class</div><div[^>]*><div>([^<]+)</div>", player_html)
    htwt_match = re.search(r">HT/WT</div><div[^>]*><div>([^<]+)</div>", player_html)
    class_year = html_unescape(class_match.group(1)) if class_match else None
    height_inches = None
    weight_lbs = None
    if htwt_match:
        htwt = html.unescape(htwt_match.group(1))
        measure_match = re.search(r"(\d+)'\s*(\d+)\"\,\s*(\d+)\s*lbs", htwt)
        if measure_match:
            feet, inches, pounds = measure_match.groups()
            height_inches = int(feet) * 12 + int(inches)
            weight_lbs = int(pounds)
    return class_year, height_inches, weight_lbs


def is_season_table(df: pd.DataFrame) -> bool:
    columns = [str(col).strip().lower() for col in df.columns]
    return len(columns) == 2 and columns[0] == "season" and columns[1] == "team"


def flatten_columns(df: pd.DataFrame) -> list[str]:
    if isinstance(df.columns, pd.MultiIndex):
        flattened: list[str] = []
        for col in df.columns:
            parts = [str(part).strip() for part in col if str(part).strip() and str(part).strip().lower() != "nan"]
            if parts and re.match(r"^\d{4}", parts[0]) and len(parts) > 1:
                flattened.append(parts[-1])
            else:
                flattened.append(parts[-1] if parts else "")
        return flattened
    return [str(col).strip() for col in df.columns]


def latest_numeric_season(season_table: pd.DataFrame) -> tuple[int | None, int | None]:
    numeric_rows: list[tuple[int, int]] = []
    season_col = season_table.columns[0]
    for idx, value in enumerate(season_table[season_col].tolist()):
        text = str(value).strip()
        if text.isdigit():
            numeric_rows.append((int(text), idx))
    if not numeric_rows:
        return None, None
    numeric_rows.sort()
    return numeric_rows[-1]


def parse_stats_tables(stats_html: str) -> tuple[int | None, int, dict[str, dict[str, float | int | None]]]:
    try:
        tables = pd.read_html(StringIO(stats_html), flavor="lxml")
    except ValueError:
        return None, 0, {}
    latest_season = None
    seasons_seen: set[int] = set()
    latest_stats: dict[str, dict[str, float | int | None]] = {}
    index = 0
    while index + 1 < len(tables):
        season_table = tables[index]
        stats_table = tables[index + 1]
        if not is_season_table(season_table):
            index += 1
            continue
        season_value, row_idx = latest_numeric_season(season_table)
        if season_value is None or row_idx is None:
            index += 2
            continue
        seasons_seen.add(season_value)
        latest_season = max(latest_season or season_value, season_value)
        flattened = flatten_columns(stats_table)
        row = stats_table.iloc[row_idx]
        row_map: dict[str, float | int | None] = {}
        for col_name, value in zip(flattened, row.tolist(), strict=True):
            row_map[col_name.upper()] = None if pd.isna(value) else value
        if {"CMP", "ATT", "CMP%"}.issubset(row_map):
            latest_stats["passing"] = row_map
        elif {"REC", "YDS", "AVG", "TD"}.issubset(row_map) and "CAR" not in row_map:
            latest_stats["receiving"] = row_map
        elif {"CAR", "YDS", "AVG", "TD"}.issubset(row_map):
            latest_stats["rushing"] = row_map
        elif {"TOT", "SOLO", "AST"}.issubset(row_map):
            latest_stats["defense"] = row_map
        elif {"PASS", "RUSH", "REC", "RET", "TD", "PTS"}.issubset(row_map):
            latest_stats["scoring"] = row_map
        elif "ATT" in row_map and "LNG" in row_map:
            latest_stats["special_teams"] = row_map
        index += 2
    return latest_season, len(seasons_seen), latest_stats


def parse_games_played(gamelog_html: str, latest_season: int | None) -> int | None:
    try:
        tables = pd.read_html(StringIO(gamelog_html), flavor="lxml")
    except ValueError:
        return None
    game_date_patterns = (
        re.compile(r"^(Mon|Tue|Wed|Thu|Fri|Sat|Sun)\s+\d{1,2}/\d{1,2}$"),
        re.compile(r"^\d{1,2}/\d{1,2}$"),
    )
    games_played = 0
    for table in tables:
        top_header = str(table.columns[0][0]).strip() if isinstance(table.columns, pd.MultiIndex) else str(table.columns[0]).strip()
        if latest_season is not None:
            season_match = re.match(r"^(\d{4})", top_header)
            if not season_match or int(season_match.group(1)) != latest_season:
                continue
        columns = flatten_columns(table)
        if not columns or columns[0].strip().lower() != "date":
            continue
        date_values = table.iloc[:, 0].fillna("").astype(str).str.strip()
        count = int(
            date_values.map(
                lambda value: any(pattern.match(value) for pattern in game_date_patterns)
            ).sum()
        )
        games_played += count
    return games_played or None


def safe_number(value: object) -> float | int | None:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return value
    text = str(value).strip()
    if not text or text.lower() == "nan":
        return None
    try:
        if "." in text:
            return float(text)
        return int(text)
    except ValueError:
        return None


def scale(value: float | int | None, low: float, high: float) -> float | None:
    number = safe_number(value)
    if number is None:
        return None
    if high <= low:
        return None
    scaled = ((float(number) - low) / (high - low)) * 100.0
    return max(0.0, min(100.0, scaled))


def invert_scale(value: float | int | None, low: float, high: float) -> float | None:
    scaled = scale(value, low, high)
    if scaled is None:
        return None
    return 100.0 - scaled


def weighted_average(items: list[tuple[float | None, float]]) -> float | None:
    valid = [(value, weight) for value, weight in items if value is not None]
    if not valid:
        return None
    numerator = sum(value * weight for value, weight in valid)
    denominator = sum(weight for _, weight in valid)
    return round(numerator / denominator, 1)


def compute_experience_score(class_year: str | None, contribution_years: int, games_played: int | None) -> float | None:
    class_component = CLASS_SCORE_MAP.get(class_year or "")
    if class_component is None and contribution_years == 0 and games_played is None:
        return None
    year_component = min(max(contribution_years, 0), 4) / 4.0 * 18.0
    games_component = min(max(games_played or 0, 0), 16) / 16.0 * 22.0
    base = (class_component or 0.0) + year_component + games_component
    return round(max(0.0, min(100.0, base)), 1)


def compute_athleticism_score(position: str, height_inches: int | None, weight_lbs: int | None) -> float | None:
    if height_inches is None or weight_lbs is None:
        return None
    ideal_h, ideal_w, tol_h, tol_w = SIZE_PROFILE[position]
    height_score = max(0.0, 1.0 - (abs(height_inches - ideal_h) / tol_h))
    weight_score = max(0.0, 1.0 - (abs(weight_lbs - ideal_w) / tol_w))
    combined = (height_score * 0.45) + (weight_score * 0.55)
    return round(max(0.0, min(100.0, 40.0 + combined * 60.0)), 1)


def compute_production_score(position: str, stats: dict[str, dict[str, float | int | None]], games_played: int | None) -> float | None:
    passing = stats.get("passing", {})
    rushing = stats.get("rushing", {})
    receiving = stats.get("receiving", {})
    defense = stats.get("defense", {})
    if position == "QB":
        return weighted_average(
            [
                (scale(passing.get("YDS"), 1000, 4500), 0.30),
                (scale(passing.get("TD"), 5, 45), 0.25),
                (invert_scale(passing.get("INT"), 0, 20), 0.15),
                (scale(passing.get("CMP%"), 55, 75), 0.15),
                (scale(rushing.get("YDS"), 0, 600), 0.15),
            ]
        )
    if position == "RB":
        return weighted_average(
            [
                (scale(rushing.get("YDS"), 100, 1800), 0.35),
                (scale(rushing.get("AVG"), 3.0, 7.5), 0.15),
                (scale(rushing.get("TD"), 0, 20), 0.25),
                (scale(receiving.get("REC"), 0, 50), 0.10),
                (scale(receiving.get("YDS"), 0, 500), 0.15),
            ]
        )
    if position == "WR":
        return weighted_average(
            [
                (scale(receiving.get("REC"), 10, 100), 0.20),
                (scale(receiving.get("YDS"), 100, 1500), 0.35),
                (scale(receiving.get("AVG"), 8, 22), 0.15),
                (scale(receiving.get("TD"), 0, 18), 0.20),
                (scale(games_played, 4, 16), 0.10),
            ]
        )
    if position == "TE":
        return weighted_average(
            [
                (scale(receiving.get("REC"), 5, 80), 0.20),
                (scale(receiving.get("YDS"), 50, 1000), 0.35),
                (scale(receiving.get("AVG"), 8, 18), 0.15),
                (scale(receiving.get("TD"), 0, 12), 0.20),
                (scale(games_played, 4, 16), 0.10),
            ]
        )
    if position == "EDGE":
        return weighted_average(
            [
                (scale(defense.get("SACK"), 0, 15), 0.40),
                (scale(defense.get("TOT"), 10, 70), 0.20),
                (scale(defense.get("FF"), 0, 5), 0.15),
                (scale(defense.get("PD"), 0, 5), 0.10),
                (scale(games_played, 4, 16), 0.15),
            ]
        )
    if position == "DT":
        return weighted_average(
            [
                (scale(defense.get("SACK"), 0, 10), 0.30),
                (scale(defense.get("TOT"), 10, 60), 0.30),
                (scale(defense.get("FF"), 0, 3), 0.10),
                (scale(defense.get("PD"), 0, 5), 0.10),
                (scale(games_played, 4, 16), 0.20),
            ]
        )
    if position == "LB":
        return weighted_average(
            [
                (scale(defense.get("TOT"), 20, 140), 0.35),
                (scale(defense.get("SACK"), 0, 8), 0.15),
                (scale(defense.get("INT"), 0, 4), 0.15),
                (scale(defense.get("PD"), 0, 8), 0.10),
                (scale(games_played, 4, 16), 0.25),
            ]
        )
    if position in {"CB", "S"}:
        return weighted_average(
            [
                (scale(defense.get("INT"), 0, 6), 0.30),
                (scale(defense.get("PD"), 0, 15), 0.25),
                (scale(defense.get("TOT"), 10, 100), 0.20),
                (scale(defense.get("FF"), 0, 4), 0.10),
                (scale(games_played, 4, 16), 0.15),
            ]
        )
    return None


def nfl_grade_to_normalized(grade: float | None) -> float | None:
    if grade is None:
        return None
    normalized = ((grade - 5.0) / 2.5) * 100.0
    return round(max(0.0, min(100.0, normalized)), 1)


def rank_proxy(rank: int, total: int) -> float:
    if total <= 1:
        return 100.0
    return round(((total - rank) / (total - 1)) * 100.0, 1)


def completeness_score(values: list[object | None]) -> float:
    present = sum(1 for value in values if value is not None)
    return round((present / len(values)) * 100.0, 1)


def position_stats_fields(position: str, enrichment: PlayerEnrichment, latest_player_class: str | None) -> list[tuple[str | None, object | None]]:
    passing = enrichment.latest_stats.get("passing", {})
    rushing = enrichment.latest_stats.get("rushing", {})
    receiving = enrichment.latest_stats.get("receiving", {})
    defense = enrichment.latest_stats.get("defense", {})
    games_played = enrichment.games_played
    if position == "QB":
        return [
            ("passing_yards", safe_number(passing.get("YDS"))),
            ("passing_tds", safe_number(passing.get("TD"))),
            ("interceptions", safe_number(passing.get("INT"))),
            ("completion_pct", safe_number(passing.get("CMP%"))),
            ("rushing_yards", safe_number(rushing.get("YDS"))),
        ]
    if position == "RB":
        return [
            ("rushing_yards", safe_number(rushing.get("YDS"))),
            ("yards_per_carry", safe_number(rushing.get("AVG"))),
            ("rushing_tds", safe_number(rushing.get("TD"))),
            ("receptions", safe_number(receiving.get("REC"))),
            ("receiving_yards", safe_number(receiving.get("YDS"))),
        ]
    if position in {"WR", "TE"}:
        return [
            ("receptions", safe_number(receiving.get("REC"))),
            ("receiving_yards", safe_number(receiving.get("YDS"))),
            ("yards_per_reception", safe_number(receiving.get("AVG"))),
            ("receiving_tds", safe_number(receiving.get("TD"))),
            ("games_played", games_played),
        ]
    if position in {"EDGE", "DT"}:
        return [
            ("sacks", safe_number(defense.get("SACK"))),
            ("total_tackles", safe_number(defense.get("TOT"))),
            ("forced_fumbles", safe_number(defense.get("FF"))),
            ("passes_defended", safe_number(defense.get("PD"))),
            ("games_played", games_played),
        ]
    if position == "LB":
        return [
            ("total_tackles", safe_number(defense.get("TOT"))),
            ("sacks", safe_number(defense.get("SACK"))),
            ("interceptions", safe_number(defense.get("INT"))),
            ("passes_defended", safe_number(defense.get("PD"))),
            ("games_played", games_played),
        ]
    if position in {"CB", "S"}:
        return [
            ("interceptions", safe_number(defense.get("INT"))),
            ("passes_defended", safe_number(defense.get("PD"))),
            ("total_tackles", safe_number(defense.get("TOT"))),
            ("forced_fumbles", safe_number(defense.get("FF"))),
            ("games_played", games_played),
        ]
    if position in {"OT", "IOL"}:
        return [
            ("height_inches", enrichment.height_inches),
            ("weight_lbs", enrichment.weight_lbs),
            ("class_year", latest_player_class),
            ("games_played", games_played),
            ("awards_or_honors_count", None),
        ]
    return [(None, None)] * 5


def enrich_player(prospect: Prospect) -> PlayerEnrichment:
    resolution = resolve_espn_player(prospect)
    resolved_class_year = None
    height_inches = None
    weight_lbs = None
    latest_season = None
    contribution_years = 0
    games_played = None
    latest_stats: dict[str, dict[str, float | int | None]] = {}
    if resolution.player_url:
        try:
            player_html = fetch_text(resolution.player_url)
            resolved_class_year, height_inches, weight_lbs = parse_class_and_measurables(player_html)
        except Exception:
            pass
    if resolution.stats_url:
        try:
            stats_html = fetch_text(resolution.stats_url)
            latest_season, contribution_years, latest_stats = parse_stats_tables(stats_html)
        except Exception:
            pass
    if resolution.gamelog_url and prospect.position not in {"OT", "IOL"}:
        try:
            gamelog_html = fetch_text(resolution.gamelog_url)
            games_played = parse_games_played(gamelog_html, latest_season)
        except Exception:
            pass
    return PlayerEnrichment(
        class_year=resolved_class_year,
        height_inches=height_inches,
        weight_lbs=weight_lbs,
        latest_season=latest_season,
        contribution_years=contribution_years,
        games_played=games_played,
        latest_stats=latest_stats,
        resolution=resolution,
    )


def format_nullable(value: object | None) -> object:
    return "NULL" if value is None else value


def write_csv(path: Path, rows: list[dict[str, object]], fieldnames: list[str]) -> None:
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({field: format_nullable(row.get(field)) for field in fieldnames})


def write_markdown(path: Path, content: str) -> None:
    path.write_text(content.strip() + "\n", encoding="utf-8")


def build_data_dictionary() -> str:
    return """
# v2 Draft Analytics Data Dictionary

## Dataset Overview

- `players_v2.csv`: identity-anchored prospect table keyed by `player_id`. NFL.com draft tracker is the primary identity source.
- `analytics_inputs_v2.csv`: model-ready analytical inputs that combine verified measurables, latest-season production, ranking context, and engineered score fields.
- `position_stats_v2.csv`: raw latest-season position-aware stat slots. These are not universally comparable across positions.
- `source_manifest_v2.csv`: provenance ledger for identity, ranking context, measurables, and stats sources used for each player.

## Field Notes

### `players_v2.csv`

- `player_id`: stable snake_case identifier derived from player name, normalized position, and school.
- `position`: locked vocabulary: `QB`, `RB`, `WR`, `TE`, `OT`, `IOL`, `EDGE`, `DT`, `LB`, `CB`, `S`, `K`, `P`, `LS`.
- `position_group`: locked vocabulary: `offense`, `defense`, `special_teams`.
- `class_year`: NFL.com tracker class label when present.
- `nfl_com_grade`: raw NFL.com tracker grade.
- `source_name_identity` / `source_url_identity`: primary identity provenance, anchored to NFL.com draft tracker pages.

### `analytics_inputs_v2.csv`

- `games_played`: latest-season game count from ESPN game logs when the public page exposed it.
- `height_inches`, `weight_lbs`: verified public measurables from ESPN player pages.
- `experience_score`: engineered 0-100 proxy using class year, number of seasons with public stat rows, and latest-season games played when available.
- `production_score_v2`: engineered 0-100 position-aware latest-season production proxy. It uses different stat families by position and stays `NULL` when public production data is too thin to support it.
- `athleticism_score_v2`: engineered 0-100 measurable proxy based on verified height/weight only. This is a conservative size-profile score, not a combine-testing score.
- `consensus_rank_proxy_v2`: 0-100 board-strength proxy derived from the NFL.com top-200 prospect pool order used for this dataset.
- `nfl_com_grade_normalized`: NFL.com grade rescaled from a 5.0-7.5 tracker band into 0-100 and clipped.
- `base_score_inputs_completeness`: percent of key analytical inputs present across games played, measurables, engineered scores, and ranking fields.
- `source_name_primary` / `source_url_primary`: primary non-identity analytical provenance for the row, usually the ESPN stats page when resolved.

### `position_stats_v2.csv`

- `stat_*_name` / `stat_*_value`: raw latest-season position-aware stat slots.
- These fields are position-specific and should not be treated as universally comparable across positions.
- For OL and sparse positions, measurable or availability fields may be used in place of richer production stats when that is all the public record supports.
- `source_name_stats` / `source_url_stats`: provenance for the raw stat slot row.

### `source_manifest_v2.csv`

- `source_type`: one of `identity`, `ranking_context`, `measurables`, `stats`.
- `notes`: short audit note describing how the source contributed to the row.

## Raw vs Engineered Fields

- Raw fields: player identity, class year, NFL.com grade, games played, height, weight, and all `position_stats_v2` stat slots.
- Engineered fields: `experience_score`, `production_score_v2`, `athleticism_score_v2`, `consensus_rank_proxy_v2`, `nfl_com_grade_normalized`, `base_score_inputs_completeness`.

## Comparability

- Broadly comparable across positions: `experience_score`, `athleticism_score_v2`, `consensus_rank_proxy_v2`, `nfl_com_grade_normalized`, `base_score_inputs_completeness`.
- Position-aware only: `production_score_v2` and every field in `position_stats_v2`.
""".strip()


def main() -> None:
    nfl_pool = fetch_all_nfl_prospects()
    if len(nfl_pool) < 200:
        raise ValueError(f"Unable to build a 200-player NFL.com prospect pool. Found {len(nfl_pool)} players.")
    top_200 = nfl_pool[:200]

    enrichments: dict[str, PlayerEnrichment] = {}
    with ThreadPoolExecutor(max_workers=12) as executor:
        future_map = {executor.submit(enrich_player, prospect): prospect for prospect in top_200}
        for future in as_completed(future_map):
            prospect = future_map[future]
            try:
                enrichments[prospect.player_name] = future.result()
            except Exception:
                enrichments[prospect.player_name] = PlayerEnrichment(
                    class_year=None,
                    height_inches=None,
                    weight_lbs=None,
                    latest_season=None,
                    contribution_years=0,
                    games_played=None,
                    latest_stats={},
                    resolution=EspnResolution(
                        search_url=ESPN_SEARCH_URL.format(query=urllib.parse.quote(prospect.player_name)),
                        player_url=None,
                        stats_url=None,
                        gamelog_url=None,
                        matched_subtitle=None,
                        athlete_id=None,
                        query_used=prospect.player_name,
                    ),
                )

    players_rows: list[dict[str, object]] = []
    analytics_rows: list[dict[str, object]] = []
    stats_rows: list[dict[str, object]] = []
    manifest_rows: list[dict[str, object]] = []

    seen_ids: set[str] = set()
    for rank, prospect in enumerate(top_200, start=1):
        enrichment = enrichments[prospect.player_name]
        player_id = f"{slugify(prospect.player_name)}_{prospect.position.lower()}_{slugify(prospect.school)}"
        if player_id in seen_ids:
            raise ValueError(f"Duplicate player_id generated: {player_id}")
        seen_ids.add(player_id)

        player_class_year = prospect.class_year or enrichment.class_year
        nfl_grade_normalized = nfl_grade_to_normalized(prospect.nfl_com_grade)
        experience_score = compute_experience_score(player_class_year, enrichment.contribution_years, enrichment.games_played)
        athleticism_score = compute_athleticism_score(prospect.position, enrichment.height_inches, enrichment.weight_lbs)
        production_score = compute_production_score(prospect.position, enrichment.latest_stats, enrichment.games_played)
        consensus_proxy = rank_proxy(rank, len(top_200))
        completeness = completeness_score(
            [
                enrichment.games_played,
                enrichment.height_inches,
                enrichment.weight_lbs,
                experience_score,
                production_score,
                athleticism_score,
                consensus_proxy,
                nfl_grade_normalized,
            ]
        )

        source_name_primary = "ESPN College Football player stats"
        source_url_primary = enrichment.resolution.stats_url
        if source_url_primary is None and enrichment.resolution.player_url:
            source_name_primary = "ESPN College Football player page"
            source_url_primary = enrichment.resolution.player_url
        if source_url_primary is None:
            source_name_primary = "NFL.com Draft Tracker"
            source_url_primary = prospect.source_url_identity

        players_rows.append(
            {
                "player_id": player_id,
                "player_name": prospect.player_name,
                "position": prospect.position,
                "position_group": POSITION_GROUP_MAP[prospect.position],
                "school": prospect.school,
                "class_year": player_class_year,
                "draft_cycle": "2026",
                "nfl_com_grade": prospect.nfl_com_grade,
                "source_name_identity": "NFL.com Draft Tracker",
                "source_url_identity": prospect.source_url_identity,
            }
        )

        analytics_rows.append(
            {
                "player_id": player_id,
                "games_played": enrichment.games_played,
                "height_inches": enrichment.height_inches,
                "weight_lbs": enrichment.weight_lbs,
                "experience_score": experience_score,
                "production_score_v2": production_score,
                "athleticism_score_v2": athleticism_score,
                "consensus_rank_proxy_v2": consensus_proxy,
                "nfl_com_grade_normalized": nfl_grade_normalized,
                "base_score_inputs_completeness": completeness,
                "source_name_primary": source_name_primary,
                "source_url_primary": source_url_primary,
            }
        )

        stat_pairs = position_stats_fields(prospect.position, enrichment, player_class_year)
        stats_source_name = "ESPN College Football player stats"
        stats_source_url = enrichment.resolution.stats_url
        if stats_source_url is None and enrichment.resolution.player_url:
            stats_source_name = "ESPN College Football player page"
            stats_source_url = enrichment.resolution.player_url
        if stats_source_url is None:
            stats_source_name = "NFL.com Draft Tracker"
            stats_source_url = prospect.source_url_identity

        stats_rows.append(
            {
                "player_id": player_id,
                "position": prospect.position,
                "stat_1_name": stat_pairs[0][0],
                "stat_1_value": stat_pairs[0][1],
                "stat_2_name": stat_pairs[1][0],
                "stat_2_value": stat_pairs[1][1],
                "stat_3_name": stat_pairs[2][0],
                "stat_3_value": stat_pairs[2][1],
                "stat_4_name": stat_pairs[3][0],
                "stat_4_value": stat_pairs[3][1],
                "stat_5_name": stat_pairs[4][0],
                "stat_5_value": stat_pairs[4][1],
                "source_name_stats": stats_source_name,
                "source_url_stats": stats_source_url,
            }
        )

        manifest_rows.append(
            {
                "player_id": player_id,
                "source_type": "identity",
                "source_name": "NFL.com Draft Tracker",
                "source_url": prospect.source_url_identity,
                "notes": f"Identity anchor from NFL.com tracker; raw position={prospect.raw_position}; school={prospect.school}.",
            }
        )
        manifest_rows.append(
            {
                "player_id": player_id,
                "source_type": "ranking_context",
                "source_name": "NFL.com Draft Tracker",
                "source_url": prospect.source_url_identity,
                "notes": f"NFL.com tracker grade {prospect.nfl_com_grade}; selected into the top-200 pool using tracker grades.",
            }
        )
        if enrichment.resolution.player_url:
            manifest_rows.append(
                {
                    "player_id": player_id,
                    "source_type": "measurables",
                    "source_name": "ESPN College Football player page",
                    "source_url": enrichment.resolution.player_url,
                    "notes": "Player page used for public class label and HT/WT when available.",
                }
            )
        else:
            manifest_rows.append(
                {
                    "player_id": player_id,
                    "source_type": "measurables",
                    "source_name": "ESPN Search API",
                    "source_url": enrichment.resolution.search_url,
                    "notes": "Search attempted, but no high-confidence player page match was resolved.",
                }
            )
        if enrichment.resolution.stats_url:
            manifest_rows.append(
                {
                    "player_id": player_id,
                    "source_type": "stats",
                    "source_name": "ESPN College Football player stats",
                    "source_url": enrichment.resolution.stats_url,
                    "notes": f"Latest-season public stats page used for raw production extraction; latest_season={enrichment.latest_season}.",
                }
            )
        if enrichment.resolution.gamelog_url:
            manifest_rows.append(
                {
                    "player_id": player_id,
                    "source_type": "stats",
                    "source_name": "ESPN College Football game log",
                    "source_url": enrichment.resolution.gamelog_url,
                    "notes": "Game log used to count latest-season games played when visible on the public page.",
                }
            )

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    write_csv(
        OUTPUT_DIR / "players_v2.csv",
        players_rows,
        [
            "player_id",
            "player_name",
            "position",
            "position_group",
            "school",
            "class_year",
            "draft_cycle",
            "nfl_com_grade",
            "source_name_identity",
            "source_url_identity",
        ],
    )
    write_csv(
        OUTPUT_DIR / "analytics_inputs_v2.csv",
        analytics_rows,
        [
            "player_id",
            "games_played",
            "height_inches",
            "weight_lbs",
            "experience_score",
            "production_score_v2",
            "athleticism_score_v2",
            "consensus_rank_proxy_v2",
            "nfl_com_grade_normalized",
            "base_score_inputs_completeness",
            "source_name_primary",
            "source_url_primary",
        ],
    )
    write_csv(
        OUTPUT_DIR / "position_stats_v2.csv",
        stats_rows,
        [
            "player_id",
            "position",
            "stat_1_name",
            "stat_1_value",
            "stat_2_name",
            "stat_2_value",
            "stat_3_name",
            "stat_3_value",
            "stat_4_name",
            "stat_4_value",
            "stat_5_name",
            "stat_5_value",
            "source_name_stats",
            "source_url_stats",
        ],
    )
    write_markdown(OUTPUT_DIR / "data_dictionary_v2.md", build_data_dictionary())
    write_csv(
        OUTPUT_DIR / "source_manifest_v2.csv",
        manifest_rows,
        ["player_id", "source_type", "source_name", "source_url", "notes"],
    )

    validation = {
        "player_count": len(players_rows),
        "analytics_count": len(analytics_rows),
        "position_stats_count": len(stats_rows),
        "manifest_count": len(manifest_rows),
        "unique_player_ids": len({row["player_id"] for row in players_rows}),
        "positions": sorted({row["position"] for row in players_rows}),
        "missing_production_scores": sum(1 for row in analytics_rows if row["production_score_v2"] is None),
        "missing_athleticism_scores": sum(1 for row in analytics_rows if row["athleticism_score_v2"] is None),
        "missing_games_played": sum(1 for row in analytics_rows if row["games_played"] is None),
        "output_dir": str(OUTPUT_DIR),
    }
    (OUTPUT_DIR / "validation_summary.json").write_text(json.dumps(validation, indent=2), encoding="utf-8")
    print(json.dumps(validation, indent=2))


if __name__ == "__main__":
    main()
