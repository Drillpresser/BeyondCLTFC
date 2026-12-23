# BeyondCLTFC

Tracks Charlotte FC (MLS) players and their career stats, with a focus on comparing
each player's performance **before**, **during**, and **after** their stint with the club.

## How it works

This project uses the "git scraping" pattern: a weekly cron job on a home server ([`server/`](server/)) runs the Python
fetch scripts, writes the results as JSON into [`data/`](data/), and commits them back to
the repo. GitHub Pages then serves both the static site (`web/`) and the JSON data. Every
scheduled commit is a snapshot, so **git history is the time series** — no database needed.

## Data sources

| Source | Used for | Access |
| --- | --- | --- |
| [American Soccer Analysis (ASA)](https://app.americansocceranalysis.com) | MLS per-season stats (goals, shots, assists, minutes) during CLTFC tenure | Public API (`itscalledsoccer`) |
| [Transfermarkt](https://www.transfermarkt.com) | **Primary** cross-league career stats (apps/goals/assists/minutes by competition & season) + bio | Self-hosted [`felipeall/transfermarkt-api`](https://github.com/felipeall/transfermarkt-api) over HTTP |
| [Wikipedia](https://en.wikipedia.org) | "List of Charlotte FC players" (name, position, country) + cross-league career season stats | raw wikitext (`?action=raw`) + `pandas.read_html` |
| [Wikidata](https://www.wikidata.org) | Bio + club-membership timelines (with match/goal counts) for tenure cross-check | SPARQL (ToS-clean, any IP) |
| [TheSportsDB](https://www.thesportsdb.com) | Bio, photos, former teams, honours | Free JSON API |
| [API-FOOTBALL](https://www.api-football.com) | Sanctioned MLS/Liga MX/Europe per-season backstop | REST API (free key, 100 req/day) |
| [worldfootballR](https://github.com/JaseZiv/worldfootballR) | Independent FBref + Transfermarkt cross-read (R) | R package via `Rscript` |
| [ESPN](https://www.espn.com/soccer/) | Per-competition season stats (apps, starts, minutes, goals, assists, cards, GK) + bio/headshot | Unofficial public JSON API (no key) |
| [FBref](https://fbref.com) | Charlotte FC rosters: name, position, birth year, nationality | Roster pages saved by hand from a browser |

> **Aggregation, on purpose.** This project deliberately pulls the *same* facts
> (per-season apps/goals/minutes, bio, club tenure) from several independent
> sources. `build_players.py` keeps every source's rows **tagged and un-merged**,
> and collapses bio only into a `bio` field while preserving each source's values
> in `bio_sources` — so disagreements are *visible and checkable*, not silently
> trusted. The goal is correctness through corroboration.

> **Counting stats only.** ASA's and FBref's modeled/predictive metrics — expected
> goals and the whole x-family (xG, xA, xG+xA, …) plus ASA's goals-added (g+) and
> points-added value models — are intentionally **not** gathered.

**Coverage:** ASA gives MLS per-season stats; Transfermarkt is the primary cross-league
career source (Europe, Liga MX, lower divisions — far deeper than Wikipedia), with Wikipedia,
Wikidata, TheSportsDB, API-FOOTBALL and worldfootballR layered in for corroboration and to
fill gaps for academy/fringe players. Every source except ASA/Wikipedia/build is best-effort
(`continue-on-error` in CI): a flaky source never blocks a refresh.

> **Source notes / lessons learned:**
> - **Transfermarkt** is the deepest career source. The site is JS-rendered with an
>   obfuscated internal API, so we don't scrape it directly — we run a self-hosted
>   [`felipeall/transfermarkt-api`](https://github.com/felipeall/transfermarkt-api)
>   container and query it over HTTP (`TRANSFERMARKT_API`, default `http://localhost:8000`).
>   Running it in-process/in-job sidesteps shared-instance rate limits and datacenter-IP
>   blocking. *(Note: scraping Transfermarkt is against their ToS — same category as FBref.)*
> - **Wikidata** is ToS-clean (SPARQL) and reliable from any IP — ideal for bio and
>   club-tenure timelines, though per-season goal splits are sparse.
> - **Wikipedia** is server-rendered, ToS-clean, no anti-bot layer, reliable in CI; covers
>   apps/goals per club/season across a full career.
> - **API-FOOTBALL** is a sanctioned REST API (no scraping, any IP). Free tier is 100 req/day
>   and restricts which seasons you can query — set `APIFOOTBALL_KEY` and `APIFOOTBALL_SEASONS`.
> - **TheSportsDB** is free and crowd-sourced: quality varies (treat as a supplement), good
>   for photos/bio/former-teams.
> - **worldfootballR** (R) is an independent read of FBref + Transfermarkt for corroboration;
>   skipped unless `Rscript` + the package are installed.
> - **ESPN** has no official API; `fetch_espn.py` uses the undocumented JSON endpoints
>   behind espn.com (`site.api`, `site.web.api`, `sports.core.api.espn.com`), which can
>   change without notice. IDs come from Charlotte FC's ESPN rosters (search fallback only
>   on an exact birth-date match). Coverage is strong for MLS/USL/major European leagues and
>   cups, shallow for academy years. ESPN sometimes **merges namesakes under one id** (e.g.
>   two Ashley Westwoods) — rows before age 15 are dropped; any other overlap stays visible.
> - **FBref** blocks automated reads, so nothing here requests it. When the roster changes,
>   save the season's roster page from a browser and run `import_fbref_rosters.py` on it.

## Layout

```
scripts/                 Python fetch + build pipeline
  requirements.txt
  config.py              CLTFC identity, tenure boundaries, phase logic, source config
  fetch_asa.py           ASA API        -> data/raw/asa_*.json
  fetch_transfermarkt.py Transfermarkt  -> data/raw/transfermarkt.json (self-hosted API)
  fetch_transfermarkt_squads.py  squad lists -> data/raw/transfermarkt_squads.json (1 request a run)
  fetch_wikipedia.py     Wikipedia      -> data/raw/wikipedia_list.json, wikipedia_careers.json
  fetch_wikidata_players.py  Charlotte FC players -> data/raw/wikidata_players.json
  fetch_wikidata.py      Wikidata SPARQL-> data/raw/wikidata.json (bio + club timelines)
  fetch_thesportsdb_players.py  our players -> data/raw/thesportsdb_players.json
  fetch_thesportsdb.py   TheSportsDB    -> data/raw/thesportsdb.json (bio, former teams)
  fetch_apifootball.py   API-FOOTBALL   -> data/raw/apifootball.json (needs APIFOOTBALL_KEY; ids in data/tables/player_source_ids.json)
  fetch_espn.py          ESPN           -> data/raw/espn.json (unofficial API, no key)
  fetch_worldfootball.py → fetch_worldfootball.R -> data/raw/worldfootball.json (needs R)
  import_fbref_rosters.py  saved FBref roster pages -> data/raw/fbref_rosters.json (by hand)
  build_players.py       merge raw      -> data/players.json (site consumes this)
data/                    committed JSON output (the "database")
  raw/                   per-source raw pulls
  players.json           unified, site-facing dataset
  overrides.json         manual edits (from the wizard), merged by the build
editor/                  standalone local record-editing wizard (own package.json; never deployed)
web/                     React + Vite front-end (GitHub Pages)
server/                  home-server cron runner (Docker) for the weekly refresh
.github/workflows/       Pages deploy + manual-fallback update Action
```

## Local development

```bash
# 1. Fetch + build data
cd scripts
python -m venv .venv && . .venv/Scripts/activate   # Windows; use .venv/bin/activate on *nix
pip install -r requirements.txt

python fetch_asa.py           # MLS per-season stats (required)
python fetch_wikipedia.py     # cross-league career context (before/after)
python fetch_wikidata.py      # bio + club timelines (ToS-clean SPARQL)
python fetch_thesportsdb.py   # bio, photos, former teams, honours

# Transfermarkt (primary career source): start the self-hosted API first, then fetch.
docker run -d --name tmkt -p 8000:8000 felipeall/transfermarkt-api:latest
python fetch_transfermarkt.py            # uses TRANSFERMARKT_API (default localhost:8000)

# Optional cross-checks (skip cleanly if unavailable):
APIFOOTBALL_KEY=xxx python fetch_apifootball.py   # sanctioned API; free key, 100 req/day
python fetch_espn.py                     # unofficial ESPN API; no key
python fetch_worldfootball.py            # needs R + install.packages(c("worldfootballR","jsonlite"))
python import_fbref_rosters.py page.html # FBref roster pages saved from a browser

python build_players.py       # merges whatever raw files are present

# 2. Run the site
cd ../web
npm install
mkdir -p public/data && cp ../data/players.json public/data/   # dev reads from public/
npm run dev
```

All fetches are independent and cache to `data/raw/`, so you can run any subset — the
build merges whatever is present. Set the `APIFOOTBALL_KEY` repo secret to enable
API-FOOTBALL in CI; leave it unset to skip that source.

In production the `deploy-site.yml` workflow copies `data/` into the build, so the
site fetches `./data/players.json` in both dev and prod.

## Who counts as a player (registry + reconcile)

Players have our own ids (`p0001`, …) in `data/tables/players.json`; each source's id
for them is in `data/tables/player_source_ids.json`, with a one-row-per-player view of all
ids in `data/tables/player_ids.json` (generated; updated whenever a match is saved). The best value for each
field is in `data/tables/players_combined.json`; set values are never overwritten, so correct one by editing it. Every refresh, each source saves
its **Charlotte FC list** (ASA: players with CLTFC minutes; ESPN: season rosters;
API-FOOTBALL: team-season squads; Transfermarkt: season squad lists; Wikidata: players with CLTFC among their teams; FBref: saved roster pages) and `scripts/reconcile.py` matches them with
`scripts/matching.py` (shared id + name, then name + birth date, then unique birth date):

- on **2+ lists** → added automatically (`status: auto`);
- on **1 list** → logged and queued in `data/tables/player_review.json`;
- the original 76 ASA players are `grandfathered`.

Review single-list players with:

```bash
python reconcile.py --confirm espn:219661   # add (status: confirmed)
python reconcile.py --reject  espn:223042   # never add
python reconcile.py --link apifootball:406707 p0031   # same person as an existing player
```

`--confirm` refuses if an existing player has the same name; use `--link` instead.

## Ad-hoc lookups via MCP (ESPN)

`.mcp.json` registers the [Pipeworx ESPN MCP server](https://glama.ai/mcp/servers/pipeworx-io/mcp-espn)
(`https://gateway.pipeworx.io/espn/mcp`), so Claude Code opened in this repo can query ESPN
live — scores, rosters, athlete lookups — without running the pipeline. It's keyless
(anonymous use is rate-limited, ~50 calls/day) and is for exploration only: the
committed data still comes exclusively from `fetch_espn.py`.

## Editing player records (the wizard)

The site is static (no backend to write to), so manual edits live in a committed
**overrides layer**: `data/overrides.json`. `build_players.py` merges it *on top of* the
fetched (and cross-checked) source data, so your edits survive every re-fetch (they're
re-applied, not overwritten) and are reviewable in git.

The wizard is a **standalone local tool**, deliberately kept separate from the site in
`web/`: it has its own `package.json`, isn't part of the Vite build or the deploy
workflow, and needs a writable checkout (it saves `overrides.json` and can rebuild
`players.json`), so it only ever runs on your own machine. Run it:

```bash
cd editor
npm start           # starts the local editor → http://localhost:4321
                    # (no dependencies — uses only Node built-ins)
```

The wizard walks through: pick a player (or add a new manual one) → **bio & tenure** →
**correct fetched stats** → **add seasons the sources miss** → review → save. Saving writes
`data/overrides.json`; the "Rebuild" button runs `build_players.py` so you can review the
merged `data/players.json` before committing both files. The editor is local-only — it is
never deployed.

**Overrides never mutate source stats** — a corrected value goes in a season's `override`
bucket that the UI prefers, so the original stays visible in git and the app. Overriding a
player's `tenure` re-tags all their seasons' before/during/after phases. This layer also
supersedes the (now-optional) hand-edited `TENURES` block in `config.py`.

`data/overrides.json` schema:

```jsonc
{
  "players": {                          // edits to players that exist in the sources
    "asa:<id>": {
      "bio":     { "position": "...", "nationality": "...", "photo_url": "...", "notes": "..." },
      "tenure":  { "start": 2022, "end": 2024 },        // end: null = still at club
      "season_overrides": [                              // correct a fetched value
        { "season": 2019, "source": "wikipedia", "team": "Leicester City", "patch": { "goals": 3 } }
      ],
      "added_seasons": [                                 // a season the sources miss
        { "season": 2016, "team": "UNC Charlotte", "league": "NCAA", "apps": 18, "goals": 4 }
      ]
    }
  },
  "added_players": [                     // players not in any source at all
    { "player_id": "manual:...", "name": "...", "tenure": {...}, "bio": {...}, "seasons": [...] }
  ]
}
```

## The before / during / after model

Each player's CLTFC tenure (arrival/departure season) is **derived from ASA** by
`build_players.py`: `start` is their first season at Charlotte, and `end` is their last,
or `None` if they played for Charlotte in the latest season in the data (still at the
club). Every season row is tagged with a `phase` of `before`, `during`, or `after`
relative to that tenure, which is the axis the whole comparison UI is built around.

Precedence: `data/overrides.json` (the editor) > `config.TENURES` (hand-set) > derived.
Tenure is season-granular, so a mid-season move counts that whole season as `during`, and
a current player who hasn't appeared yet this season looks departed. Fix those with an
override.
