"""Build Wikipedia's rows for the `players` table from data/raw/wikipedia_list.json
(the "List of Charlotte FC players" article).

One row per listed player:
  wiki_title, name, position, country

- wiki_title: the player's article title (used to reach their page for stats).
- position: GK / DF / MF / FW (positions.py).
- country: full country name (the article's flag; "USA" -> "United States").

Writes data/tables/players_wikipedia.json (sorted by name, byte-stable).
"""
from __future__ import annotations

import json

import config
from positions import position
from table_players_asa import TABLES_DIR, full_country


def build() -> list[dict]:
    raw = json.loads((config.RAW_DIR / "wikipedia_list.json").read_text(encoding="utf-8"))
    rows = {
        r["wiki_title"]: {
            "wiki_title": r["wiki_title"],
            "name": r["name"],
            "position": position(r.get("position")),
            "country": full_country(r.get("country")),
        }
        for r in raw
    }
    return sorted(rows.values(), key=lambda x: (x["name"], x["wiki_title"]))


def main() -> None:
    rows = build()
    TABLES_DIR.mkdir(parents=True, exist_ok=True)
    path = TABLES_DIR / "players_wikipedia.json"
    path.write_text(json.dumps(rows, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"  wrote {path.relative_to(config.ROOT)} ({len(rows)} players)")


if __name__ == "__main__":
    main()
