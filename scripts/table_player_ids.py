"""Build data/tables/player_ids.json: every id we have for each player.

One row per player in data/tables/players.json:
  player_id, name, asa_id, espn_id, apifootball_id, transfermarkt_id,
  wikidata_id, thesportsdb_id, fbref_id, wikipedia_title, mls_id, sofascore_id

An id appears only once the player has been matched on that source (a row in
player_source_ids.json); otherwise it is null. The last three come from the
player's matched Wikidata record, and so does fbref_id for a player who is not on
FBref's saved roster pages. Generated: to change an id, fix the link in
player_source_ids.json (reconcile.py --link), not this file. source_ids.save()
rebuilds it, so it always reflects the latest matches.

Run directly, it also lists ids that Wikidata or TheSportsDB record differently
from our links.
"""
from __future__ import annotations

import json

import config
import registry
import source_ids

LINKED = ("asa", "espn", "apifootball", "transfermarkt", "wikidata", "thesportsdb", "fbref")
VIA_WIKIDATA = ("wikipedia_title", "mls_id", "sofascore_id")
COLUMNS = [*(f"{s}_id" for s in LINKED), *VIA_WIKIDATA]
THESPORTSDB_FIELDS = {"espn": "idESPN", "wikidata": "idWikidata", "apifootball": "idAPIfootball",
                      "transfermarkt": "idTransferMkt"}


def load_raw(fname: str) -> dict:
    path = config.RAW_DIR / fname
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def build() -> list[dict]:
    links = {(r["player_id"], r["source"]): r["source_player_id"] for r in source_ids.load()}
    wikidata = load_raw("wikidata_players.json")
    rows = []
    for p in registry.load():
        ids = {f"{s}_id": links.get((p["player_id"], s)) for s in LINKED}
        record = wikidata.get(ids["wikidata_id"], {})
        ids["fbref_id"] = ids["fbref_id"] or (record.get("fbref_id") or [None])[0]
        rows.append({"player_id": p["player_id"], "name": p["name"], **ids,
                     **{f: (record.get(f) or [None])[0] for f in VIA_WIKIDATA}})
    return rows


def write() -> list[dict]:
    rows = build()
    path = source_ids.PATH.with_name("player_ids.json")
    path.write_text(json.dumps(rows, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return rows


def conflicts() -> list[tuple]:
    """(player_id, name, column, our id, other source, its id)"""
    wikidata, sportsdb = load_raw("wikidata_players.json"), load_raw("thesportsdb_players.json")
    out = []
    for r in build():
        theirs = [("wikidata", s, i) for s in ("espn", "transfermarkt", "fbref")
                  for i in wikidata.get(r["wikidata_id"], {}).get(f"{s}_id", [])]
        theirs += [("thesportsdb", s, sportsdb.get(r["thesportsdb_id"], {}).get(f)) for s, f in THESPORTSDB_FIELDS.items()]
        out += [(r["player_id"], r["name"], f"{s}_id", r[f"{s}_id"], who, i) for who, s, i in theirs
                if i and i != "0" and r[f"{s}_id"] and i != r[f"{s}_id"]]
    return out


def main() -> None:
    rows = write()
    print(f"  wrote data/tables/player_ids.json ({len(rows)} players)")
    print("  filled: " + ", ".join(f"{c} {sum(bool(r[c]) for r in rows)}" for c in COLUMNS))
    for pid, name, col, ours, who, other in conflicts():
        print(f"  differs {pid} {name}: {col} is {ours}, {who} says {other}")


if __name__ == "__main__":
    main()
