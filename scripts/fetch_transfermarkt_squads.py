"""Fetch Charlotte FC's season squad lists from Transfermarkt.

Uses the self-hosted felipeall/transfermarkt-api (TRANSFERMARKT_API). Kept to as
few requests as possible, because Transfermarkt blocked the home IP after ~12
player pages: one request per season, past seasons fetched once and then kept, so
a normal run makes a single request (the current squad). The first failure ends
the run with no retry, leaving the saved data as it was.

Writes data/raw/transfermarkt_squads.json: MLS season -> squad (API records).
"""
from __future__ import annotations

import json
import sys
import time

import config

try:
    import requests
except ImportError:
    sys.exit("Missing deps. Run: pip install -r requirements.txt")

FNAME = "transfermarkt_squads.json"
DELAY = 5  # seconds between seasons on a first run


def seasons() -> list[int]:
    return list(range(config.CLUB_FIRST_SEASON, config.TRANSFERMARKT_LATEST_SEASON + 1))


def get_squad(season: int) -> list[dict]:
    """One MLS season's squad. Transfermarkt's season id is one behind."""
    club = config.TRANSFERMARKT_CLUB_ID
    resp = requests.get(f"{config.TRANSFERMARKT_API}/clubs/{club}/players",
                        params={"season_id": season - 1}, timeout=60)
    resp.raise_for_status()
    data = resp.json()
    if str(data.get("id")) != club or not data.get("players"):
        raise ValueError("no squad in the reply")
    return data["players"]


def main() -> None:
    path = config.RAW_DIR / FNAME
    squads = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    current = seasons()[-1]
    todo = [s for s in seasons() if s == current or str(s) not in squads]
    for i, season in enumerate(todo):
        if i:
            time.sleep(DELAY)
        try:
            squads[str(season)] = get_squad(season)
        except Exception as exc:  # noqa: BLE001 - any failure means stop asking
            sys.exit(f"  {season}: {exc}; stopping, saved squads kept")
        path.write_text(json.dumps(squads, indent=2, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")
        print(f"  {season}: {len(squads[str(season)])} players")


if __name__ == "__main__":
    main()
