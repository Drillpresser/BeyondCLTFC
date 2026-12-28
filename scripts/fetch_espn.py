"""Fetch per-competition season stats + bio for each CLTFC player from ESPN.

ESPN has no official public API; this uses the unofficial JSON endpoints behind
espn.com (no key). They are undocumented and can change without notice, so this
source is best-effort only. Coverage is MLS + major leagues/cups and is often
shallow before a player's MLS years — treat it as a cross-check, not a spine.

Pipeline:
  1. ID resolution: union of Charlotte FC rosters for every season in
     config.SEASONS (exact ESPN athlete ids + bio). Players not on any roster
     fall back to the athlete search, accepted only when the birth date
     matches ASA's (name collisions are common — e.g. two Ashley Westwoods).
  2. Per athlete: core-API statisticslog -> one entry per (league, season,
     season type); each entry's per-team stats document is fetched and reduced
     to counting stats only (no ratings / percentages / modeled values).

Usage:
  python fetch_espn.py                    # all CLTFC players (asa_players.json)
  python fetch_espn.py "Kristijan Kahlina"
  python fetch_espn.py --profiles         # refresh athlete profiles only (fast)
  python fetch_espn.py --ids              # Charlotte FC list + id search only

Writes:
  data/tables/player_source_ids.json  (source "espn" rows; verified ones never changed)
  data/raw/espn.json       ESPN athlete id -> {id, bio, profile, seasons:[...]}
"""
from __future__ import annotations

import json
import re
import sys
import time
import unicodedata

import config
import registry
import source_ids

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

try:
    import requests
except ImportError:
    sys.exit("Missing deps. Run: pip install -r requirements.txt")

session = requests.Session()
session.headers.update({"User-Agent": config.USER_AGENT})

DELAY = 0.25  # ESPN's CDN-backed API is fast and tolerant; stay polite anyway.

# ESPN stat name -> our field. Counting stats only.
STAT_MAP = {
    "appearances": "apps",
    "starts": "starts",
    "subIns": "sub_ins",
    "minutes": "minutes",
    "totalGoals": "goals",
    "goalAssists": "assists",
    "totalShots": "shots",
    "shotsOnTarget": "shots_on_target",
    "yellowCards": "yellow_cards",
    "redCards": "red_cards",
    "saves": "saves",
    "cleanSheet": "clean_sheets",
    "goalsConceded": "goals_conceded",
    "secondYellow": "second_yellow_cards",
    "foulsCommitted": "fouls_committed",
    "foulsSuffered": "fouls_suffered",
    "duelsWon": "duels_won",
    "duelsLost": "duels_lost",
    "touches": "touches",
    "accuratePasses": "accurate_passes",
    "inaccuratePasses": "inaccurate_passes",
    "shotsOffTarget": "shots_off_target",
    "totalTackles": "tackles",
}

# ESPN season type ids seen in statistics refs (types/{n}).
SEASON_TYPES = {"1": "regular", "2": "postseason", "3": "postseason"}


def get(url: str, *, retries: int = 4, **params) -> dict | None:
    """GET JSON; None on 404. ESPN $refs come back as http:// — upgrade them."""
    url = url.replace("http://", "https://", 1)
    for attempt in range(retries):
        time.sleep(DELAY)
        try:
            resp = session.get(url, params=params or None, timeout=30)
        except requests.RequestException as exc:
            print(f"    network error ({exc}); retrying")
            time.sleep(2 * (attempt + 1))
            continue
        if resp.status_code == 404:
            return None
        if resp.status_code in (429, 500, 502, 503, 504):
            time.sleep(3 * (attempt + 1))
            continue
        resp.raise_for_status()
        return resp.json()
    return None


_ref_cache: dict[str, dict | None] = {}


def get_ref(url: str) -> dict:
    """Cached GET for shared $ref documents (teams, leagues, seasons)."""
    key = url.split("?")[0]
    if key not in _ref_cache:
        _ref_cache[key] = get(url)
    return _ref_cache[key] or {}


def norm(name: str) -> str:
    s = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z ]", "", s.lower()).strip()


def load(fname: str):
    p = config.RAW_DIR / fname
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def save(fname: str, data) -> None:
    (config.RAW_DIR / fname).write_text(
        json.dumps(data, indent=2, ensure_ascii=False, sort_keys=True), encoding="utf-8"
    )


# --- ID resolution -------------------------------------------------------------


def cltfc_team_id() -> str | None:
    data = get(f"{config.ESPN_SITE_API}/{config.ESPN_MLS}/teams") or {}
    for t in data.get("sports", [{}])[0].get("leagues", [{}])[0].get("teams", []):
        team = t.get("team", {})
        if config.ASA_TEAM_NAME_CONTAINS.lower() in str(team.get("displayName", "")).lower():
            return team.get("id")
    return None


