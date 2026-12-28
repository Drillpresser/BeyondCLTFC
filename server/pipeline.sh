#!/usr/bin/env bash
# Runs inside the pipeline container (cwd /repo/scripts). Mirrors the steps of
# .github/workflows/update-data.yml: ASA + Wikipedia + build are required, every
# other source is best-effort so one flaky source never blocks a refresh.
set -uo pipefail

required() {
  echo "=== $1"
  python "$1" || { echo "!!! required step $1 failed"; exit 1; }
}

optional() {
  echo "=== $1"
  python "$1" || echo "--- $1 failed (best-effort, continuing)"
}

required fetch_asa.py
required fetch_wikipedia.py

# The API container takes a few seconds to come up; don't burn the fetches on it.
for _ in $(seq 1 30); do
  python -c "import requests,os; requests.get(os.environ['TRANSFERMARKT_API'], timeout=3)" 2>/dev/null && break
  sleep 2
done
# Squad lists: one request a week (the current squad), so always on.
optional fetch_transfermarkt_squads.py

# Transfermarkt career stats are opt-in (ENABLE_TRANSFERMARKT=1 in ~/.config/beyondcltfc.env).
# In testing (2026-09-28) the API's stats endpoint returned no rows, and
# Transfermarkt 403'd the home IP after ~12 players — a block that also hits
# normal browsing from the house. Its raw file is left as-is when skipped.
if [ "${ENABLE_TRANSFERMARKT:-0}" = 1 ]; then
  optional fetch_transfermarkt.py
else
  echo "=== fetch_transfermarkt.py skipped (ENABLE_TRANSFERMARKT!=1)"
fi
# FBref blocks automated reads, so its roster pages are saved by hand and imported
# with import_fbref_rosters.py; nothing here requests them.
optional fetch_wikidata_players.py
optional fetch_thesportsdb_players.py
optional fetch_thesportsdb.py
optional fetch_apifootball.py
optional fetch_worldfootball.py
optional fetch_espn.py

# Decide who is a player from every source's Charlotte FC list (2+ lists ->
# added; 1 list -> data/tables/player_review.json for review).
optional reconcile.py

# Site bios + club history; uses the links reconcile.py just made.
optional fetch_wikidata.py

required build_players.py

# Staging tables (data/tables/) for the piece-by-piece rebuild.
optional table_players_asa.py
optional table_players_espn.py
optional table_player_seasons_espn.py
optional table_player_seasons_asa.py
optional table_player_seasons_apifootball.py
optional table_player_seasons_wikipedia.py
optional table_player_seasons_fbref.py
optional table_player_seasons_transfermarkt.py
optional table_players_apifootball.py
optional table_players_wikipedia.py
optional table_players_transfermarkt.py
optional table_players_wikidata.py
optional table_players_thesportsdb.py
optional table_players_fbref.py
optional table_player_ids.py
# Fill-only: adds new players and fills blanks, never changes a set value.
optional table_players_combined.py
