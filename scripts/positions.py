"""One set of position codes for every players_* table: GK, DF, MF, FW.

Wingers and attacking midfielders count as MF. A source that lists several
positions resolves to the most common code, the first listed on a tie. FBref's
detail wins over its broad codes: "FW-MF (AM-WM)" is MF, "DF-MF (FB, left)" is DF.
An unknown label raises, so a new one is added here on purpose.
"""
from __future__ import annotations

import re
from collections import Counter

LABELS = {
    "GK": ("gk", "goalkeeper"),
    "DF": ("df", "defender", "defense", "defence", "left back", "right back", "centre back", "center back",
           "full back", "stopper", "cb", "fb"),
    "MF": ("mf", "midfielder", "midfield", "central midfield", "central midfielder", "attacking midfield",
           "attacking midfielder", "defensive midfield", "defensive midfielder", "winger", "left winger",
           "right winger", "left wing", "right wing", "wing half", "cdm", "cam", "ml", "mr", "am", "cm", "dm", "wm"),
    "FW": ("fw", "forward", "striker", "attacker", "centre forward", "center forward"),
}
CODES = {label: code for code, labels in LABELS.items() for label in labels}
NOT_PLAYING = {"manager"}  # TheSportsDB's label for a player who now coaches


def code(label: str) -> str | None:
    key = " ".join(label.lower().replace("-", " ").split())
    if key in NOT_PLAYING:
        return None
    if key not in CODES:
        raise ValueError(f"Unmapped position: {label!r} — add it to positions.py")
    return CODES[key]


def position(value: str | list[str] | None) -> str | None:
    if not value:
        return None
    if isinstance(value, str):
        # FBref: "MF", "FW-MF", "DF-MF (CB-FB, left)"
        if m := re.fullmatch(r"([A-Z]{2}(?:-[A-Z]{2})*)(?: \(([A-Z-]+)(?:, \w+)?\))?", value):
            value = (m[2] or m[1]).split("-")
            if not m[2]:
                value = value[:1]
        else:
            value = [value]
    codes = [c for c in map(code, value) if c]
    return Counter(codes).most_common(1)[0][0] if codes else None
