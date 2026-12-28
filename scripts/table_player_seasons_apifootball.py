"""API-FOOTBALL's season stats table from data/raw/apifootball.json.

One row per player, season, club and competition (national teams and friendlies
are left out). The source does not split regular season from playoffs, so stage
is null. Keyed by apifootball_id. Zeros are null (season_table.py).

API-FOOTBALL does not flag national teams, so a team is national when ESPN calls
a team of that name national (under-age suffix ignored).
"""
from __future__ import annotations

import re

import season_table

STATS = ("apps", "minutes", "goals", "assists")


def plain(team: str | None) -> str:
    name = re.sub(r"\s+U\d+$", "", team or "")
    return "United States" if name == "USA" else name


def national_teams(espn: dict) -> set[str]:
    return {plain(r["team"]) for rec in espn.values() for r in rec.get("seasons") or []
            if r.get("national")}


def build(raw: dict, national: set[str]) -> list[dict]:
    out = [
        season_table.row(STATS, r, apifootball_id=pid, season=str(r["season"]), team=r["team"],
                         competition=r["league"], stage=None)
        for pid, rec in raw.items()
        for r in rec.get("seasons") or []
        if "riendl" not in (r.get("league") or "") and plain(r["team"]) not in national
    ]
    out = [r for r in out if any(r[s] for s in STATS)]
    return sorted(out, key=lambda r: (int(r["apifootball_id"]), r["season"], r["competition"] or "",
                                      r["team"] or ""))


def main() -> None:
    national = national_teams(season_table.load_raw("espn.json"))
    season_table.write("apifootball", build(season_table.load_raw("apifootball.json"), national))


if __name__ == "__main__":
    main()
