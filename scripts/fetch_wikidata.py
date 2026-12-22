"""Fetch structured player facts from Wikidata via SPARQL.

Wikidata is a ToS-clean, API-first source that's reliable from any IP (including
CI runners). It won't give rich per-season goal splits, but it's excellent for
the facts we want to *cross-check*: bio (birth date, citizenship, position,
height, photo) and the club-membership timeline (P54) with per-club match counts
(P1350) and goals (P1351) — which also helps confirm each player's CLTFC tenure.

Players come from player_source_ids (fetch_wikidata_players.py + reconcile.py),
never from a name search. All QIDs are batch-queried for bio + memberships.

Writes:
  data/raw/wikidata.json       name -> {qid, bio, memberships:[...]}
"""
from __future__ import annotations

import json
import sys
import time

import config
import source_ids
from fetch_wikidata_players import query

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

# One SPARQL query for the whole roster. Bio scalars are collapsed with SAMPLE so
# a player with two citizenships/positions doesn't multiply the membership rows;
# memberships (P54 statement nodes) are grouped with their start/end/matches/goals.
SPARQL = """
SELECT ?player
       (SAMPLE(?dob) AS ?dob) (SAMPLE(?citizenLabel) AS ?citizen)
       (SAMPLE(?positionLabel) AS ?position) (SAMPLE(?image) AS ?image)
       (SAMPLE(?height) AS ?height)
       ?club ?clubLabel ?start ?end ?matches ?goals
WHERE {
  VALUES ?player { %s }
  OPTIONAL { ?player wdt:P569 ?dob. }
  OPTIONAL { ?player wdt:P27 ?citizen. ?citizen rdfs:label ?citizenLabel FILTER(LANG(?citizenLabel)="en"). }
  OPTIONAL { ?player wdt:P413 ?position. ?position rdfs:label ?positionLabel FILTER(LANG(?positionLabel)="en"). }
  OPTIONAL { ?player wdt:P18 ?image. }
  OPTIONAL { ?player wdt:P2048 ?height. }
  OPTIONAL {
    ?player p:P54 ?st.
    ?st ps:P54 ?club.
    ?club rdfs:label ?clubLabel FILTER(LANG(?clubLabel)="en").
    OPTIONAL { ?st pq:P580 ?start. }
    OPTIONAL { ?st pq:P582 ?end. }
    OPTIONAL { ?st pq:P1350 ?matches. }
    OPTIONAL { ?st pq:P1351 ?goals. }
  }
}
GROUP BY ?player ?club ?clubLabel ?start ?end ?matches ?goals
"""


def load(fname: str) -> dict:
    path = config.RAW_DIR / fname
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def save(fname: str, data) -> None:
    (config.RAW_DIR / fname).write_text(
        json.dumps(data, indent=2, ensure_ascii=False, sort_keys=True), encoding="utf-8"
    )


def linked_qids() -> dict[str, str]:
    """ASA player name -> QID, from player_source_ids (this legacy file is keyed
    by ASA name)."""
    rows = source_ids.load()
    asa_names = {str(p["player_id"]): p["player_name"] for p in load("asa_players.json")}
    qids = source_ids.index(rows, "wikidata")
    return {
        asa_names[r["source_player_id"]]: qids[pid]["source_player_id"]
        for pid, r in source_ids.index(rows, "asa").items()
        if pid in qids and r["source_player_id"] in asa_names
    }


def year(val: str | None) -> int | None:
    if not val:
        return None
    try:
        return int(str(val)[:4])
    except ValueError:
        return None


def to_int(val):
    try:
        return int(float(val))
    except (TypeError, ValueError):
        return None


def main() -> None:
    from fetch_wikipedia import player_names_from_asa

    names = sys.argv[1:] or player_names_from_asa()
    print(f"Wikidata fetch for {len(names)} player(s).")

    linked = linked_qids()
    ids = {n: linked[n] for n in names if n in linked}

    qid_to_name = {q: n for n, q in ids.items() if q}
    if not qid_to_name:
        sys.exit("No QIDs resolved; nothing to query.")

    print(f"Querying Wikidata for {len(qid_to_name)} entities...")
    out: dict[str, dict] = {
        n: {"qid": q, "bio": {}, "memberships": []} for q, n in qid_to_name.items()
    }
    # Chunk to keep the SPARQL VALUES clause a sane size.
    qids = list(qid_to_name)
    for i in range(0, len(qids), 50):
        for row in query(SPARQL % " ".join(f"wd:{q}" for q in qids[i : i + 50])):
            qid = row["player"]
            rec = out.get(qid_to_name.get(qid))
            if rec is None:
                continue
            bio = rec["bio"]
            if "dob" in row and not bio.get("birth_date"):
                bio["birth_date"] = row["dob"][:10]
            if "citizen" in row and not bio.get("nationality"):
                bio["nationality"] = row["citizen"]
            if "position" in row and not bio.get("position"):
                bio["position"] = row["position"]
            if "image" in row and not bio.get("photo_url"):
                bio["photo_url"] = row["image"]
            if "height" in row and not bio.get("height_m"):
                bio["height_m"] = row["height"]
            if "clubLabel" in row:
                rec["memberships"].append(
                    {
                        "club": row["clubLabel"],
                        "start": year(row.get("start")),
                        "end": year(row.get("end")),
                        "matches": to_int(row.get("matches")),
                        "goals": to_int(row.get("goals")),
                    }
                )
        time.sleep(config.WIKI_DELAY_SECONDS)

    # Same birth date as the players table when Wikidata records several.
    from table_players_wikidata import build
    born = {r["wikidata_id"]: r["birth_date"] for r in build()}
    for rec in out.values():
        if born.get(rec["qid"]):
            rec["bio"]["birth_date"] = born[rec["qid"]]

    # De-duplicate memberships (the query can repeat rows across chunks/labels).
    for rec in out.values():
        seen, uniq = set(), []
        for m in rec["memberships"]:
            key = (m["club"], m["start"], m["end"])
            if key not in seen:
                seen.add(key)
                uniq.append(m)
        rec["memberships"] = sorted(uniq, key=lambda m: (m["start"] or 0, m["club"]))
        print(f"  {rec['qid']}: {len(rec['memberships'])} memberships")

    save("wikidata.json", out)
    print("Wikidata fetch complete.")


if __name__ == "__main__":
    main()
