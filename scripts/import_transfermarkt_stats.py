"""Import Transfermarkt "All Stats" player pages, saved by hand from a browser.

Transfermarkt blocks automated reads, so this makes no requests. For each player
open Stats -> All seasons (compact view) and save the page, then run:

  python import_transfermarkt_stats.py "folder of saved pages" [output.json]
  python table_player_seasons_transfermarkt.py

Writes data/raw/transfermarkt_stats.json: transfermarkt id -> rows of
{season, competition, club, <stats>}. Standard library only, so it runs on any
machine that has the pages.
"""
from __future__ import annotations

import html
import json
import re
import sys
from pathlib import Path

COLUMNS = {
    "Appearances": "apps", "Goals": "goals", "Assists": "assists",
    "Yellow cards": "yellow_cards", "Second yellow cards": "second_yellow_cards",
    "Red cards": "red_cards", "Minutes played": "minutes",
    "Goals conceded": "goals_conceded", "Clean sheets": "clean_sheets",
}


def text(fragment: str) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", fragment)).split())


def season_label(label: str) -> str:
    """"2024" stays; "24/25" -> "2024-25"."""
    m = re.fullmatch(r"(\d\d)/(\d\d)", label)
    if not m:
        return label
    return f"{'19' if int(m[1]) > 50 else '20'}{m[1]}-{m[2]}"


def number(value: str) -> int | None:
    digits = re.sub(r"\D", "", value)
    return int(digits) if digits else None


def parse(page: str) -> tuple[str, list[dict]]:
    """(player id, rows) from one saved page. ValueError if it can't be read whole."""
    page = re.sub(r"<(script|style)\b.*?</\1>|<!--.*?-->", "", page, flags=re.S)
    pid = re.search(r'rel="canonical" href="[^"]*/leistungsdatendetails/spieler/(\d+)', page)
    table = re.search(r'role="table"[^>]*aria-rowcount="(\d+)"', page)
    if not pid or not table:
        raise ValueError("not a saved Transfermarkt stats page")
    head, *chunks = re.split(r'<div\b[^>]*\brole="row"', page[table.end():])
    titles = re.findall(r'<img\b[^>]*\btitle="([^"]+)"', head)
    unknown = [t for t in titles if t not in COLUMNS]
    if unknown:
        raise ValueError(f"unknown columns {unknown}")
    rows = []
    for chunk in chunks:
        cells = [text(c) for c in re.findall(
            r'<(?:div|a)\b[^>]*class="tm-grid__cell[^"]*"[^>]*>(.*?)</(?:div|a)>', chunk, re.S)]
        club = re.search(r'class="grid__cell[^"]*".*?title="([^"]+)"', chunk, re.S)
        if len(cells) < len(titles) + 2 or not club:
            continue
        stats = {COLUMNS[t]: number(v) for t, v in zip(titles, cells[2:])}
        rows.append({"season": season_label(cells[0]), "competition": cells[1],
                     "club": html.unescape(club[1]),
                     **{k: v for k, v in stats.items() if v is not None}})
    if len(rows) != int(table[1]):
        raise ValueError(f"read {len(rows)} of {table[1]} rows")
    return pid[1], rows


def main() -> None:
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    out_path = Path(sys.argv[2]) if len(sys.argv) > 2 else \
        Path(__file__).resolve().parent.parent / "data" / "raw" / "transfermarkt_stats.json"
    players = json.loads(out_path.read_text(encoding="utf-8")) if out_path.exists() else {}
    failed = []
    for page in sorted(Path(sys.argv[1]).glob("*.html")):
        try:
            pid, rows = parse(page.read_text(encoding="utf-8", errors="replace"))
        except ValueError as exc:
            failed.append(f"{page.name}: {exc}")
            continue
        players[pid] = rows
    with open(out_path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(dict(sorted(players.items(), key=lambda kv: int(kv[0]))), f,
                  ensure_ascii=False, separators=(",", ":"))
        f.write("\n")
    print(f"{len(players)} players, {sum(map(len, players.values()))} rows")
    for line in failed:
        print("FAILED", ascii(line))


if __name__ == "__main__":
    main()
