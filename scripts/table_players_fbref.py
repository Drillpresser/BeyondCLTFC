"""Build FBref's rows for the players staging table from
data/raw/fbref_rosters.json (saved pages; see import_fbref_rosters.py).

One row per player on any Charlotte FC roster page:
  fbref_id, name, position, birth_year, nationality

- position: GK / DF / MF / FW (positions.py).
- Each field comes from the newest season that has it.
- FBref gives a birth year only, and none for some players (null).
- Keyed by fbref_id only; data/tables/player_source_ids.json links it to our
  player_id.

Writes data/tables/players_fbref.json (sorted by id, byte-stable).
"""
from __future__ import annotations

import json

import config
from positions import position
from table_players_asa import TABLES_DIR, full_country

# FBref spellings -> the names our other tables use.
COUNTRIES = {"Côte d'Ivoire": "Ivory Coast"}


def build() -> list[dict]:
    seasons = json.loads((config.RAW_DIR / "fbref_rosters.json").read_text(encoding="utf-8"))
    merged: dict[str, dict] = {}
    for season in sorted(seasons):
        for p in seasons[season]:
            merged.setdefault(p["id"], {}).update({k: v for k, v in p.items() if v})
    return [
        {
            "fbref_id": pid,
            "name": p.get("name"),
            "position": position(p.get("position")),
            "birth_year": p.get("birth_year"),
            "nationality": COUNTRIES.get(p.get("nationality")) or full_country(p.get("nationality")),
        }
        for pid, p in sorted(merged.items())
    ]


def main() -> None:
    rows = build()
    TABLES_DIR.mkdir(parents=True, exist_ok=True)
    path = TABLES_DIR / "players_fbref.json"
    path.write_text(json.dumps(rows, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"  wrote {path.relative_to(config.ROOT)} ({len(rows)} players)")


if __name__ == "__main__":
    main()
