# Transfermarkt players table

**Why:** a fifth source for bios and Charlotte FC roster membership, without getting
the home IP blocked again (it was 403'd after ~12 player pages).

**Goal:** `data/tables/players_transfermarkt.json`, one row per player on any Charlotte FC
squad list: transfermarkt_id, name, birth_date, nationality (list), height_cm, foot,
position, photo_url, joined_on, signed_from. Linked to our p-ids by `reconcile.py`.

**Non-goals:** profiles, career stats, market values; fixing `fetch_transfermarkt.py`.

**Approaches:** (1) squad lists only, one request per season - *chosen*; (2) squad lists +
~87 profile pages - more fields, block risk; (3) screenshots - same page loads, plus
reading errors.

**Design**
- `fetch_transfermarkt_squads.py` -> `data/raw/transfermarkt_squads.json`, keyed by MLS
  season. Transfermarkt's season id is one behind (its 2021 = MLS 2022).
- Past seasons are fetched once; each run re-fetches only the current one (1 request).
- First failure stops the run: no retry, last good data kept.
- Runs weekly, independent of `ENABLE_TRANSFERMARKT` (career stats stay opt-in).
- Newest squad list wins per field; blanks fall back to older lists.
- Counts as a source list in `reconcile.py`, so the 2+ lists rule applies.
- Seeded from the six lists sampled 2026-12-22.
- 2026-12-23: foot, joined_on and signed_from dropped from the table (no other source has them).
  They stay in the raw file.
