"""FBref's season stats table from data/raw/fbref_stats.json.

One row per player, season, club and competition. FBref's roster pages group
cups into "Domestic cups" and "International cups" and do not split off
playoffs, so stage is null. Keyed by fbref_id. Zeros are null.
"""
from __future__ import annotations

import season_table

STATS = ("apps", "minutes", "goals", "assists", "goals_conceded", "clean_sheets")


def build(raw: dict) -> list[dict]:
    out = [
        season_table.row(STATS, r, fbref_id=pid, season=r["season"], team=r["team"],
                         competition=r["competition"], stage=None)
        for pid, rows in raw.items()
        for r in rows
    ]
    out = [r for r in out if any(r[s] for s in STATS)]
    return sorted(out, key=lambda r: (r["fbref_id"], r["season"], r["team"], r["competition"]))


def main() -> None:
    season_table.write("fbref", build(season_table.load_raw("fbref_stats.json")))


if __name__ == "__main__":
    main()
