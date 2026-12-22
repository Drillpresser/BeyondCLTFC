"""Fetch Charlotte FC players from Wikidata (query service only, no name search).

Who is fetched:
  1. Everyone whose Wikidata teams (P54) include Charlotte FC ("cltfc": true).
  2. Our players still without a Wikidata id: a footballer with the same birth
     date AND a matching name (matching.py). Linked straight away in
     player_source_ids, since Wikidata doesn't list them at Charlotte FC.
  3. Players already linked, so a removed club entry doesn't drop them.
reconcile.py links group 1.

Writes data/raw/wikidata_players.json: QID -> {name, aliases, cltfc, and a sorted
list of values per field}. Any failure ends the run and keeps the saved file.
"""
from __future__ import annotations

import json
import sys
import time

import config
import reconcile
import registry
import source_ids
from matching import name_match

try:
    import requests
except ImportError:
    sys.exit("Missing deps. Run: pip install -r requirements.txt")

FNAME = "wikidata_players.json"
CLUB = "Q78944434"  # Charlotte FC
FOOTBALLER = "Q937857"
# Our field -> Wikidata property. Best-ranked values only.
ITEMS = {"nationality": "P1532", "position": "P413"}  # values are items; take the label
VALUES = {
    "photo_url": "P18", "transfermarkt_id": "P2446", "fbref_id": "P5750",
    "mls_id": "P2398", "sofascore_id": "P12302", "espn_id": "P3681",
}
# Exact dates only: a year-only birth date comes back as 1 January.
BIRTH_DATE = "?p p:P569 ?ds. ?ds a wikibase:BestRank; psv:P569 ?dn. ?dn wikibase:timePrecision 11; wikibase:timeValue ?v."
# Normalised to metres: editors enter a mix of cm, m and feet.
HEIGHT = "?p p:P2048 ?hs. ?hs a wikibase:BestRank; psn:P2048/wikibase:quantityAmount ?v."


def query(sparql: str) -> list[dict]:
    for attempt in range(4):
        resp = requests.post(config.WIKIDATA_SPARQL, data={"query": sparql, "format": "json"},
                             headers={"User-Agent": config.WIKI_USER_AGENT}, timeout=60)
        if resp.status_code not in (429, 502, 503, 504) or attempt == 3:
            break
        wait = 30 if resp.status_code == 429 else 5 * (attempt + 1)
        time.sleep(min(int(resp.headers.get("Retry-After", wait)), 120))
    resp.raise_for_status()
    return [{k: v["value"].removeprefix("http://www.wikidata.org/entity/") for k, v in row.items()}
            for row in resp.json()["results"]["bindings"]]


def pick_by_name(players: list[dict], hits: list[dict]) -> dict[str, str]:
    """player_id -> QID where exactly one hit has the birth date and the name."""
    out = {}
    for p in players:
        found = [h["qid"] for h in hits if h["birth_date"] == p["birth_date"]
                 and name_match(p, {**h, "alt_names": h["aliases"]})]
        if len(found) == 1:
            out[p["player_id"]] = found[0]
    return out


def details(qids: list[str]) -> dict[str, dict]:
    parts = [f'{{ ?p rdfs:label ?v. FILTER(LANG(?v) IN ("en", "mul")) BIND(CONCAT("name_", LANG(?v)) AS ?f) }}',
             '{ ?p skos:altLabel ?v. FILTER(LANG(?v) IN ("en", "mul")) BIND("aliases" AS ?f) }',
             f'{{ {BIRTH_DATE} BIND("birth_date" AS ?f) }}',
             f'{{ {HEIGHT} BIND("height_m" AS ?f) }}']
    parts += [f'{{ ?p wdt:{prop} ?i. ?i rdfs:label ?v. FILTER(LANG(?v)="en") BIND("{f}" AS ?f) }}'
              for f, prop in ITEMS.items()]
    parts += [f'{{ ?p wdt:{prop} ?v. BIND("{f}" AS ?f) }}' for f, prop in VALUES.items()]
    values = " ".join(f"wd:{q}" for q in qids)
    rows = query(f"SELECT ?p ?f (STR(?v) AS ?s) WHERE {{ VALUES ?p {{ {values} }} {' UNION '.join(parts)} }}")
    raw: dict[str, dict] = {q: {} for q in qids}
    for r in rows:
        value = r["s"][:10] if r["f"] == "birth_date" else r["s"]
        raw[r["p"]].setdefault(r["f"], set()).add(value)
    out = {}
    for qid, fields in raw.items():
        fields = {k: sorted(v) for k, v in fields.items()}
        names = fields.pop("name_en", []) + fields.pop("name_mul", [])
        if names:  # no label = deleted or merged item
            out[qid] = {"name": names[0], "aliases": fields.pop("aliases", []), **fields}
    return out


def unlinked_players(ids: list[dict], members: dict[str, dict]) -> list[dict]:
    """Our players with no Wikidata link and no club member that fits them,
    with every name our other sources use for them."""
    linked = source_ids.index(ids, "wikidata")
    names = {(c["source"], c["source_player_id"]): c["name"]
             for cands in reconcile.source_lists().values() for c in cands}
    out = []
    for p in registry.load():
        if p["player_id"] in linked or not p.get("birth_date"):
            continue
        alt = [names.get((r["source"], r["source_player_id"])) for r in ids if r["player_id"] == p["player_id"]]
        cand = {**p, "alt_names": [n for n in alt if n]}
        if not any(name_match(cand, {**m, "birth_date": None, "alt_birth_dates": m.get("birth_date"),
                                     "alt_names": m["aliases"]}) for m in members.values()):
            out.append(cand)
    return out


def main() -> None:
    ids = source_ids.load()
    member_ids = {r["p"] for r in query(
        f"SELECT DISTINCT ?p WHERE {{ ?p p:P54 ?s. ?s ps:P54 wd:{CLUB}. MINUS {{ ?s wikibase:rank wikibase:DeprecatedRank }} }}")}
    if not member_ids:
        sys.exit("  no Charlotte FC players in the reply; saved data kept")
    linked = {r["source_player_id"] for r in ids if r["source"] == "wikidata"}
    recs = details(sorted(member_ids | linked))

    missing = unlinked_players(ids, {q: r for q, r in recs.items() if q in member_ids})
    if missing:
        dates = " ".join(f'"{d}T00:00:00Z"^^xsd:dateTime' for d in sorted({p["birth_date"] for p in missing}))
        born = {r["p"] for r in query(
            f"SELECT DISTINCT ?p WHERE {{ VALUES ?d {{ {dates} }} ?p wdt:P569 ?d; wdt:P106 wd:{FOOTBALLER}. }}")}
        extra = details(sorted(born - set(recs))) if born - set(recs) else {}
        hits = [{"qid": q, "name": r["name"], "aliases": r["aliases"], "birth_date": d}
                for q, r in extra.items() for d in r.get("birth_date", [])]
        for pid, qid in pick_by_name(missing, hits).items():
            source_ids.upsert(ids, pid, "wikidata", qid, "search:dob+name")
            recs[qid] = extra[qid]
            print(f"  linked  {pid} <- wikidata:{qid} ({extra[qid]['name']})")

    for qid, r in recs.items():
        r["cltfc"] = qid in member_ids
    (config.RAW_DIR / FNAME).write_text(
        json.dumps(recs, indent=2, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")
    source_ids.save(ids)
    print(f"  wrote {FNAME}: {len(recs)} players, {len(member_ids)} listed at Charlotte FC")


if __name__ == "__main__":
    main()
