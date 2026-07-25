#!/usr/bin/env python3
"""Generate recent-season player stats for the frontend from ESPN public data."""

from __future__ import annotations

import argparse
import json
import ssl
import time
import urllib.parse
import urllib.error
import urllib.request
from pathlib import Path


USER_AGENT = "Mozilla/5.0 (compatible; BOSSONPlayerStatsFetcher/1.0)"
SSL_CONTEXT = ssl._create_unverified_context()
STATS_URL = "https://site.web.api.espn.com/apis/common/v3/sports/football/college-football/athletes/{espn_id}/stats"

POSITION_LABELS = {
    "QB": [
        ("passingYards", "Pass Yards"),
        ("passingTouchdowns", "Pass TD"),
        ("completionPct", "Comp %"),
        ("interceptions", "INT"),
    ],
    "RB": [
        ("rushingYards", "Rush Yards"),
        ("rushingTouchdowns", "Rush TD"),
        ("yardsPerRushAttempt", "YPC"),
        ("receptions", "Receptions"),
    ],
    "WR": [
        ("receivingYards", "Rec Yards"),
        ("receivingTouchdowns", "Rec TD"),
        ("receptions", "Receptions"),
        ("yardsPerReception", "YPR"),
    ],
    "TE": [
        ("receivingYards", "Rec Yards"),
        ("receivingTouchdowns", "Rec TD"),
        ("receptions", "Receptions"),
        ("yardsPerReception", "YPR"),
    ],
    "EDGE": [
        ("totalTackles", "Tackles"),
        ("sacks", "Sacks"),
        ("fumblesForced", "FF"),
        ("passesDefended", "PD"),
    ],
    "DT": [
        ("totalTackles", "Tackles"),
        ("sacks", "Sacks"),
        ("fumblesForced", "FF"),
        ("passesDefended", "PD"),
    ],
    "LB": [
        ("totalTackles", "Tackles"),
        ("soloTackles", "Solo"),
        ("sacks", "Sacks"),
        ("interceptions", "INT"),
    ],
    "CB": [
        ("totalTackles", "Tackles"),
        ("passesDefended", "PD"),
        ("interceptions", "INT"),
        ("interceptionYards", "INT Yds"),
    ],
    "S": [
        ("totalTackles", "Tackles"),
        ("passesDefended", "PD"),
        ("interceptions", "INT"),
        ("interceptionYards", "INT Yds"),
    ],
    "OT": [
        ("totalTackles", "Tackles"),
        ("fumbleRecoveries", "FR"),
        ("fumblesForced", "FF"),
        ("yardsPerPassAttempt", "YPA"),
    ],
}


def http_get_json(url: str) -> dict:
    request = urllib.request.Request(
        url,
        headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=20, context=SSL_CONTEXT) as response:
        return json.loads(response.read().decode("utf-8"))


def load_json_assignment(path: Path, variable_name: str) -> dict:
    text = path.read_text(encoding="utf-8")
    prefix = f"window.{variable_name} ="
    payload = text.split(prefix, 1)[1].rsplit(";", 1)[0].strip()
    return json.loads(payload)


def format_stat_value(name: str, value: str) -> str:
    if value in ("", None):
        return "--"
    if name.endswith("Pct"):
        return f"{value}%"
    return value


def latest_season_rows(payload: dict) -> tuple[str | None, str | None, dict[str, str]]:
    latest_year = None
    latest_team = None
    stat_map: dict[str, str] = {}

    for category in payload.get("categories", []):
        names = category.get("names", [])
        for row in category.get("statistics", []):
            season = row.get("season", {})
            year = int(season.get("year", 0) or 0)
            if latest_year is None or year > latest_year:
                latest_year = year
                latest_team = row.get("teamSlug")
                stat_map = {}
            if year != latest_year:
                continue
            stats = row.get("stats", [])
            for index, stat_name in enumerate(names):
                if index < len(stats) and stat_name not in stat_map:
                    stat_map[stat_name] = stats[index]
    return (str(latest_year) if latest_year else None, latest_team, stat_map)


def build_tiles(position: str, stat_map: dict[str, str]) -> list[dict[str, str]]:
    desired = POSITION_LABELS.get(position, POSITION_LABELS["OT"])
    tiles = []
    for stat_name, label in desired:
        tiles.append(
            {
                "label": label,
                "value": format_stat_value(stat_name, stat_map.get(stat_name, "--")),
            }
        )
    return tiles


def team_display(payload: dict, team_slug: str | None) -> str:
    if not team_slug:
        return ""
    team = payload.get("teams", {}).get(team_slug, {})
    return team.get("displayName") or team.get("shortDisplayName") or ""


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--images", default="frontend/data/player-images.js")
    parser.add_argument("--draft-data", default="frontend/data/draft-data.js")
    parser.add_argument("--output", default="frontend/data/player-stats.js")
    parser.add_argument("--delay", type=float, default=0.15)
    args = parser.parse_args()

    root = Path.cwd()
    image_manifest = load_json_assignment(root / args.images, "PLAYER_IMAGES")
    draft_text = (root / args.draft_data).read_text(encoding="utf-8")
    board = {}
    for line in draft_text.splitlines():
        if line.strip().startswith("["):
            # [rank,"name","pos","school",...]
            parts = line.strip().rstrip(",")
            try:
                rank, name, pos, school, *_ = json.loads(parts)
            except Exception:
                continue
            board[name] = {"rank": rank, "pos": pos, "school": school}

    output: dict[str, dict] = {}
    for name, image_data in image_manifest.items():
        espn_id = image_data.get("espnId")
        position = board.get(name, {}).get("pos", "")
        school = board.get(name, {}).get("school", "")
        if not espn_id:
            output[name] = {
                "status": "missing_espn_id",
                "season": None,
                "team": school,
                "tiles": [],
            }
            continue

        try:
            payload = http_get_json(STATS_URL.format(espn_id=urllib.parse.quote(str(espn_id))))
        except urllib.error.HTTPError:
            output[name] = {
                "status": "no_stats_endpoint",
                "season": None,
                "team": school,
                "tiles": build_tiles(position, {}),
            }
            time.sleep(args.delay)
            continue
        season, team_slug, stat_map = latest_season_rows(payload)
        output[name] = {
            "status": "ok" if season else "no_stats",
            "season": season,
            "team": team_display(payload, team_slug) or school,
            "tiles": build_tiles(position, stat_map),
        }
        time.sleep(args.delay)

    content = (
        "// Auto-generated by scripts/fetch_player_stats.py\n"
        + "window.PLAYER_STATS = "
        + json.dumps(output, indent=2, sort_keys=True)
        + ";\n"
    )
    (root / args.output).write_text(content, encoding="utf-8")
    print(json.dumps({"players": len(output), "output": str(root / args.output)}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
