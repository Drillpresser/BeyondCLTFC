"""Fetch per-season player stats from API-FOOTBALL (api-sports.io).

A *sanctioned* REST API (no scraping, works from any IP) covering MLS, Liga MX and
the European leagues. We use it as a cross-check backstop for apps/goals/assists/
minutes by season and league.

Two important free-tier realities:
  * 100 requests/day. Each (player, season) is one request, so this fetch is
    incremental — it only queries (player, season) pairs it hasn't cached yet and
    stops early when the daily quota is hit, resuming on the next run.
  * The free plan restricts which *seasons* you can query. Set APIFOOTBALL_SEASONS
    (comma-separated years) to control the window; it defaults to the CLTFC era.

Skipped entirely when APIFOOTBALL_KEY is unset.

Matching (every run, ~10-12 requests): build the pool of every player API-FOOTBALL
lists for Charlotte FC in any configured season, then match each unverified ASA
player by name within that pool, falling back to a unique birth-date match.

Usage:
  python fetch_apifootball.py              # profiles (once) + uncached seasons
  python fetch_apifootball.py "Ben Bender"
  python fetch_apifootball.py --ids        # id matching only (~10-12 requests)
  python fetch_apifootball.py --profiles   # refresh every stored profile (1 req each)

Writes:
  data/tables/player_source_ids.json  (source "apifootball"; verified rows never changed)
  data/raw/apifootball.json           API-FOOTBALL id -> {id, profile, checked, seasons:[...]}
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
import unicodedata

import config
import source_ids

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

try:
    import requests
except ImportError:
    sys.exit("Missing deps. Run: pip install -r requirements.txt")

SEASONS = [
    s.strip() for s in os.environ.get("APIFOOTBALL_SEASONS", ",".join(config.SEASONS)).split(",")
    if s.strip()
]
# The free plan also allows only 10 requests/minute. At the old 1s delay the
# per-minute 429 arrived after ~18 requests and was mistaken for the daily limit.
DELAY = 6.5

session = requests.Session()
session.headers.update({"x-apisports-key": config.APIFOOTBALL_KEY})


class QuotaReached(Exception):
    """Raised when API-FOOTBALL reports the daily request limit is exhausted."""


def api_get(path: str, _retry: bool = True, **params) -> dict:
    time.sleep(DELAY)
    resp = session.get(f"{config.APIFOOTBALL_API}{path}", params=params, timeout=30)
    if resp.status_code == 429:
        # Per-minute limit (daily requests left) -> wait it out once; else daily.
        left = resp.headers.get("x-ratelimit-requests-remaining")
        if _retry and left is not None and left.isdigit() and int(left) > 0:
            print(f"    per-minute limit hit ({left} daily requests left); waiting 60s")
            time.sleep(60)
            return api_get(path, _retry=False, **params)
        raise QuotaReached("HTTP 429")
    resp.raise_for_status()
    body = resp.json()
    errors = body.get("errors")
    # API-FOOTBALL returns 200 with an errors object for quota/plan problems.
    if errors and (isinstance(errors, dict) and any("limit" in str(v).lower() for v in errors.values())):
        raise QuotaReached(str(errors))
    if errors:
        print(f"    api warning: {errors}")
    return body


def load(fname: str) -> dict:
    p = config.RAW_DIR / fname
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def save(fname: str, data) -> None:
    (config.RAW_DIR / fname).write_text(
        json.dumps(data, indent=2, ensure_ascii=False, sort_keys=True), encoding="utf-8"
    )


def norm_tokens(text: str | None) -> list[str]:
    ascii_ = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode().lower()
    return re.findall(r"[a-z]+", ascii_)


def cltfc_team_id() -> int | None:
    """API-FOOTBALL's Charlotte FC team id (APIFOOTBALL_CLTFC_TEAM overrides)."""
    if os.environ.get("APIFOOTBALL_CLTFC_TEAM"):
        return int(os.environ["APIFOOTBALL_CLTFC_TEAM"])
    body = api_get("/teams", search="Charlotte")
    for row in body.get("response") or []:
        t = row.get("team") or {}
        if t.get("country") == "USA" and norm_tokens(t.get("name")) in (["charlotte"], ["charlotte", "fc"]):
            return t.get("id")
    return None


def cltfc_pool(team_id: int) -> dict[str, dict]:
    """Every player API-FOOTBALL lists for Charlotte FC in any configured season.
    /players?team=&season= is paginated (~20 per page), so walk every page."""
    pool: dict[str, dict] = {}
    for season in SEASONS:
        page = 1
        while True:
            body = api_get("/players", team=team_id, season=season, page=page)
            if body.get("errors"):
                break  # e.g. a plan-restricted season
            for row in body.get("response") or []:
                p = row.get("player") or {}
                if p.get("id"):
                    pool[str(p["id"])] = p
            paging = body.get("paging") or {}
            if page >= int(paging.get("total") or 1):
                break
            page += 1
    return pool


def match_in_pool(name: str, born: str | None, pool: dict[str, dict]) -> tuple[dict | None, str | None]:
    """1) name: every token of the ASA name appears in the profile's names
          ("Alan Steven Franco" ~ "Alan Steven Franco Palma"); must be unique.
       2) birth date: the one pool player with the same birth date."""
    want = set(norm_tokens(name))
    named = [
        p for p in pool.values()
        if want and want <= set(norm_tokens(f"{p.get('firstname') or ''} {p.get('lastname') or ''} {p.get('name') or ''}"))
    ]
    if len(named) == 1:
        return named[0], "roster:name"
    if born:
        dated = [p for p in pool.values() if (p.get("birth") or {}).get("date") == born]
        if len(dated) == 1:
            return dated[0], "roster:dob"
    return None, None


