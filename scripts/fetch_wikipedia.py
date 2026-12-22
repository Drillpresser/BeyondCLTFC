"""Scrape cross-league career stats from Wikipedia "Career statistics" tables.

Wikipedia is our before/after context source: server-rendered, ToS-clean (CC
BY-SA + public MediaWiki API), no anti-bot layer, and it carries per-season
club/league/appearances/goals across a player's whole career — including the
European/Liga MX seasons that ASA (MLS-only) can't see.

Pipeline per player:
  1. Resolve the Wikipedia page title via the MediaWiki search API (handles
     disambiguation like "(footballer, born 1990)"). Cached to disk.
  2. Fetch the article and parse the club career-stats table into one row per
     (season, club, competition).

Usage:
  python fetch_wikipedia.py                       # all CLTFC players (asa_players.json)
  python fetch_wikipedia.py "Ashley Westwood"     # just these (testing)

Also saves the "List of Charlotte FC players" article (name, position, country,
page title) as data/raw/wikipedia_list.json. Raw wikitext (?action=raw) is used
because the MediaWiki API rate-limits shared cloud IPs.

Writes:
  data/raw/wikipedia_list.json      [{wiki_title, name, position, country}]
  data/raw/wikipedia_titles.json    name -> resolved page title (persistent cache)
  data/raw/wikipedia_careers.json   name -> [season rows]
"""
from __future__ import annotations

import io
import json
import re
import sys
import time
import unicodedata

import config

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

try:
    import pandas as pd
    from curl_cffi import requests as _http

    def _session():
        return _http.Session(impersonate="chrome")
except ImportError:
    try:
        import pandas as pd
        import requests as _http

        def _session():
            return _http.Session()
    except ImportError:
        sys.exit("Missing deps. Run: pip install -r requirements.txt")

YEAR_RE = re.compile(r"(\d{4})")
FOOTNOTE_RE = re.compile(r"\[[^\]]*\]")

session = _session()
session.headers.update({"User-Agent": config.WIKI_USER_AGENT})


def polite_get(url: str, **kwargs):
    time.sleep(config.WIKI_DELAY_SECONDS)
    resp = session.get(url, timeout=30, **kwargs)
    resp.raise_for_status()
    return resp


def _name_words(s: str) -> list[str]:
    """Lowercase ASCII words, accents stripped, "(footballer, born 1998)" dropped."""
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    return re.findall(r"[a-z]+", re.sub(r"\(.*?\)", " ", s.lower()))


def title_matches(name: str, title: str | None) -> bool:
    """Is this article plausibly about this player?

    The surname must appear in the title and the first names must be compatible
    (either a prefix of the other: Chris/Christopher, Will/William). Without this
    the top search hit was taken blindly and landed on "Charlotte FC",
    "A.F.C. Richmond" or a different Nuno Santo.
    """
    n, t = _name_words(name), _name_words(title or "")
    if not n or not t or n[-1] not in t:
        return False
    if len(n) == 1:  # mononym
        return True
    first = n[0]
    return any(
        len(w) >= 3 and (w.startswith(first) or first.startswith(w)) for w in t if w != n[-1]
    )


def is_disambiguation(title: str) -> bool:
    resp = polite_get(
        config.WIKI_API,
        params={
            "action": "query",
            "prop": "pageprops",
            "ppprop": "disambiguation",
            "titles": title,
            "redirects": 1,
            "format": "json",
            "formatversion": 2,
        },
    )
    pages = resp.json().get("query", {}).get("pages", [])
    return any("disambiguation" in (p.get("pageprops") or {}) for p in pages)


def resolve_title(name: str, cache: dict) -> str | None:
    """Find the Wikipedia article title for a player via the search API.

    Cached titles are reused only if they still pass title_matches(); unresolved
    names (None) are retried each run, since young players gain articles.
    """
    if title_matches(name, cache.get(name)):
        return cache[name]
    print(f"  resolving '{name}'...")
    resp = polite_get(
        config.WIKI_API,
        params={
            "action": "query",
            "list": "search",
            "srsearch": f"{name} footballer soccer",
            "srlimit": 10,
            "format": "json",
            "formatversion": 2,
        },
    )
    hits = resp.json().get("query", {}).get("search", [])
    title = next(
        (
            h["title"]
            for h in hits
            if title_matches(name, h["title"]) and not is_disambiguation(h["title"])
        ),
        None,
    )
    cache[name] = title
    print(f"    -> {title}")
    return title


def is_disambiguation_html(html: str) -> bool:
    return 'id="disambigbox"' in html or "dmbox-disambig" in html


def flatten_columns(df: pd.DataFrame) -> list[str]:
    cols = []
    for col in df.columns:
        parts = col if isinstance(col, tuple) else (col,)
        seen, out = set(), []
        for p in parts:
            p = str(p).strip()
            if p and not p.startswith("Unnamed") and p not in seen:
                seen.add(p)
                out.append(p)
        cols.append(" ".join(out))
    return cols


def to_int(val):
    if val is None or (isinstance(val, float) and pd.isna(val)):
        return None
    s = FOOTNOTE_RE.sub("", str(val)).strip()
    s = re.sub(r"[^\d]", "", s)
    return int(s) if s else None


def find_career_table(html: str) -> pd.DataFrame | None:
    """Pick the club career-stats table: has Club + Season + League Apps/Goals."""
    try:
        tables = pd.read_html(io.StringIO(html))
    except ValueError:
        return None
    for raw in tables:
        df = raw.copy()
        df.columns = flatten_columns(df)
        joined = " ".join(df.columns).lower()
        if "club" in joined and "season" in joined and "league apps" in joined:
            return df
    return None