def bio_from(a: dict) -> dict:
    pos = a.get("position") or {}
    fields = {
        "birth_date": (a.get("dateOfBirth") or "")[:10] or None,
        "nationality": a.get("citizenship"),
        "position": pos.get("displayName") if isinstance(pos, dict) else None,
        "height": a.get("displayHeight"),
        "weight": a.get("displayWeight"),
        "photo_url": (a.get("headshot") or {}).get("href"),
    }
    return {k: v for k, v in fields.items() if v}


def roster_athletes(team_id: str) -> dict[str, dict]:
    """ESPN athlete id -> {"athlete": roster record, "seasons": [...]}, across
    every configured season (later seasons win -> freshest bio)."""
    out: dict[str, dict] = {}
    for season in config.SEASONS:
        data = get(
            f"{config.ESPN_SITE_API}/{config.ESPN_MLS}/teams/{team_id}/roster", season=season
        ) or {}
        for a in data.get("athletes", []):
            rec = out.setdefault(str(a["id"]), {"athlete": a, "seasons": []})
            rec["athlete"] = a
            rec["seasons"].append(int(season))
    return out


def roster_list(roster: dict[str, dict]) -> list[dict]:
    """ESPN's Charlotte FC list in reconcile.py's candidate shape."""
    rows = []
    for eid, rec in roster.items():
        a = rec["athlete"]
        names = {a.get("fullName"), a.get("displayName")} - {None, ""}
        name = a.get("fullName") or a.get("displayName")
        rows.append({
            "source_player_id": eid,
            "name": name,
            "alt_names": sorted(names - {name}),
            "birth_date": (a.get("dateOfBirth") or "")[:10] or None,
            "seasons": sorted(rec["seasons"]),
        })
    return sorted(rows, key=lambda r: int(r["source_player_id"]))


def search_id(name: str, birth_date: str | None) -> str | None:
    """Athlete search fallback; only trusted when ESPN's DOB matches ASA's."""
    if not birth_date:
        return None
    parts = name.split()
    queries = [name] + ([f"{parts[0]} {parts[-1]}"] if len(parts) > 2 else [])
    for q in queries:
        data = get(f"{config.ESPN_WEB_API}/search", query=q, type="player", limit=10) or {}
        for item in data.get("items", []):
            if item.get("sport") != "soccer":
                continue
            ath = get(f"{config.ESPN_CORE_API}/athletes/{item['id']}") or {}
            if (ath.get("dateOfBirth") or "")[:10] == birth_date:
                return item["id"]
    return None


# --- Stats ---------------------------------------------------------------------


def stats_from(doc: dict) -> dict:
    out = {}
    for cat in (doc.get("splits") or {}).get("categories", []):
        for s in cat.get("stats", []):
            field = STAT_MAP.get(s.get("name"))
            if field and s.get("value") is not None:
                out[field] = int(s["value"])
    return out


# ESPN sometimes merges namesakes under one athlete id (e.g. two Ashley
# Westwoods). Rows from before this age are physically impossible and dropped;
# any remaining overlap stays visible for cross-checking against other sources.
MIN_PLAYING_AGE = 15


def season_rows(athlete_id: str, birth_date: str | None = None) -> list[dict]:
    birth_year = int(birth_date[:4]) if birth_date else None
    log = get(f"{config.ESPN_CORE_API}/athletes/{athlete_id}/statisticslog") or {}
    rows = []
    for entry in log.get("entries", []):
        # Prefer per-team splits (correct club for mid-season moves); fall back
        # to the league total when ESPN gives no team split.
        splits = [s for s in entry.get("statistics", []) if s.get("type") == "team"] or [
            s for s in entry.get("statistics", []) if s.get("type") == "total"
        ]
        season_doc = get_ref(entry["season"]["$ref"])
        for split in splits:
            ref = (split.get("statistics") or {}).get("$ref", "")
            m = re.search(r"leagues/([^/]+)/seasons/(\d+)/types/(\d+)", ref)
            if not m:
                continue
            slug, year, stype = m.groups()
            if birth_year and int(year) - birth_year < MIN_PLAYING_AGE:
                continue
            doc = get(ref)
            if not doc:
                continue
            stats = stats_from(doc)
            if not stats.get("apps"):
                continue  # on a roster but never played — noise for comparisons
            league = get_ref(split["league"]["$ref"]) if split.get("league") else {}
            team = get_ref(split["team"]["$ref"]) if split.get("team") else {}
            if "all-star" in str(team.get("displayName", "")).lower():
                continue  # exhibition, not a club season
            if stats.get("minutes", 0) < 0:
                stats["minutes"] = None  # ESPN feed glitch
            stage_doc = get_ref(ref.split("/teams/")[0].split("/athletes/")[0])
            rows.append(
                {
                    "stage": stage_doc.get("name"),
                    "national": bool(team.get("isNational")),
                    "season": int(year),
                    "season_label": season_doc.get("displayName"),
                    "season_type": SEASON_TYPES.get(stype, stype),
                    "league": league.get("name") or slug,
                    "league_slug": slug,
                    "team": team.get("displayName"),
                    **stats,
                }
            )
    rows.sort(key=lambda r: (r["season"], r["league_slug"], r["season_type"], r["team"] or ""))
    return rows


