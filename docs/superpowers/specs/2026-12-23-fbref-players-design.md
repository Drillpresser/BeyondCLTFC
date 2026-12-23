# FBref players table

**Goal:** a `players_fbref.json` staging table, and FBref's own ids in `player_ids.json`.

**Approaches:** (A, picked) import roster pages saved by hand in a browser;
(B) save every player page (80+), too much work for fields we have;
(C) only the ids from Wikidata, no FBref data. Automated reads are out: FBref
403s GitHub and the home server, and we don't want to get blocked.

- `import_fbref_rosters.py <saved pages>` -> `data/raw/fbref_rosters.json`, keyed by
  season (read from the page itself). Only extracted fields are kept, not the pages.
  Run by hand when the roster changes; never in the weekly pipeline.
- Columns: `fbref_id, name, position, birth_year, nationality`. Left out by choice:
  foot, birth_place, Charlotte FC seasons.
- `nationality`: FBref shows one of Nationality / National Team / Youth National Team.
- FBref has no full birth date. Matching in `reconcile.py`: the FBref id on the
  player's linked Wikidata record first, then name + birth year. No birth year means
  a name alone is not enough: it goes to review.
- Counts as a source list for the 2+ lists rule.
- `player_ids.fbref_id`: the matched FBref link, else the Wikidata record's id.
- `fetch_fbref.py` (blocked scraper, never saved a row) is removed.
