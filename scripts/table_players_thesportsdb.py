"""Build TheSportsDB's rows for the players staging table from
data/raw/thesportsdb_players.json.

One row per player:
  thesportsdb_id, name, birth_date, nationality, position, height_cm, weight_kg,
  photo_url, espn_id, wikidata_id, apifootball_id, transfermarkt_id

- position: GK / DF / MF / FW (positions.py).
- height/weight: free text in mixed units ("6 ft 2 in", "1.74 m (5 ft 7 in)",
  "157 lbs"); a metric figure is used when there is one.
- *_id: the player's id on that site, as recorded by TheSportsDB.
- Keyed by thesportsdb_id only; data/tables/player_source_ids.json links it to
  our player_id.

Writes data/tables/players_thesportsdb.json (sorted by id, byte-stable).
"""
from __future__ import annotations

import json
import re

import config
from positions import position
from table_players_asa import TABLES_DIR, full_country


def height_cm(text: str | None) -> int | None:
    text = text or ""
    if m := re.search(r"(\d{3})\s*cm", text):
        return int(m[1])
    if m := re.search(r"(\d)[.,](\d\d?)\s*(?:m\b|$)", text):
        return round(float(f"{m[1]}.{m[2]}") * 100)
    if m := re.search(r"(\d)\s*(?:ft|')\s*(\d+)?", text):
        return round((int(m[1]) * 12 + int(m[2] or 0)) * 2.54)
    return None


def weight_kg(text: str | None) -> float | None:
    text = text or ""
    if m := re.search(r"(\d+(?:\.\d+)?)\s*kg", text):
        return round(float(m[1]), 1)
    if m := re.search(r"(\d+(?:\.\d+)?)\s*lb", text):
        return round(float(m[1]) * 0.45359237, 1)
    return None


def outside_id(value) -> str | None:
    return str(value) if value and str(value) != "0" else None


def build() -> list[dict]:
    raw = json.loads((config.RAW_DIR / "thesportsdb_players.json").read_text(encoding="utf-8"))
    rows = [
        {
            "thesportsdb_id": sid,
            "name": p.get("strPlayer"),
            "birth_date": p.get("dateBorn"),
            "nationality": full_country(p.get("strNationality")),
            "position": position(p.get("strPosition")),
            "height_cm": height_cm(p.get("strHeight")),
            "weight_kg": weight_kg(p.get("strWeight")),
            "photo_url": p.get("strCutout") or p.get("strThumb"),
            "espn_id": outside_id(p.get("idESPN")),
            "wikidata_id": outside_id(p.get("idWikidata")),
            "apifootball_id": outside_id(p.get("idAPIfootball")),
            "transfermarkt_id": outside_id(p.get("idTransferMkt")),
        }
        for sid, p in raw.items()
    ]
    return sorted(rows, key=lambda r: int(r["thesportsdb_id"]))


def main() -> None:
    rows = build()
    TABLES_DIR.mkdir(parents=True, exist_ok=True)
    path = TABLES_DIR / "players_thesportsdb.json"
    path.write_text(json.dumps(rows, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"  wrote {path.relative_to(config.ROOT)} ({len(rows)} players)")


if __name__ == "__main__":
    main()
