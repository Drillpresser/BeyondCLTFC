"""Import FBref's Charlotte FC roster pages, saved by hand from a browser.

FBref blocks automated reads (GitHub and the home server both get 403s), so this
makes no requests. When the roster changes, open
  https://fbref.com/en/squads/eb57545a/<season>/roster/Charlotte-FC-Roster-Details
save it ("Webpage, HTML only") and run:

  python import_fbref_rosters.py page.html [more.html ...]
  python reconcile.py
  python table_players_fbref.py

Each page replaces its own season in data/raw/fbref_rosters.json:
  season -> [{id, name, position, birth_year, nationality}]
and data/raw/fbref_stats.json (player id -> club season rows, from the page's
summary tables) for table_player_seasons_fbref.py. FBref shows no full birth date; the year comes from
the birthplace flag. nationality is whichever of Nationality / National Team /
Youth National Team the page shows.
"""
from __future__ import annotations

import html
import json
import re
import sys
from pathlib import Path

import config
from season_table import split_season

FBREF_CLUB_ID = "eb57545a"
NATION_LABELS = ("Nationality", "National Team", "Youth National Team")


def text(fragment: str) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", "", fragment)).split())


def parse(page: str) -> tuple[str, list[dict]]:
    """(season, players) from one roster page. ValueError if it isn't one."""
    m = re.search(r'rel="canonical" href="[^"]*/squads/(\w+)/(\d{4})/roster/', page)
    if not m or m[1] != FBREF_CLUB_ID:
        raise ValueError("not a Charlotte FC roster page from FBref")
    rows = []
    for b in re.split(r'<h2><a href="[^"]*/en/players/(?=\w{8}/)', page)[1:]:
        info = re.search(r'class="roster-player-info">(.*?)</div>', b, re.S)
        if not info:
            continue
        fields = {k.strip(": "): v for k, v in
                  re.findall(r"<strong>(.*?)</strong>(.*?)(?=<strong>|</p>)", info[1], re.S)}
        nation = next((fields[k] for k in NATION_LABELS if k in fields), "")
        country = re.search(r"<a [^>]*>(.*?)</a>", nation, re.S)
        year = re.search(r"/flags/[\w-]+?-(\d{4})\.svg", fields.get("Born", ""))
        rows.append({
            "id": b[:8],
            "name": text(re.match(r"[^>]*>(.*?)</a>", b, re.S)[1]),
            "position": text(fields.get("Position", "")).strip(":▪ ") or None,
            "birth_year": int(year[1]) if year else None,
            "nationality": text(country[1]) if country else None,
        })
    if not rows:
        raise ValueError("no players found on the page")
    return m[2], rows


# FBref column prefix -> competition; the league's name comes from comp_level.
SCOPES = {"dom_lg": None, "dom_cup": "Domestic cups", "intl_cup": "International cups"}
STAT_COLUMNS = {"games": "apps", "minutes": "minutes", "goals": "goals", "assists": "assists",
                "gk_goals_against": "goals_conceded", "gk_clean_sheets": "clean_sheets"}


def parse_stats(page: str) -> dict[str, list[dict]]:
    """player id -> one row per season, club and competition from the summary tables."""
    out = {}
    for pid, table in re.findall(
            r'<table[^>]*id="stats_(?:player|keeper)_summary_(\w{8})".*?<tbody>(.*?)</tbody>', page, re.S):
        for tr in table.split("</tr>"):
            c = {k: text(v) for k, v in
                 re.findall(r'<t[hd][^>]*data-stat="(\w+)"[^>]*>(.*?)</t[hd]>', tr, re.S)}
            season = split_season(c.get("year_id", ""))
            if not season:
                continue
            for scope, competition in SCOPES.items():
                values = {ours: int(c[f"{scope}_{col}"].replace(",", ""))
                          for col, ours in STAT_COLUMNS.items() if c.get(f"{scope}_{col}")}
                if values:
                    out.setdefault(pid, []).append({
                        "season": season, "team": c["team"],
                        "competition": competition or re.sub(r"^\d\.\s*", "", c["comp_level"]),
                        **values})
    return out


def merge_stats(old: dict, new: dict) -> dict:
    """Newer pages replace a player's row for the same season, club and competition."""
    for pid, rows in new.items():
        merged = {(r["season"], r["team"], r["competition"]): r for r in [*old.get(pid, []), *rows]}
        old[pid] = [merged[k] for k in sorted(merged)]
    return dict(sorted(old.items()))


def main() -> None:
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    path = config.RAW_DIR / "fbref_rosters.json"
    seasons = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    stats_path = config.RAW_DIR / "fbref_stats.json"
    stats = json.loads(stats_path.read_text(encoding="utf-8")) if stats_path.exists() else {}
    for arg in sys.argv[1:]:
        try:
            page = Path(arg).read_text(encoding="utf-8")
            season, rows = parse(page)
        except ValueError as exc:
            sys.exit(f"{arg}: {exc}. Nothing saved.")
        seasons[season] = rows
        stats = merge_stats(stats, parse_stats(page))
        print(f"  {season}: {len(rows)} players")
    path.write_text(json.dumps(dict(sorted(seasons.items())), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    stats_path.write_text(json.dumps(stats, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"  wrote {path.relative_to(config.ROOT)} and {stats_path.name}")


if __name__ == "__main__":
    main()
