"""The players registry: our own player ids.

data/tables/players.json — one row per player we track:
  player_id   our id ("p0001", ...), never reused
  name        display name (from the first source that listed them)
  birth_date
  status      grandfathered  — in the original 76-player ASA set
              auto           — on 2+ sources' Charlotte FC lists
              confirmed      — on 1 list, confirmed by hand (reconcile.py --confirm)
  added       date the player entered the registry

Source ids live in data/tables/player_source_ids.json (see source_ids.py).
"""
from __future__ import annotations

import json

import config

PATH = config.DATA_DIR / "tables" / "players.json"


def load() -> list[dict]:
    return json.loads(PATH.read_text(encoding="utf-8")) if PATH.exists() else []


def save(rows: list[dict]) -> None:
    PATH.parent.mkdir(parents=True, exist_ok=True)
    rows = sorted(rows, key=lambda r: r["player_id"])
    PATH.write_text(json.dumps(rows, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def next_id(rows: list[dict]) -> str:
    n = max((int(r["player_id"][1:]) for r in rows), default=0) + 1
    return f"p{n:04d}"


def add(rows: list[dict], name: str, birth_date: str | None, status: str, added: str) -> str:
    pid = next_id(rows)
    rows.append({"player_id": pid, "name": name, "birth_date": birth_date,
                 "status": status, "added": added})
    return pid
