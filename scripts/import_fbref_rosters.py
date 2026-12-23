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
Only these fields are kept. FBref shows no full birth date; the year comes from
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


def main() -> None:
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    path = config.RAW_DIR / "fbref_rosters.json"
    seasons = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    for arg in sys.argv[1:]:
        try:
            season, rows = parse(Path(arg).read_text(encoding="utf-8"))
        except ValueError as exc:
            sys.exit(f"{arg}: {exc}. Nothing saved.")
        seasons[season] = rows
        print(f"  {season}: {len(rows)} players")
    path.write_text(json.dumps(dict(sorted(seasons.items())), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"  wrote {path.relative_to(config.ROOT)}")


if __name__ == "__main__":
    main()
