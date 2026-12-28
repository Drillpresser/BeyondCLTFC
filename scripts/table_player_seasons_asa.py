"""American Soccer Analysis's season stats table from data/raw/asa_player_xgoals.json.

One MLS row per player, season and club (regular season and playoffs together,
so stage is null). ASA gives no appearance count. Keyed by asa_id. Zeros are null.
"""
from __future__ import annotations

import season_table

STATS = ("minutes", "shots", "shots_on_target", "goals", "assists", "key_passes")


def build(raw: list, teams: list) -> list[dict]:
    names = {t["team_id"]: t["team_name"] for t in teams}
    out = [
        season_table.row(
            STATS, {**r, "minutes": r.get("minutes_played"), "assists": r.get("primary_assists")},
            asa_id=r["player_id"], season=str(r["season_name"]),
            team=names.get(r["team_id"], r["team_id"]), competition="MLS", stage=None)
        for r in raw
    ]
    out = [r for r in out if any(r[s] for s in STATS)]
    return sorted(out, key=lambda r: (r["asa_id"], r["season"], r["team"]))


def main() -> None:
    season_table.write("asa", build(season_table.load_raw("asa_player_xgoals.json"),
                                    season_table.load_raw("asa_teams.json")))


if __name__ == "__main__":
    main()
