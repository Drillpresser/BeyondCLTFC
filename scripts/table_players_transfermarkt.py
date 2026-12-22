"""Build Transfermarkt's rows for the players staging table from
data/raw/transfermarkt_squads.json.

One row per player on any Charlotte FC squad list:
  transfermarkt_id, name, birth_date, nationality, height_cm, foot, position,
  photo_url, joined_on, signed_from

- Each field comes from the newest squad list that has it.
- nationality: a list (dual nationals have several), full country names.
- joined_on / signed_from: the player's move to Charlotte FC.
- Keyed by transfermarkt_id only; data/tables/player_source_ids.json links it to
  our player_id.

Writes data/tables/players_transfermarkt.json (sorted by id, byte-stable).
"""
from __future__ import annotations

import json

import config
from table_players_asa import TABLES_DIR, full_country

# Transfermarkt spellings -> the names our other tables use.
COUNTRIES = {
    "Cote d'Ivoire": "Ivory Coast",
    "St. Vincent & Grenadinen": "Saint Vincent and the Grenadines",
}


def build() -> list[dict]:
    squads = json.loads((config.RAW_DIR / "transfermarkt_squads.json").read_text(encoding="utf-8"))
    merged: dict[str, dict] = {}
    for season in sorted(squads, key=int):
        for p in squads[season]:
            merged.setdefault(str(p["id"]), {}).update({k: v for k, v in p.items() if v})
    rows = [
        {
            "transfermarkt_id": pid,
            "name": p.get("name"),
            "birth_date": p.get("dateOfBirth"),
            "nationality": [COUNTRIES.get(c) or full_country(c) for c in p.get("nationality") or []],
            "height_cm": p.get("height"),
            "foot": p.get("foot"),
            "position": p.get("position"),
            "photo_url": p.get("imageUrl"),
            "joined_on": p.get("joinedOn"),
            "signed_from": p.get("signedFrom"),
        }
        for pid, p in merged.items()
    ]
    return sorted(rows, key=lambda r: int(r["transfermarkt_id"]))


def main() -> None:
    rows = build()
    TABLES_DIR.mkdir(parents=True, exist_ok=True)
    path = TABLES_DIR / "players_transfermarkt.json"
    path.write_text(json.dumps(rows, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"  wrote {path.relative_to(config.ROOT)} ({len(rows)} players)")


if __name__ == "__main__":
    main()
