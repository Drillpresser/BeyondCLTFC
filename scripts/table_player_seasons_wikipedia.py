"""Wikipedia's season stats table from data/raw/wikipedia_careers.json.

One row per player, season, club and league. apps/goals are league matches;
total_apps/total_goals include cups. Keyed by wiki_title. Zeros are null.
"""
from __future__ import annotations

import season_table

STATS = ("apps", "goals", "total_apps", "total_goals")


def build(careers: dict, titles: dict) -> list[dict]:
    out = [
        season_table.row(
            STATS, {**r, "apps": r.get("league_apps"), "goals": r.get("league_goals")},
            wiki_title=titles.get(name, name), season=season_table.split_season(r["season"]),
            team=r["club"], competition=r.get("division") or None, stage=None)
        for name, rows in careers.items()
        for r in rows
    ]
    out = [r for r in out if any(r[s] for s in STATS)]
    return sorted(out, key=lambda r: (r["wiki_title"], r["season"], r["team"], r["competition"] or ""))


def main() -> None:
    season_table.write("wikipedia", build(season_table.load_raw("wikipedia_careers.json"),
                                          season_table.load_raw("wikipedia_titles.json")))


if __name__ == "__main__":
    main()
