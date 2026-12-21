"""Build API-FOOTBALL's rows for the players staging table from data/raw/apifootball.json.

One row per player with a stored profile:
  apifootball_id, first_name, last_name, birth_date, birth_country, nationality,
  height_cm, weight_kg, position, photo_url

- height/weight: API-FOOTBALL sends text ("175 cm", "66 kg"); parsed to numbers.
- birth_country / nationality: full country names (shared COUNTRY_NAMES map).
- Keyed by apifootball_id only; data/tables/player_source_ids.json links it to
  our player_id.

Writes data/tables/players_apifootball.json (sorted by id, byte-stable).
"""
from __future__ import annotations

import json
import re

import config
from table_players_asa import TABLES_DIR, full_country


def number(text, cast):
    m = re.search(r"\d+(?:\.\d+)?", str(text or ""))
    return cast(float(m.group())) if m else None


def build() -> list[dict]:
    raw = json.loads((config.RAW_DIR / "apifootball.json").read_text(encoding="utf-8"))
    rows = []
    for rec in raw.values():
        p = rec.get("profile")
        if not p:
            continue
        birth = p.get("birth") or {}
        rows.append(
            {
                "apifootball_id": str(p.get("id") or rec.get("id")),
                "first_name": p.get("firstname"),
                "last_name": p.get("lastname"),
                "birth_date": birth.get("date"),
                "birth_country": full_country(birth.get("country")),
                "nationality": full_country(p.get("nationality")),
                "height_cm": number(p.get("height"), round),
                "weight_kg": number(p.get("weight"), lambda v: round(v, 1)),
                "position": p.get("position"),
                "photo_url": p.get("photo"),
            }
        )
    return sorted(rows, key=lambda r: int(r["apifootball_id"]))


def main() -> None:
    rows = build()
    TABLES_DIR.mkdir(parents=True, exist_ok=True)
    path = TABLES_DIR / "players_apifootball.json"
    path.write_text(json.dumps(rows, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"  wrote {path.relative_to(config.ROOT)} ({len(rows)} players)")


if __name__ == "__main__":
    main()
