# players_combined

**Goal:** one row per player with the best value for each field, keyed on our player_id.

**Approaches:** (A, picked) fill-only: a value, once set, is never changed; runs add new
players and fill blanks. (B) recompute on every refresh plus an overrides file: more
moving parts for facts that don't change.

- `table_players_combined.py` -> `data/tables/players_combined.json`:
  player_id, name, birth_date, nationality, position, height_cm, weight_kg, photo_url
- name: ours. birth_date, nationality, position: majority of the sources.
  height, weight: median. photo: first of Transfermarkt, TheSportsDB, API-FOOTBALL, ESPN, Wikidata.
- Ties: birth_date falls back to our registry's; nationality to Wikidata's country for
  sport. Still tied: left blank and printed.
- To correct a value, edit the file. To recompute one, set it to null and run the script.
