"""Shared bits of the per-source season tables (data/tables/player_seasons_<source>.json).

A zero is written as null: sources send 0 for stats they never tracked, so a
blank can be filled from another source later.
"""
from __future__ import annotations

import json
import re

import config
from table_players_asa import TABLES_DIR


def row(stats: tuple[str, ...], values: dict, **keys) -> dict:
    return {**keys, **{s: values.get(s) or None for s in stats}}


def split_season(label: str) -> str | None:
    """"2024" or "2024-25" from the start of a season label."""
    m = re.match(r"(\d{4})(?:\s*[-–/]\s*(\d{2,4}))?", label or "")
    if not m:
        return None
    # The end year comes from the start year, which survives typos like 2019–10.
    return f"{m[1]}-{(int(m[1]) + 1) % 100:02d}" if m[2] else m[1]


def load_raw(name: str):
    return json.loads((config.RAW_DIR / name).read_text(encoding="utf-8"))


def write(source: str, rows: list[dict]) -> None:
    TABLES_DIR.mkdir(parents=True, exist_ok=True)
    path = TABLES_DIR / f"player_seasons_{source}.json"
    path.write_text(json.dumps(rows, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"  wrote {path.relative_to(config.ROOT)} ({len(rows)} rows)")
