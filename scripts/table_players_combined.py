"""Build data/tables/players_combined.json: one row per player, best value per field.

  player_id, name, birth_date, nationality, position, height_cm, weight_kg, photo_url

- name: ours (data/tables/players.json).
- birth_date, nationality, position: what most sources say. On a tie, birth_date
  uses ours and nationality uses Wikidata's country for sport; otherwise the
  field stays blank and is printed.
- height_cm, weight_kg: the middle value (median).
- photo_url: the first source in PHOTO_ORDER that has one.

Fill-only: these facts don't change, so a value that is set is never touched.
Each run adds new players and fills blanks. To correct a value, edit the file;
to recompute one, set it to null and run this again.
"""
from __future__ import annotations

import json
from collections import Counter
from statistics import median

import registry
from table_players_asa import TABLES_DIR

# source -> the player_ids.json column (and, bar Wikipedia, the source table's key)
SOURCES = {s: f"{s}_id" for s in ("asa", "espn", "apifootball", "transfermarkt", "wikidata", "thesportsdb", "fbref")}
SOURCES["wikipedia"] = "wikipedia_title"
OTHER_NAMES = {"nationality": "country", "position": "broad_position", "photo_url": "headshot_url"}
PHOTO_ORDER = ("transfermarkt", "thesportsdb", "apifootball", "espn", "wikidata")
FIELDS = ("birth_date", "nationality", "position", "height_cm", "weight_kg", "photo_url")


def load(name: str) -> list[dict]:
    path = TABLES_DIR / f"{name}.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else []


def countries(value: str | list[str]) -> list[str]:
    return value if isinstance(value, list) else value.split(", ")


def majority(votes: list[str], tiebreak: list[str]) -> str | None:
    top = Counter(votes).most_common()
    best = [v for v, n in top if n == top[0][1]]
    if len(best) > 1:
        best = [v for v in tiebreak if v in best]
    return best[0] if len(best) == 1 else None


def middle(values: list[float], digits: int) -> float | int:
    value = int(median(values) * 10 ** digits + 0.5) / 10 ** digits
    return value if digits else int(value)


def pick(field: str, values: dict, player: dict):
    """The combined value for one field, from source -> value."""
    if field == "photo_url":
        return next((values[s] for s in PHOTO_ORDER if s in values), None)
    if field in ("height_cm", "weight_kg"):
        return middle(list(values.values()), 1 if field == "weight_kg" else 0)
    if field == "nationality":
        return majority([c for v in values.values() for c in countries(v)], countries(values.get("wikidata") or []))
    return majority(list(values.values()), [player["birth_date"]] if field == "birth_date" else [])


def main() -> None:
    tables = {s: {r.get(col) or r.get("wiki_title"): r for r in load(f"players_{s}")} for s, col in SOURCES.items()}
    ids = {r["player_id"]: r for r in load("player_ids")}
    current = {r["player_id"]: r for r in load("players_combined")}
    rows, added, filled = [], 0, []
    for p in registry.load():
        pid = p["player_id"]
        old = current.get(pid)
        row = old or {"player_id": pid, "name": p["name"], **dict.fromkeys(FIELDS)}
        records = {s: tables[s].get(ids.get(pid, {}).get(col), {}) for s, col in SOURCES.items()}
        for f in FIELDS:
            if row.get(f) is not None:
                continue
            values = {s: v for s, r in records.items() if (v := r.get(f) or r.get(OTHER_NAMES.get(f)))}
            if not values:
                continue
            row[f] = pick(f, values, p)
            if row[f] is None:
                print(f"  tie {pid} {p['name']} {f}: {values}")
            elif old:
                filled.append(f"{pid} {p['name']} {f} = {row[f]}")
        added += not old
        rows.append(row)
    path = TABLES_DIR / "players_combined.json"
    path.write_text(json.dumps(rows, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    for line in filled:
        print(f"  filled {line}")
    print(f"  wrote {path.name} ({len(rows)} players, {added} new, {len(filled)} blanks filled)")


if __name__ == "__main__":
    main()
