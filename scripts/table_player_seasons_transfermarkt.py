"""Transfermarkt's season stats table from data/raw/transfermarkt_stats.json.

One row per player, season, club, competition and stage (national teams and
friendlies are left out, as are rows with no season). "X Playoffs" / "X Cup Playoffs" is competition X,
stage "playoffs". Keyed by transfermarkt_id. Zeros are null.
"""
from __future__ import annotations

import re

import season_table
from table_player_seasons_apifootball import national_teams, plain

STATS = ("apps", "minutes", "goals", "assists", "yellow_cards", "second_yellow_cards",
         "red_cards", "goals_conceded", "clean_sheets")
PLAYOFFS = re.compile(r"(?: Cup)? Playoffs$")


def build(raw: dict, national: set[str]) -> list[dict]:
    with_playoffs = {PLAYOFFS.sub("", r["competition"]) for rows in raw.values() for r in rows
                     if PLAYOFFS.search(r["competition"])}
    out = []
    for pid, rows in raw.items():
        for r in rows:
            if r["season"] == "-" or "riendl" in r["competition"] or plain(r["club"]) in national:
                continue
            name = PLAYOFFS.sub("", r["competition"])
            stage = "playoffs" if name != r["competition"] else "regular" if name in with_playoffs else None
            out.append(season_table.row(STATS, r, transfermarkt_id=pid, season=r["season"],
                                        team=r["club"], competition=name, stage=stage))
    out = [r for r in out if any(r[s] for s in STATS)]
    return sorted(out, key=lambda r: (int(r["transfermarkt_id"]), r["season"], r["competition"],
                                      r["stage"] == "playoffs", r["team"]))


def main() -> None:
    national = national_teams(season_table.load_raw("espn.json"))
    season_table.write("transfermarkt", build(season_table.load_raw("transfermarkt_stats.json"), national))


if __name__ == "__main__":
    main()
