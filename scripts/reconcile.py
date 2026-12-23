"""Decide who is a Charlotte FC player, from every source's Charlotte FC list.

Each source contributes one list (data/raw/*):
  asa          asa_players.json         players with CLTFC minutes
  espn         espn_roster.json         CLTFC season rosters
  apifootball  apifootball_pool.json    CLTFC team-season squads
  transfermarkt  transfermarkt_squads.json  CLTFC season squad lists
  wikidata     wikidata_players.json    players with CLTFC among their teams
  fbref        fbref_rosters.json       CLTFC roster pages (saved by hand)

Rule:
  - On 2+ sources' lists      -> added to the registry (status "auto").
  - On exactly 1 list         -> logged + queued in data/tables/player_review.json
                                  for you to confirm or reject.
  - Already a player          -> any newly found source ids are linked (unverified).
Matching first looks for a shared id plus a matching name (Wikidata and TheSportsDB
records list ids on other sites); the birth date may then differ, and is printed.
The rest use matching.py (name rule, then unique birth date). Verified links
and rejected review entries are never touched.

Usage:
  python reconcile.py                          # run (the pipeline does this)
  python reconcile.py --confirm espn:123456    # confirm a single-list player
  python reconcile.py --reject  espn:123456    # never add this one
  python reconcile.py --link espn:123456 p0031 # same person as an existing player
"""
from __future__ import annotations

import json
import sys
from datetime import date

import config
import registry
import source_ids
from matching import Grouper, dob_conflict, name_match, tokens
from table_player_ids import THESPORTSDB_FIELDS

REVIEW_PATH = config.DATA_DIR / "tables" / "player_review.json"
# Which source's name/birth date wins for a brand-new player.
NAME_PRECEDENCE = ("asa", "espn", "apifootball", "transfermarkt", "wikidata", "fbref")


def load_json(path, default):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default


def source_lists() -> dict[str, list[dict]]:
    lists: dict[str, list[dict]] = {}
    asa = load_json(config.RAW_DIR / "asa_players.json", [])
    if asa:
        lists["asa"] = [
            {"source": "asa", "source_player_id": str(r["player_id"]), "name": r.get("player_name"),
             "birth_date": r.get("birth_date"), "alt_names": [], "seasons": []}
            for r in asa
        ]
    for source, fname in (("espn", "espn_roster.json"), ("apifootball", "apifootball_pool.json")):
        rows = load_json(config.RAW_DIR / fname, None)
        if rows:
            lists[source] = [{"source": source, **r, "source_player_id": str(r["source_player_id"])} for r in rows]
    squads: dict[str, dict] = {}
    for season, squad in sorted(load_json(config.RAW_DIR / "transfermarkt_squads.json", {}).items()):
        for p in squad:
            c = squads.setdefault(str(p["id"]), {
                "source": "transfermarkt", "source_player_id": str(p["id"]), "name": p["name"],
                "birth_date": p.get("dateOfBirth"), "alt_names": [], "seasons": []})
            c["seasons"].append(int(season))
    if squads:
        lists["transfermarkt"] = list(squads.values())
    wikidata = [
        {"source": "wikidata", "source_player_id": qid, "name": r["name"],
         "birth_date": (r.get("birth_date") or [None])[0], "alt_names": r["aliases"], "seasons": [],
         "alt_birth_dates": (r.get("birth_date") or [])[1:]}
        for qid, r in load_json(config.RAW_DIR / "wikidata_players.json", {}).items() if r["cltfc"]
    ]
    if wikidata:
        lists["wikidata"] = wikidata
    rosters: dict[str, dict] = {}
    for season, squad in sorted(load_json(config.RAW_DIR / "fbref_rosters.json", {}).items()):
        for p in squad:
            c = rosters.setdefault(p["id"], {
                "source": "fbref", "source_player_id": p["id"], "name": p["name"], "birth_date": None,
                "birth_year": p["birth_year"], "alt_names": [], "seasons": []})
            c["seasons"].append(int(season))
    if rosters:
        lists["fbref"] = list(rosters.values())
    return lists


def other_names(ids: list[dict]) -> dict[str, list[str]]:
    """player_id -> every name and alias our sources' lists use for the player."""
    names = {(c["source"], c["source_player_id"]): [c["name"], *(c.get("alt_names") or [])]
             for cands in source_lists().values() for c in cands}
    out: dict[str, list[str]] = {}
    for r in ids:
        out.setdefault(r["player_id"], []).extend(n for n in names.get((r["source"], r["source_player_id"]), []) if n)
    return out


def cross_ids() -> dict[tuple[str, str], set[tuple[str, str]]]:
    """(source, id) -> the ids other sites' records tie it to, both ways round.
    Wikidata and TheSportsDB records list the player's ids on other sites."""
    pairs = [(("wikidata", qid), (s, i))
             for qid, r in load_json(config.RAW_DIR / "wikidata_players.json", {}).items()
             for s in ("espn", "transfermarkt", "fbref") for i in r.get(f"{s}_id", [])]
    pairs += [(("thesportsdb", sid), (s, str(r[f])))
              for sid, r in load_json(config.RAW_DIR / "thesportsdb_players.json", {}).items()
              for s, f in THESPORTSDB_FIELDS.items() if r.get(f) and str(r[f]) != "0"]
    out: dict[tuple[str, str], set[tuple[str, str]]] = {}
    for a, b in pairs:
        out.setdefault(a, set()).add(b)
        out.setdefault(b, set()).add(a)
    return out


