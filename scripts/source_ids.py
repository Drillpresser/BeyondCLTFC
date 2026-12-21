"""The player_source_ids table: how each provider's player id maps to ours.

One row per (player_id, source):
  player_id         our id (ASA player_id — ASA is the player spine)
  source            "asa", "espn", ...
  source_player_id  that provider's id for the player
  match_method      how the link was made (see below)
  verified          True once a person has confirmed the match

match_method values:
  asa               the spine itself (always verified)
  roster:name       on the provider's CLTFC roster, exact normalised name
  roster:dob+name   on the roster, same birth date + a shared name token
  search:dob        provider search hit with an exact birth-date match
  manual            set by hand

Fetchers never overwrite a verified row; if they find a different id for a
verified player they print a warning and keep the verified one.

File: data/tables/player_source_ids.json (sorted, byte-stable).
"""
from __future__ import annotations

import json

import config

PATH = config.DATA_DIR / "tables" / "player_source_ids.json"


def load() -> list[dict]:
    return json.loads(PATH.read_text(encoding="utf-8")) if PATH.exists() else []


def save(rows: list[dict]) -> None:
    PATH.parent.mkdir(parents=True, exist_ok=True)
    rows = sorted(rows, key=lambda r: (r["player_id"], r["source"]))
    PATH.write_text(json.dumps(rows, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def index(rows: list[dict], source: str) -> dict[str, dict]:
    """player_id -> row, for one source."""
    return {r["player_id"]: r for r in rows if r["source"] == source}


def upsert(rows: list[dict], player_id: str, source: str, source_player_id: str | None,
           match_method: str | None) -> None:
    """Add or update a mapping in place. Verified rows are never changed."""
    for r in rows:
        if r["player_id"] == player_id and r["source"] == source:
            if r.get("verified"):
                if source_player_id and str(source_player_id) != r["source_player_id"]:
                    print(f"    ! {source} id {source_player_id} for {player_id} differs from "
                          f"verified {r['source_player_id']}; keeping verified")
                return
            if not source_player_id:
                rows.remove(r)
                return
            if str(source_player_id) != r["source_player_id"]:
                r["verified"] = False
            r["source_player_id"] = str(source_player_id)
            r["match_method"] = match_method
            return
    if source_player_id:
        rows.append({
            "player_id": player_id,
            "source": source,
            "source_player_id": str(source_player_id),
            "match_method": match_method,
            "verified": False,
        })


def seed_asa(rows: list[dict]) -> None:
    """ASA is the spine: one verified self-mapping per ASA player."""
    asa = json.loads((config.RAW_DIR / "asa_players.json").read_text(encoding="utf-8"))
    have = index(rows, "asa")
    for r in asa:
        pid = str(r["player_id"])
        if pid not in have:
            rows.append({"player_id": pid, "source": "asa", "source_player_id": pid,
                         "match_method": "asa", "verified": True})
