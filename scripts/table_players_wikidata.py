"""Build Wikidata's rows for the players staging table from data/raw/wikidata_players.json.

One row per player:
  wikidata_id, name, birth_date, nationality, position, height_cm, photo_url,
  transfermarkt_id, fbref_id, mls_id, sofascore_id, espn_id

- birth_date: if Wikidata has several, the one that matches a player of ours.
- nationality: Wikidata's "country for sport" (e.g. England, Scotland); the few
  players with two get both, comma-separated.
- position: capitalised; the few players with two get both, comma-separated.
- *_id: the player's id on that site, as recorded by Wikidata.
- Keyed by wikidata_id only; data/tables/player_source_ids.json links it to our
  player_id.

Writes data/tables/players_wikidata.json (sorted by id, byte-stable).
"""
from __future__ import annotations

import json

import config
import registry
from table_players_asa import TABLES_DIR, full_country

ID_FIELDS = ("transfermarkt_id", "fbref_id", "mls_id", "sofascore_id", "espn_id")


def build() -> list[dict]:
    raw = json.loads((config.RAW_DIR / "wikidata_players.json").read_text(encoding="utf-8"))
    known = {p.get("birth_date") for p in registry.load()}
    rows = []
    for qid, r in raw.items():
        def first(field):
            return (r.get(field) or [None])[0]

        height, photo = first("height_m"), first("photo_url")
        rows.append(
            {
                "wikidata_id": qid,
                "name": r["name"],
                "birth_date": next((d for d in r.get("birth_date") or [] if d in known), first("birth_date")),
                "nationality": ", ".join(full_country(c) for c in r.get("nationality") or []) or None,
                "position": ", ".join(p.capitalize() for p in r.get("position") or []) or None,
                "height_cm": round(float(height) * 100) if height else None,
                "photo_url": photo.replace("http://", "https://", 1) if photo else None,
                **{f: first(f) for f in ID_FIELDS},
            }
        )
    return sorted(rows, key=lambda x: int(x["wikidata_id"][1:]))


def main() -> None:
    rows = build()
    TABLES_DIR.mkdir(parents=True, exist_ok=True)
    path = TABLES_DIR / "players_wikidata.json"
    path.write_text(json.dumps(rows, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"  wrote {path.relative_to(config.ROOT)} ({len(rows)} players)")


if __name__ == "__main__":
    main()
