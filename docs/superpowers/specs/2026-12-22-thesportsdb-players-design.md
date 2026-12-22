# TheSportsDB players table

**Why:** a seventh source for bios. The old import matched by name only (our Ben Bender was
a retired basketball player) and had stopped working: the free API key `3` was retired.

**Columns** (picked by the user): thesportsdb_id, name, birth_date, nationality, position,
height_cm, weight_kg, photo_url, status, espn_id, wikidata_id, apifootball_id,
transfermarkt_id. Left out on purpose: birth place, current team, shirt number, salary.

**Approaches:** (1) search every known spelling, confirm by birth date - *chosen*;
(2) squad list - the free API returns only 10 players; (3) paid key - not needed so far.

**Rules**
- A name match with a different birth date is reviewed only if the record is at Charlotte
  FC or shares an id with our player; otherwise it is a namesake and is skipped.
- Not a source list for the 2+ lists rule.
- `fetch_thesportsdb.py` (site bios, former teams, honours) follows the same links.