def shared_id_match(c: dict, ties: set[tuple[str, str]], players: list[dict], ids: list[dict],
                    names: dict[str, list[str]]) -> str | None:
    """The one player whose linked ids the candidate is tied to, if the name matches
    too. Sites get an id wrong now and then, so more must agree than differ. The
    birth date may differ, except that an FBref id without a name match needs it."""
    links = {(r["player_id"], r["source"]): r["source_player_id"] for r in ids}
    hits = []
    for p in players:
        pid = p["player_id"]
        if (pid, c["source"]) in links:
            continue
        same = [links[pid, s] == i for s, i in ties if (pid, s) in links]
        if sum(same) * 2 <= len(same):
            continue
        who = {"name": c["name"], "alt_names": c.get("alt_names")}
        named = name_match(who, {"name": p["name"], "alt_names": names.get(pid)})
        if named or (c["source"] == "fbref" and not dob_conflict(c, p)):
            hits.append(pid)
    return hits[0] if len(hits) == 1 else None


def load_review() -> list[dict]:
    return load_json(REVIEW_PATH, [])


def save_review(rows: list[dict]) -> None:
    REVIEW_PATH.parent.mkdir(parents=True, exist_ok=True)
    rows = sorted(rows, key=lambda r: (r["source"], r.get("name") or "", r["source_player_id"]))
    REVIEW_PATH.write_text(json.dumps(rows, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def same_name_players(entry: dict) -> list[dict]:
    """Existing players whose name matches a review entry, ignoring birth dates."""
    c = {"name": entry["name"]}
    return [p for p in registry.load()
            if name_match(c, {"name": p["name"]}) or tokens(p["name"]) == tokens(entry["name"])]


def set_decision(ref: str, decision: str) -> None:
    source, _, sid = ref.partition(":")
    review = load_review()
    for r in review:
        if r["source"] == source and r["source_player_id"] == sid:
            same = same_name_players(r) if decision == "confirm" else []
            if same:
                sys.exit("\n".join([
                    f"Not confirmed: {ref} {r['name']} (b.{r.get('birth_date')}) has the same name as:",
                    *(f"  {p['player_id']} {p['name']} (b.{p.get('birth_date')})" for p in same),
                    f"Same person? Run: python reconcile.py --link {ref} {same[0]['player_id']}",
                    f'Different person? Set "decision": "confirm" on the entry in {REVIEW_PATH.name} and re-run.',
                ]))
            r["decision"] = decision
            save_review(review)
            print(f"{ref}: {decision}")
            return
    sys.exit(f"{ref} is not in {REVIEW_PATH.name}")


def link(ref: str, player_id: str) -> None:
    """Link a review entry to an existing player by hand (e.g. the source has a
    different birth date, so matching.py won't join them)."""
    source, _, sid = ref.partition(":")
    review = load_review()
    rest = [r for r in review if (r["source"], r["source_player_id"]) != (source, sid)]
    if len(rest) == len(review):
        sys.exit(f"{ref} is not in {REVIEW_PATH.name}")
    player = next((p for p in registry.load() if p["player_id"] == player_id), None)
    if not player:
        sys.exit(f"{player_id} is not in {registry.PATH.name}")
    ids = source_ids.load()
    current = source_ids.index(ids, source).get(player_id)
    if current and current.get("verified"):
        sys.exit(f"{player_id} already has a verified {source} id: {current['source_player_id']}")
    source_ids.upsert(ids, player_id, source, sid, "manual")
    source_ids.index(ids, source)[player_id]["verified"] = True
    source_ids.save(ids)
    save_review(rest)
    print(f"{ref}: linked to {player_id} ({player['name']})")


def reconcile() -> None:
    today = date.today().isoformat()
    lists = source_lists()
    players = registry.load()
    ids = source_ids.load()
    review = load_review()
    decided = {(r["source"], r["source_player_id"]): r.get("decision") for r in review}

    print("Reconciling Charlotte FC lists: " + ", ".join(f"{s} {len(c)}" for s, c in lists.items()))
    linked_new, added, pending = [], [], []
    ties = cross_ids()
    by_pid = {p["player_id"]: p for p in players}
    taken = {(r["source"], r["source_player_id"]) for r in ids}
    todo = [c for cands in lists.values() for c in cands
            if (ref := (c["source"], c["source_player_id"])) in ties and ref not in taken and decided.get(ref) != "reject"]
    found = True
    while found:  # a new link can tie in further records
        found, names = False, other_names(ids)
        for c in list(todo):
            pid = shared_id_match(c, ties[c["source"], c["source_player_id"]], players, ids, names)
            if pid:
                source_ids.upsert(ids, pid, c["source"], c["source_player_id"], "match:id")
                linked_new.append((pid, c))
                todo.remove(c)
                found = True
                if dob_conflict(c, by_pid[pid]):
                    print(f"  birth date differs: {pid} {by_pid[pid]['name']} {by_pid[pid]['birth_date']}, "
                          f"{c['source']} says {c.get('birth_date') or c.get('birth_year')}")
    by_ref = {(c["source"], c["source_player_id"]): c for cands in lists.values() for c in cands}
    linked = {(r["source"], r["source_player_id"]): r["player_id"] for r in ids}

    # Seed one group per existing player: its linked records (or a stand-in that
    # blocks a second id from the same source), plus its registry name.
    grouper = Grouper()
    for p in players:
        members = [{"source": "registry", "source_player_id": p["player_id"],
                    "name": p["name"], "birth_date": p.get("birth_date"), "alt_names": []}]
        for r in ids:
            if r["player_id"] == p["player_id"]:
                ref = (r["source"], r["source_player_id"])
                members.append(by_ref.get(ref) or {"source": r["source"], "source_player_id": r["source_player_id"],
                                                    "name": None, "birth_date": None, "alt_names": []})
        grouper.seed(p["player_id"], members)

    for source in lists:
        for c in lists[source]:
            ref = (c["source"], c["source_player_id"])
            if ref in linked or decided.get(ref) == "reject":
                continue
            grouper.add_by_name(c)
    grouper.merge_by_dob(lists)

    review_index = {(r["source"], r["source_player_id"]): r for r in review}
    for g in grouper.groups:
        members = [m for m in g["members"] if m["source"] != "registry"]
        new = [m for m in members if (m["source"], m["source_player_id"]) not in linked]
        if not new:
            continue
        if g["key"]:
            for m in new:
                source_ids.upsert(ids, g["key"], m["source"], m["source_player_id"],
                                  g["methods"].get((m["source"], m["source_player_id"]), "match:name"))
                linked_new.append((g["key"], m))
            continue
        sources = {m["source"] for m in members}
        first = sorted(members, key=lambda m: NAME_PRECEDENCE.index(m["source"]) if m["source"] in NAME_PRECEDENCE else 99)[0]
        dob = next((m["birth_date"] for m in members if m.get("birth_date")), None)
        if len(sources) >= 2:
            pid = registry.add(players, first["name"], dob, "auto", today)
            for m in members:
                source_ids.upsert(ids, pid, m["source"], m["source_player_id"],
                                  g["methods"].get((m["source"], m["source_player_id"]), "match:name"))
                review_index.pop((m["source"], m["source_player_id"]), None)
            added.append((pid, members))
            continue
        # Single list.
        m = members[0]
        ref = (m["source"], m["source_player_id"])
        if decided.get(ref) == "confirm":
            pid = registry.add(players, m["name"], m.get("birth_date"), "confirmed", today)
            source_ids.upsert(ids, pid, m["source"], m["source_player_id"], "confirmed")
            for r in ids:
                if r["player_id"] == pid:
                    r["verified"] = True
            review_index.pop(ref, None)
            added.append((pid, members))
            continue
        entry = review_index.setdefault(ref, {
            "source": m["source"], "source_player_id": m["source_player_id"], "name": m["name"],
            "birth_date": m.get("birth_date"), "seasons": m.get("seasons") or [],
            "first_seen": today, "decision": None,
        })
        if m.get("birth_year"):
            entry["birth_year"] = m["birth_year"]
        entry["seasons"] = sorted(set(entry.get("seasons") or []) | set(m.get("seasons") or []))
        entry["ambiguous"] = bool(g.get("ambiguous")) or None
        if entry["ambiguous"] is None:
            entry.pop("ambiguous")
        pending.append(entry)

    registry.save(players)
    source_ids.save(ids)
    done = {(r["source"], r["source_player_id"]) for r in ids}
    save_review([r for ref, r in review_index.items() if ref not in done])

    for pid, m in linked_new:
        print(f"  linked  {pid} <- {m['source']}:{m['source_player_id']} ({m['name']})")
    for pid, members in added:
        refs = ", ".join(f"{m['source']}:{m['source_player_id']}" for m in members)
        print(f"  ADDED   {pid} {members[0]['name']} [{refs}]")
    for e in pending:
        flag = " (ambiguous)" if e.get("ambiguous") else ""
        print(f"  ONE LIST {e['source']}:{e['source_player_id']} {e['name']} "
              f"b.{e.get('birth_date') or e.get('birth_year')} seasons {e['seasons']}{flag}"
              f"{' — pending review' if not e.get('decision') else ''}")
    print(f"Reconcile: {len(players)} players, {len(added)} added, {len(linked_new)} links, "
          f"{len(pending)} on one list only.")


def main() -> None:
    args = sys.argv[1:]
    if len(args) == 2 and args[0] in ("--confirm", "--reject"):
        set_decision(args[1], args[0][2:])
    elif len(args) == 3 and args[0] == "--link":
        link(args[1], args[2])
    elif args:
        sys.exit(__doc__)
    reconcile()


if __name__ == "__main__":
    main()