def fetch_profile(athlete_id: str) -> dict:
    """Raw athlete profile with the position/team/league $refs resolved.
    Kept close to ESPN's own shape; table_players_espn.py normalises it."""
    a = get(f"{config.ESPN_CORE_API}/athletes/{athlete_id}") or {}

    def ref(key: str, fields: tuple[str, ...]) -> dict | None:
        r = a.get(key)
        if not (isinstance(r, dict) and "$ref" in r):
            return None
        doc = get_ref(r["$ref"])
        return {f: doc.get(f) for f in fields if doc.get(f) is not None}

    return {
        "id": a.get("id"),
        "firstName": a.get("firstName"),
        "lastName": a.get("lastName"),
        "dateOfBirth": a.get("dateOfBirth"),
        "age": a.get("age"),
        "height": a.get("height"),  # inches
        "weight": a.get("weight"),  # lb
        "citizenship": a.get("citizenship"),
        "headshot": (a.get("headshot") or {}).get("href"),
        "position": ref("position", ("id", "name", "abbreviation")),
        "defaultTeam": ref("defaultTeam", ("id", "displayName", "abbreviation")),
        "defaultLeague": ref("defaultLeague", ("id", "name", "slug")),
    }


def attach_by_search(players: list[dict], rows: list[dict]) -> None:
    """Registered players with no ESPN id yet (often short stays missing from
    ESPN's rosters): site search, accepted only on an exact birth-date match."""
    have = source_ids.index(rows, "espn")
    for p in players:
        if p["player_id"] in have:
            continue
        sid = search_id(p["name"], p.get("birth_date"))
        if sid:
            source_ids.upsert(rows, p["player_id"], "espn", sid, "search:dob")
            print(f"  {p['name']}: linked ESPN {sid} by search")


def refresh_profiles() -> None:
    """--profiles: refresh only the athlete profiles for already-matched ids."""
    rows = source_ids.load()
    out = load("espn.json")
    for r in source_ids.index(rows, "espn").values():
        eid = r["source_player_id"]
        if eid not in out:
            continue
        try:
            out[eid]["profile"] = fetch_profile(eid)
        except Exception as exc:  # noqa: BLE001
            print(f"    error for ESPN {eid}: {exc}")
    save("espn.json", out)
    print("ESPN profiles refreshed.")


def main() -> None:
    args = sys.argv[1:]
    if args == ["--profiles"]:
        return refresh_profiles()

    team_id = cltfc_team_id()
    if not team_id:
        sys.exit("Could not resolve Charlotte FC's ESPN team id (API changed?).")
    roster = roster_athletes(team_id)
    save("espn_roster.json", roster_list(roster))
    print(f"  ESPN Charlotte FC list: {len(roster)} athletes (team {team_id}) -> espn_roster.json")

    players = registry.load()
    rows = source_ids.load()
    attach_by_search(players, rows)
    source_ids.save(rows)
    if args == ["--ids"]:
        print("ESPN list + id search complete.")
        return

    wanted = set(args)
    espn_ids = source_ids.index(rows, "espn")
    out = load("espn.json")
    print("ESPN stats + profiles...")
    for p in players:
        name, dob = p["name"], p.get("birth_date")
        if wanted and name not in wanted:
            continue
        r = espn_ids.get(p["player_id"])
        if not r:
            continue
        eid = r["source_player_id"]
        try:
            a = (roster.get(eid) or {}).get("athlete")
            # Stats are refetched every run: the current season keeps changing.
            out[eid] = {
                "id": eid,
                "bio": bio_from(a) if a else (out.get(eid) or {}).get("bio", {}),
                "profile": fetch_profile(eid),
                "seasons": season_rows(eid, (bio_from(a) if a else {}).get("birth_date") or dob),
            }
            print(f"  {name}: ESPN {eid}, {len(out[eid]['seasons'])} season rows")
        except Exception as exc:  # noqa: BLE001 - keep going past individual failures
            print(f"    error for '{name}': {exc}")
        finally:
            save("espn.json", out)

    # Drop ids no longer mapped to any player.
    live = {r["source_player_id"] for r in espn_ids.values()}
    for eid in [k for k in out if k not in live]:
        del out[eid]
    save("espn.json", out)
    print("ESPN fetch complete.")


if __name__ == "__main__":
    main()
