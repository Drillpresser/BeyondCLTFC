"""Build ASA's rows for the `players` table from data/raw/asa_players.json.

One row per ASA player:
  asa_id, name, birth_date, nationality, broad_position, height_cm, weight_kg

- broad_position: GK / DF / MF / FW (positions.py).
- nationality: full country name (ASA abbreviates a few, e.g. "USA").
- height/weight: converted from ASA's ft+in / lb to cm (whole) / kg (1 dp).

Writes data/tables/players_asa.json (sorted by name, byte-stable).
"""
from __future__ import annotations

import json
import re

import config
from positions import position

# ASA short forms -> full country names. Anything else that looks like a code
# (all caps, <= 3 letters) fails loudly so a new abbreviation never slips through.
COUNTRY_NAMES = {
    "USA": "United States",
    "UK": "United Kingdom",
}

TABLES_DIR = config.DATA_DIR / "tables"


def full_country(value: str | None) -> str | None:
    if not value:
        return None
    if value in COUNTRY_NAMES:
        return COUNTRY_NAMES[value]
    if re.fullmatch(r"[A-Z]{2,3}", value):
        raise ValueError(f"Unmapped country code from ASA: {value!r} — add it to COUNTRY_NAMES")
    return value


def height_cm(ft, inch) -> int | None:
    if not ft:
        return None
    return round((float(ft) * 12 + float(inch or 0)) * 2.54)


def weight_kg(lb) -> float | None:
    if not lb:
        return None
    return round(float(lb) * 0.45359237, 1)


def build() -> list[dict]:
    raw = json.loads((config.RAW_DIR / "asa_players.json").read_text(encoding="utf-8"))
    rows = {}
    for r in raw:
        pid = str(r["player_id"])
        rows[pid] = {
            "asa_id": pid,
            "name": r.get("player_name"),
            "birth_date": r.get("birth_date"),
            "nationality": full_country(r.get("nationality")),
            "broad_position": position(r.get("primary_broad_position")),
            "height_cm": height_cm(r.get("height_ft"), r.get("height_in")),
            "weight_kg": weight_kg(r.get("weight_lb")),
        }
    return sorted(rows.values(), key=lambda x: (x["name"] or "", x["asa_id"]))


def main() -> None:
    rows = build()
    TABLES_DIR.mkdir(parents=True, exist_ok=True)
    path = TABLES_DIR / "players_asa.json"
    path.write_text(json.dumps(rows, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"  wrote {path.relative_to(config.ROOT)} ({len(rows)} players)")


if __name__ == "__main__":
    main()
