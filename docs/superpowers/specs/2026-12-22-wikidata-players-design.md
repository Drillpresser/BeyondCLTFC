# Wikidata players table

**Why:** a sixth source for bios, and a crosswalk to other sites' player ids. The old
import searched by name and matched some players to the wrong person.

**Finding players** (decided by the user)
1. Everyone whose Wikidata teams include Charlotte FC (Q78944434).
2. Anyone still missing: a name match among footballers, confirmed by birth date.

**Columns:** wikidata_id, name, birth_date, nationality (Wikidata's "country for sport"),
position, height_cm, photo_url, transfermarkt_id, fbref_id, mls_id, sofascore_id, espn_id.

**Approaches:** (1) membership, then name + birth date - *chosen*; (2) Transfermarkt id
lookup - exact, but ties one source to another; (3) name search - what went wrong before.

**Rules**
- Membership counts as a Charlotte FC list in `reconcile.py`; players found by step 2 are
  linked only, because Wikidata doesn't say they played here.
- Values are stored as Wikidata has them, even when other sources disagree.
- `fetch_wikidata.py` (site bios, club history) uses these links and never searches.
- Query service only, a few requests a run; a failed run keeps the last good data.
