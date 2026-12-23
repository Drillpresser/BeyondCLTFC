"""The player_source_ids table: how each provider's player id maps to ours.

One row per (player_id, source):
  player_id         our id ("p0001", ...; see registry.py)
  source            "asa", "espn", "apifootball", "transfermarkt", "wikidata", "thesportsdb",
                    "fbref", ...
  source_player_id  that provider's id for the player
  match_method      how the link was made (see below)
  verified          True once a person has confirmed the match

match_method values:
  asa               ASA id of a grandfathered player (verified)
  match:name        linked by reconcile.py, name rule (matching.py)
  match:dob         linked by reconcile.py, unique birth-date fallback
  match:id          shares an id with the player's linked records, and the name
  confirmed         single-list player confirmed by hand
  roster:name       on the provider's CLTFC roster, exact normalised name
  roster:dob+name   on the roster, same birth date + a shared name token
  search:dob        provider search hit with an exact birth-date match
  search:dob+name   provider search hit, same birth date + matching name
  search:id+name    provider search hit, shared ids + matching name
  manual            set by hand

Fetchers never overwrite a verified row; if they find a different id for a
verified player they print a warning and keep the verified one.

File: data/tables/player_source_ids.json (sorted, byte-stable).
Saving also rebuilds player_ids.json, the one-row-per-player view.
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
    import table_player_ids  # it reads this module
    table_player_ids.write()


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
