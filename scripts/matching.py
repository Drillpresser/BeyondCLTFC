"""Shared player matching across sources.

A *candidate* is one source's record of a player on its Charlotte FC list:
  {"source", "source_player_id", "name", "birth_date", "alt_names": [...]}
(plus optional "alt_birth_dates", for a source that records more than one, and
"birth_year", for a source that only has the year)

Two candidates from different sources are the same person when:
  1. name: every word of the shorter name appears in the longer one
     (accents/case ignored: "Alan Franco" ~ "Alan Steven Franco Palma"),
     and their birth dates don't conflict (both present and different = no).
     A one-word name ("Kerwin") also needs matching birth dates.
     A year-only source needs the year: without it, a name is not enough.
  2. birth date (fallback): same birth date, and each is the only player with
     that date on its own source's list.

Grouping never puts two candidates from the same source in one group, and an
ambiguous fit (more than one group) is left unjoined rather than guessed.
"""
from __future__ import annotations

import re
import unicodedata
from collections import Counter


def tokens(text: str | None) -> frozenset[str]:
    ascii_ = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode().lower()
    return frozenset(re.findall(r"[a-z]+", ascii_))


def name_sets(c: dict) -> list[frozenset[str]]:
    return [t for t in (tokens(n) for n in [c.get("name"), *(c.get("alt_names") or [])]) if t]


def birth_dates(c: dict) -> set[str]:
    return {d for d in [c.get("birth_date"), *(c.get("alt_birth_dates") or [])] if d}


def dob_conflict(a: dict, b: dict) -> bool:
    x, y = birth_dates(a), birth_dates(b)
    for c, dates in ((a, y), (b, x)):
        if c.get("birth_year") and dates and str(c["birth_year"]) not in {d[:4] for d in dates}:
            return True
    return bool(x and y and not x & y)


def name_match(a: dict, b: dict) -> bool:
    if dob_conflict(a, b) or any("birth_year" in c and not c["birth_year"] for c in (a, b)):
        return False
    for x in name_sets(a):
        for y in name_sets(b):
            small, big = (x, y) if len(x) <= len(y) else (y, x)
            if small <= big:
                if len(small) > 1 or birth_dates(a) & birth_dates(b):
                    return True
    return False


class Grouper:
    """Incrementally groups candidates. Seed with known groups (existing players
    and their linked records), then add unlinked candidates."""

    def __init__(self) -> None:
        self.groups: list[dict] = []  # {"key": player_id|None, "members": [cand], "method": {...}}

    def seed(self, key: str, members: list[dict]) -> None:
        self.groups.append({"key": key, "members": list(members), "methods": {}})

    def _fits(self, g: dict, c: dict) -> bool:
        """No record from this source yet, and c's birth date isn't at odds with
        every date the group has (a member without a date can't vouch for it)."""
        dates = {"alt_birth_dates": [d for m in g["members"] for d in birth_dates(m)]}
        return all(m["source"] != c["source"] for m in g["members"]) and not dob_conflict(c, dates)

    def add_by_name(self, c: dict) -> str:
        """Join the single group whose members name-match c; else start a new
        group. Returns "joined", "new" or "ambiguous"."""
        hits = [g for g in self.groups if self._fits(g, c) and any(name_match(c, m) for m in g["members"])]
        if len(hits) > 1 and (birth_dates(c) or c.get("birth_year")):
            # An existing player it agrees with beats records still in review.
            hits = [g for g in hits if g["key"]] or hits
        if len(hits) == 1:
            hits[0]["members"].append(c)
            hits[0]["methods"][(c["source"], c["source_player_id"])] = "match:name"
            return "joined"
        self.groups.append({"key": None, "members": [c], "methods": {}, "ambiguous": len(hits) > 1})
        return "ambiguous" if hits else "new"

    def merge_by_dob(self, lists: dict[str, list[dict]]) -> None:
        """Fallback: attach lone new candidates to a group by a birth date that
        is unique on both sides' source lists."""
        unique = {src: {d for d, n in Counter(c.get("birth_date") for c in cands if c.get("birth_date")).items() if n == 1}
                  for src, cands in lists.items()}
        for g in [g for g in self.groups if g["key"] is None and len(g["members"]) == 1 and not g.get("ambiguous")]:
            c = g["members"][0]
            dob = c.get("birth_date")
            if not dob or dob not in unique.get(c["source"], set()):
                continue
            hits = [
                h for h in self.groups
                if h is not g and self._fits(h, c)
                and any(m.get("birth_date") == dob and dob in unique.get(m["source"], set()) for m in h["members"])
            ]
            if len(hits) == 1:
                hits[0]["members"].append(c)
                hits[0]["methods"][(c["source"], c["source_player_id"])] = "match:dob"
                self.groups.remove(g)
