"""Build ESPN's rows for the players staging table from data/raw/espn.json.

One row per matched player (ESPN profile fields, normalised):
  espn_id, asa_name, first_name, last_name, birth_date, age, height_cm, weight_kg,
  nationality, headshot_url, position, default_team, default_team_id,
  default_league, default_league_slug

- birth_date: date part only (ESPN sends a UTC timestamp).
- height/weight: ESPN's inches / lb converted to cm (whole) / kg (1 dp).
- nationality: full country name (shared COUNTRY_NAMES map with ASA).
- asa_name: the ASA player name this ESPN id was matched to (join key for now).

Writes data/tables/players_espn.json (sorted by name, byte-stable).
"""
from __future__ import annotations

import json

import config
from table_players_asa import TABLES_DIR, full_country


def height_cm(inches) -> int | None:
    return round(float(inches) * 2.54) if inches else None


def weight_kg(lb) -> float | None:
    return round(float(lb) * 0.45359237, 1) if lb else None


def build() -> list[dict]:
    raw = json.loads((config.RAW_DIR / "espn.json").read_text(encoding="utf-8"))
    rows = []
    for name, rec in raw.items():
        p = rec.get("profile")
        if not p:
            continue
        pos = p.get("position") or {}
        team = p.get("defaultTeam") or {}
        league = p.get("defaultLeague") or {}
        rows.append(
            {
                "espn_id": p.get("id"),
                "asa_name": name,
                "first_name": p.get("firstName"),
                "last_name": p.get("lastName"),
                "birth_date": (p.get("dateOfBirth") or "")[:10] or None,
                "age": p.get("age"),
                "height_cm": height_cm(p.get("height")),
                "weight_kg": weight_kg(p.get("weight")),
                "nationality": full_country(p.get("citizenship")),
                "headshot_url": p.get("headshot"),
                "position": pos.get("name"),
                "default_team": team.get("displayName"),
                "default_team_id": team.get("id"),
                "default_league": league.get("name"),
                "default_league_slug": league.get("slug"),
            }
        )
    return sorted(rows, key=lambda r: (r["asa_name"], r["espn_id"] or ""))


def main() -> None:
    rows = build()
    TABLES_DIR.mkdir(parents=True, exist_ok=True)
    path = TABLES_DIR / "players_espn.json"
    path.write_text(json.dumps(rows, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"  wrote {path.relative_to(config.ROOT)} ({len(rows)} players)")


if __name__ == "__main__":
    main()
