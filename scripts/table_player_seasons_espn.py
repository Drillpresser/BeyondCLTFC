"""Build ESPN's season stats table from data/raw/espn.json.

One row per player, season, club, competition and stage (club football only:
national teams and friendlies are left out).

- season: "2024", or "2024-25" for split-year competitions.
- stage: "regular" or "playoffs" in leagues; null in cups, whose rounds are summed.
- A stat ESPN does not send is null.
- Keyed by espn_id only; data/tables/player_source_ids.json links it to our player_id.

Writes data/tables/player_seasons_espn.json (sorted, byte-stable).
"""
from __future__ import annotations

import json
import re

import config
from table_players_asa import TABLES_DIR

STATS = (
    "apps", "starts", "minutes", "yellow_cards", "red_cards", "second_yellow_cards",
    "fouls_committed", "fouls_suffered", "duels_won", "duels_lost", "touches",
    "accurate_passes", "inaccurate_passes", "goals", "assists", "shots_on_target",
    "shots_off_target", "tackles", "saves", "clean_sheets", "goals_conceded",
)
REGULAR = "Regular Season"


def season_of(row: dict) -> str:
    m = re.match(r"(\d{4})(?:[-/](\d{2}))?\b", row.get("season_label") or "")
    if not m:
        return str(row["season"])
    return f"{m[1]}-{m[2]}" if m[2] else m[1]


def build(raw: dict) -> list[dict]:
    # Rows without a "national" flag predate this table; refetching adds it.
    seasons = [
        (eid, r)
        for eid, rec in raw.items()
        for r in rec.get("seasons") or []
        if "national" in r
    ]
    leagues = {r["league_slug"] for _, r in seasons if r.get("stage") == REGULAR}
    out: dict[tuple, dict] = {}
    for eid, r in seasons:
        if r["national"] or "friendly" in r["league_slug"]:
            continue
        stage = None
        if r["league_slug"] in leagues:
            stage = "regular" if r.get("stage") == REGULAR else "playoffs"
        key = (eid, season_of(r), r.get("team"), r["league"], stage)
        row = out.setdefault(
            key,
            {"espn_id": eid, "season": key[1], "team": key[2], "competition": key[3],
             "stage": stage, **dict.fromkeys(STATS)},
        )
        for s in STATS:
            if r.get(s) is not None:
                row[s] = (row[s] or 0) + r[s]
    return sorted(
        out.values(),
        key=lambda r: (int(r["espn_id"]), r["season"], r["competition"],
                       r["stage"] == "playoffs", r["team"] or ""),
    )


def main() -> None:
    rows = build(json.loads((config.RAW_DIR / "espn.json").read_text(encoding="utf-8")))
    TABLES_DIR.mkdir(parents=True, exist_ok=True)
    path = TABLES_DIR / "player_seasons_espn.json"
    path.write_text(json.dumps(rows, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"  wrote {path.relative_to(config.ROOT)} ({len(rows)} rows)")


if __name__ == "__main__":
    main()