def match_all(players, rows: list[dict], out: dict) -> None:
    """(Re)match every unverified player against the Charlotte FC pool."""
    team_id = cltfc_team_id()
    if not team_id:
        print("  Could not resolve Charlotte FC's API-FOOTBALL team id; skipping matching.")
        return
    pool = cltfc_pool(team_id)
    print(f"  Charlotte FC (team {team_id}): {len(pool)} players across seasons {SEASONS}")
    have = source_ids.index(rows, "apifootball")
    for pid, name, born in players:
        existing = have.get(pid)
        if existing and existing.get("verified"):
            continue
        best, method = match_in_pool(name, born, pool)
        if not best:
            if not existing:
                print(f"  {name}: no match in Charlotte FC pool")
            continue
        sid = str(best["id"])
        if existing and existing["source_player_id"] != sid:
            print(f"  {name}: id changed {existing['source_player_id']} -> {sid} ({method})")
        elif not existing:
            print(f"  {name}: matched {sid} ({method})")
        source_ids.upsert(rows, pid, "apifootball", sid, method)
        rec = out.setdefault(sid, {"id": int(sid), "seasons": [], "checked": []})
        rec.setdefault("profile", profile_fields(best))


def fetch_profile(pid: str) -> dict | None:
    body = api_get("/players/profiles", player=pid)
    rows = body.get("response") or []
    return rows[0].get("player") if rows else None


def profile_fields(p: dict) -> dict:
    """The raw profile fields we keep (API-FOOTBALL's own names/shape)."""
    keep = ("id", "name", "firstname", "lastname", "age", "birth", "nationality",
            "height", "weight", "number", "position", "photo")
    return {k: p.get(k) for k in keep}


def season_rows(pid: int, season: str) -> list[dict] | None:
    """Rows for one (player, season), or None if the API answered with an error
    (e.g. a plan-restricted season), so the pair stays eligible for a retry."""
    body = api_get("/players", id=pid, season=season)
    if body.get("errors"):
        return None
    rows = []
    for entry in body.get("response") or []:
        for st in entry.get("statistics") or []:
            games = st.get("games") or {}
            goals = st.get("goals") or {}
            rows.append(
                {
                    "season": int(season),
                    "team": (st.get("team") or {}).get("name"),
                    "league": (st.get("league") or {}).get("name"),
                    "country": (st.get("league") or {}).get("country"),
                    "apps": games.get("appearences"),
                    "minutes": games.get("minutes"),
                    "goals": goals.get("total"),
                    "assists": goals.get("assists"),
                }
            )
    return rows


def main() -> None:
    if not config.APIFOOTBALL_KEY:
        print("APIFOOTBALL_KEY not set — skipping API-FOOTBALL fetch.")
        sys.exit(0)

    args = sys.argv[1:]
    asa = json.loads((config.RAW_DIR / "asa_players.json").read_text(encoding="utf-8"))
    players = sorted({(str(r["player_id"]), r["player_name"], r.get("birth_date")) for r in asa},
                     key=lambda t: t[1])
    rows = source_ids.load()
    source_ids.seed_asa(rows)
    out = load("apifootball.json")

    try:
        if args != ["--profiles"]:
            print("API-FOOTBALL id matching (Charlotte FC pool -> name -> birth date)...")
            match_all(players, rows, out)
            source_ids.save(rows)
            save("apifootball.json", out)
        if args == ["--ids"]:
            print("API-FOOTBALL id matching complete.")
            return

        refresh = args == ["--profiles"]
        wanted = set() if refresh else set(args)
        mapped = source_ids.index(rows, "apifootball")
        print(f"API-FOOTBALL fetch for {len(mapped)} matched player(s), seasons {SEASONS}.")
        for pid, name, born in players:
            if wanted and name not in wanted:
                continue
            r = mapped.get(pid)
            if not r:
                continue
            sid = r["source_player_id"]
            rec = out.setdefault(sid, {"id": int(sid), "seasons": [], "checked": []})
            if refresh or not rec.get("profile"):
                p = fetch_profile(sid)
                if p:
                    rec["profile"] = profile_fields(p)
                save("apifootball.json", out)
            if refresh:
                continue
            # "checked" = seasons that got a clean answer, including empty ones
            # (didn't play that year). Without it, empty seasons were re-requested
            # every run and burned the 100/day quota on the same few players.
            checked = set(rec.setdefault("checked", []))
            checked |= {r["season"] for r in rec["seasons"]}
            for season in SEASONS:
                if int(season) in checked:
                    continue
                srows = season_rows(int(sid), season)
                if srows is None:
                    continue
                rec["seasons"].extend(srows)
                checked.add(int(season))
                rec["checked"] = sorted(checked)
                save("apifootball.json", out)
            print(f"  {name}: {len(rec['seasons'])} season rows total")
    except QuotaReached as q:
        print(f"  Daily quota reached ({q}); progress saved, will resume next run.")

    save("apifootball.json", out)
    print("API-FOOTBALL fetch complete.")


if __name__ == "__main__":
    main()
