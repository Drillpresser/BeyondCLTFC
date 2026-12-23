"""Fetch our players' records from TheSportsDB (free API, roughly 10 requests a minute).

Finding a player: search every spelling our sources use for them, and accept a
footballer with a matching name (matching.py) AND the same birth date. The free
search returns one result per name, so namesakes can hide a player. A name match
with a different birth date is accepted if most of the record's ids for other
sites are the player's, and queued in player_review.json if the record is at
Charlotte FC.

Found players are linked in player_source_ids straight away and refreshed by id
from then on, saving after each one. TheSportsDB is not a Charlotte FC list in reconcile.py: the free
API only returns part of a squad.

Writes data/raw/thesportsdb_players.json: TheSportsDB id -> record.
"""
from __future__ import annotations

import json
import sys
from datetime import date

import config
import reconcile
import registry
import source_ids
from fetch_thesportsdb import polite_get
from matching import name_match, tokens

FNAME = "thesportsdb_players.json"
SOURCE = "thesportsdb"
# TheSportsDB's field for each source's id.
ID_FIELDS = {"espn": "idESPN", "wikidata": "idWikidata", "apifootball": "idAPIfootball",
             "transfermarkt": "idTransferMkt"}


def search(name: str) -> list[dict]:
    return polite_get("searchplayers.php", p=name).get("player") or []


def lookup(sid: str) -> dict | None:
    """Full record, without blanks and the long written biographies."""
    rows = polite_get("lookupplayer.php", id=sid).get("players") or []
    return {k: v for k, v in rows[0].items()
            if v not in (None, "") and not k.startswith("strDescription")} if rows else None


def same_ids(rec: dict, ids: dict) -> bool:
    """More of the record's ids agree with ours than not. (Records get one id
    wrong now and then, so a single match proves little.)"""
    agree = [rec[f] == v for f, v in ids.items() if rec.get(f) not in (None, "0")]
    return sum(agree) * 2 > len(agree)


def find(player: dict, rejected: set[str]) -> tuple[str | None, dict | None]:
    """("match" | "review" | None, record) for one of our players."""
    doubtful, seen = None, set()
    for name in [player["name"], *player["alt_names"]]:
        if tokens(name) in seen:
            continue
        seen.add(tokens(name))
        for h in search(name):
            who = {"name": h.get("strPlayer"), "birth_date": None}
            if h.get("strSport") != "Soccer" or h["idPlayer"] in rejected or not name_match(who, {**player, "birth_date": None}):
                continue
            if h.get("dateBorn") == player["birth_date"]:
                return "match", h
            full = doubtful or lookup(h["idPlayer"]) or {}
            if same_ids(full, player["ids"]):
                return "match", full
            if full.get("strTeam") == config.CLUB_NAME:
                doubtful = full
    return ("review", doubtful) if doubtful else (None, None)


def main() -> None:
    path = config.RAW_DIR / FNAME
    recs = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    ids = source_ids.load()
    linked = source_ids.index(ids, SOURCE)
    review = reconcile.load_review()
    names = reconcile.other_names(ids)
    ours = {r["player_id"]: {} for r in ids}
    for r in ids:
        if r["source"] in ID_FIELDS:
            ours[r["player_id"]][ID_FIELDS[r["source"]]] = r["source_player_id"]
    rejected = {r["source_player_id"] for r in review if r["source"] == SOURCE and r["decision"] == "reject"}
    queued = {r["source_player_id"] for r in review if r["source"] == SOURCE}

    def save() -> None:
        path.write_text(json.dumps(recs, indent=2, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")
        source_ids.save(ids)
        reconcile.save_review(review)

    failures = 0
    for p in registry.load():
        pid = p["player_id"]
        try:
            if pid in linked:
                sid = linked[pid]["source_player_id"]
            elif p.get("birth_date"):
                outcome, h = find({**p, "alt_names": names.get(pid, []), "ids": ours.get(pid, {})}, rejected)
                if outcome == "review" and h["idPlayer"] not in queued:
                    review.append({"source": SOURCE, "source_player_id": h["idPlayer"], "name": h["strPlayer"],
                                   "birth_date": h.get("dateBorn"), "seasons": [],
                                   "first_seen": date.today().isoformat(), "decision": None})
                    save()
                if outcome:
                    print(f"  {outcome:<7} {pid} {p['name']} <- {h['idPlayer']} {h['strPlayer']} b.{h.get('dateBorn')}")
                if outcome != "match":
                    continue
                sid = h["idPlayer"]
            else:
                continue
            rec = lookup(sid)
            if rec:
                recs[sid] = rec
                source_ids.upsert(ids, pid, SOURCE, sid,
                                  "search:dob+name" if rec.get("dateBorn") == p.get("birth_date") else "search:id+name")
                save()
            failures = 0
        except Exception as exc:  # noqa: BLE001 - one bad reply shouldn't lose the rest
            print(f"  error for {p['name']}: {exc}")
            failures += 1
            if failures == 3:
                print("  three failures in a row; stopping")
                break

    save()
    print(f"  wrote {FNAME}: {len(recs)} players")
    if failures == 3:
        sys.exit(1)


if __name__ == "__main__":
    main()