def parse_career(html: str) -> list[dict]:
    df = find_career_table(html)
    if df is None:
        return []

    def col(pred):
        return next((c for c in df.columns if pred(c)), None)

    club_c = col(lambda c: c == "Club") or col(lambda c: c.endswith("Club"))
    season_c = col(lambda c: c == "Season") or col(lambda c: c.endswith("Season"))
    div_c = col(lambda c: c.endswith("Division"))
    la_c = col(lambda c: c == "League Apps")
    lg_c = col(lambda c: c == "League Goals")
    ta_c = col(lambda c: c == "Total Apps")
    tg_c = col(lambda c: c == "Total Goals")
    if not (club_c and season_c and la_c):
        return []

    # Wikipedia uses rowspans for the club column -> NaN on continuation rows.
    df[club_c] = df[club_c].ffill()

    rows = []
    for _, r in df.iterrows():
        season = FOOTNOTE_RE.sub("", str(r.get(season_c, ""))).strip()
        club = str(r.get(club_c, "")).strip()
        # skip subtotal / career-total rows
        if not season or season.lower().startswith("total") or "career" in season.lower():
            continue
        if club.lower() in ("total", "career total"):
            continue
        m = YEAR_RE.search(season)
        if not m:
            continue
        rows.append(
            {
                "season": season,
                "year": int(m.group(1)),
                "club": club,
                "division": str(r.get(div_c, "")).strip() if div_c else "",
                "league_apps": to_int(r.get(la_c)),
                "league_goals": to_int(r.get(lg_c)),
                "total_apps": to_int(r.get(ta_c)) if ta_c else None,
                "total_goals": to_int(r.get(tg_c)) if tg_c else None,
            }
        )
    return rows


LIST_TITLE = "List of Charlotte FC players"
SORTNAME_RE = re.compile(r"\{\{sortname\|([^|}]*)\|([^|}]*)((?:\|[^}]*)?)\}\}")
FLAG_RE = re.compile(r"\{\{flag(?:icon)?\|([^|}]+)")
POS_RE = re.compile(r"\[\[[^\]|]*\|(GK|DF|MF|FW)\]\]|\b(GK|DF|MF|FW)\b")


def parse_player_list(wikitext: str) -> list[dict]:
    """Rows of the outfield + goalkeeper tables. Goalkeepers have no position column."""
    rows, section = [], None
    for line in wikitext.splitlines():
        if line.startswith("=="):
            low = line.lower()
            section = "GK" if "goalkeeper" in low else "outfield" if "outfield" in low else None
            continue
        if not section or not line.startswith("|") or line.startswith(("|-", "|}")):
            continue
        m = SORTNAME_RE.search(line)
        if not m:
            continue
        first, last, extra = m.group(1).strip(), m.group(2).strip(), m.group(3)
        name = f"{first} {last}".strip()
        title = name
        for arg in filter(None, extra.split("|")):
            if arg.startswith("dab="):
                title = f"{name} ({arg[4:].strip()})"
            elif "=" not in arg:
                title = arg.strip()
        cells = line[m.end():].split("||")
        pos = "GK"
        if section == "outfield":
            pm = POS_RE.search(cells[1] if len(cells) > 1 else "")
            pos = (pm.group(1) or pm.group(2)) if pm else None
        fm = FLAG_RE.search(line)
        rows.append(
            {
                "wiki_title": title,
                "name": name,
                "position": pos,
                "country": fm.group(1).strip() if fm else None,
            }
        )
    return rows


def fetch_player_list() -> list[dict]:
    resp = polite_get(config.WIKI_PAGE + LIST_TITLE.replace(" ", "_"), params={"action": "raw"})
    rows = parse_player_list(resp.text)
    if not rows:
        raise RuntimeError(f"No players parsed from '{LIST_TITLE}' — page layout changed?")
    return rows


def load_cache(fname: str) -> dict:
    path = config.RAW_DIR / fname
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def save(fname: str, data) -> None:
    (config.RAW_DIR / fname).write_text(
        json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8"
    )


def player_names_from_asa() -> list[str]:
    path = config.RAW_DIR / "asa_players.json"
    if not path.exists():
        sys.exit("Run fetch_asa.py first (need data/raw/asa_players.json).")
    rows = json.loads(path.read_text(encoding="utf-8"))
    return sorted(r["player_name"] for r in rows if r.get("player_name"))


def main() -> None:
    if not sys.argv[1:]:
        try:
            plist = fetch_player_list()
            save("wikipedia_list.json", plist)
            print(f"'{LIST_TITLE}': {len(plist)} players")
        except Exception as exc:  # noqa: BLE001
            print(f"  error reading '{LIST_TITLE}': {exc}")

    names = sys.argv[1:] or player_names_from_asa()
    print(f"Wikipedia career scrape for {len(names)} player(s).")

    titles = load_cache("wikipedia_titles.json")
    careers = load_cache("wikipedia_careers.json")

    for name in names:
        try:
            title = resolve_title(name, titles)
            if not title:
                careers[name] = []
                continue
            resp = polite_get(config.WIKI_PAGE + title.replace(" ", "_"))
            if is_disambiguation_html(resp.text):
                # Cached before title checks existed (e.g. "William Cleary"): re-resolve.
                titles.pop(name, None)
                title = resolve_title(name, titles)
                if not title:
                    careers[name] = []
                    continue
                resp = polite_get(config.WIKI_PAGE + title.replace(" ", "_"))
            rows = parse_career(resp.text)
            careers[name] = rows
            print(f"    {len(rows)} season rows")
        except Exception as exc:  # noqa: BLE001
            print(f"    error for '{name}': {exc}")
        finally:
            save("wikipedia_titles.json", titles)
            save("wikipedia_careers.json", careers)

    print("Wikipedia career scrape complete.")


if __name__ == "__main__":
    main()
