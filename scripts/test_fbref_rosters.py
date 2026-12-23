"""Tests for the FBref roster import, table and matching. Run: python -m unittest test_fbref_rosters (from scripts/)."""
import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

import config
import import_fbref_rosters as imp
import reconcile
import registry
import source_ids
import table_players_fbref as table


def block(pid, name, born="<p><strong>Born</strong>: Split, Croatia <span style=\"url('https://x/flags/hr-1992.svg')\">hr</span></p>",
          label="Nationality", country="Croatia"):
    return (f'<h2><a href="https://fbref.com/en/players/{pid}/X">{name}</a></h2><div><div class="roster-player-info">'
            f'<p><strong>Position:</strong> DF (CB)&nbsp;▪&nbsp; <strong>Footed:</strong> Right</p><p><strong>Age</strong>: 29</p>{born}'
            f'<p><strong>{label}</strong>: <a href="https://fbref.com/en/country/CRO/X">{country}</a> <span>hr</span></p></div></div>')


def page(*blocks, club="eb57545a", season="2022"):
    return f'<link rel="canonical" href="https://fbref.com/en/squads/{club}/{season}/roster/X">' + "".join(blocks)


def rec(pid="aaaaaaaa", name="Ann Bo", year=2000, **kw):
    return {"id": pid, "name": name, "position": "MF", "birth_year": year, "nationality": "Croatia", **kw}


class ParseTest(unittest.TestCase):
    def test_reads_players_and_season(self):
        season, rows = imp.parse(page(block("53e360bb", "Kristijan Kahlina"),
                                      block("0000000a", "Zo&eacute; Q", born="", label="Youth National Team", country="Côte d'Ivoire")))
        self.assertEqual(season, "2022")
        self.assertEqual(rows[0], {"id": "53e360bb", "name": "Kristijan Kahlina", "position": "DF (CB)",
                                   "birth_year": 1992, "nationality": "Croatia"})
        self.assertEqual((rows[1]["name"], rows[1]["birth_year"], rows[1]["nationality"]), ("Zoé Q", None, "Côte d'Ivoire"))

    def test_rejects_other_pages(self):
        for html in (page(block("53e360bb", "K"), club="12345678"), page(), "<html>Just a moment...</html>"):
            with self.assertRaises(ValueError):
                imp.parse(html)


class DataTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        for target, attr, value in ((config, "RAW_DIR", self.dir), (registry, "PATH", self.dir / "players.json"),
                                    (source_ids, "PATH", self.dir / "player_source_ids.json"),
                                    (reconcile, "REVIEW_PATH", self.dir / "player_review.json")):
            p = mock.patch.object(target, attr, value)
            p.start()
            self.addCleanup(p.stop)
        registry.save([{"player_id": "p0001", "name": "Ann Bo", "birth_date": "2000-01-01", "status": "auto", "added": "x"}])

    def raw(self, name, data):
        (self.dir / name).write_text(json.dumps(data))

    def reconcile(self, *rows):
        self.raw("fbref_rosters.json", {"2022": list(rows)})
        with redirect_stdout(io.StringIO()):
            reconcile.reconcile()
        links = {(r["player_id"], r["source_player_id"]): r["match_method"] for r in source_ids.load() if r["source"] == "fbref"}
        return links, [r["source_player_id"] for r in reconcile.load_review()]

    def ids(self):
        return json.loads((self.dir / "player_ids.json").read_text())[0]["fbref_id"]

    def link_wikidata(self, fbref_id):
        self.raw("wikidata_players.json", {"Q1": {"name": "Ann Bo", "aliases": [], "cltfc": True, "fbref_id": [fbref_id]}})
        source_ids.save([{"player_id": "p0001", "source": "wikidata", "source_player_id": "Q1",
                          "match_method": "match:name", "verified": False}])

    def test_name_and_birth_year_link(self):
        self.assertEqual(self.reconcile(rec()), ({("p0001", "aaaaaaaa"): "match:name"}, []))
        self.assertEqual(self.ids(), "aaaaaaaa")

    def test_wrong_or_missing_birth_year_goes_to_review(self):
        self.assertEqual(self.reconcile(rec(year=1999)), ({}, ["aaaaaaaa"]))
        self.assertEqual(self.reconcile(rec(year=None)), ({}, ["aaaaaaaa"]))
        # Linked later: it leaves the review list.
        self.assertEqual(self.reconcile(rec()), ({("p0001", "aaaaaaaa"): "match:name"}, []))

    def test_existing_player_wins_over_a_pending_record(self):
        # Same name, birth date a few days off: waits in review, unlinked.
        self.raw("wikidata_players.json", {"Q1": {"name": "Ann Bo", "aliases": [], "cltfc": True, "birth_date": ["2000-01-04"]}})
        self.assertEqual(self.reconcile(rec()), ({("p0001", "aaaaaaaa"): "match:name"}, ["Q1"]))

    def test_id_match_needs_no_name_or_year(self):
        self.link_wikidata("aaaaaaaa")
        self.assertEqual(self.reconcile(rec(name="A. Different", year=None)), ({("p0001", "aaaaaaaa"): "match:id"}, []))

    def test_id_match_with_wrong_year_needs_the_name(self):
        self.link_wikidata("aaaaaaaa")
        self.assertEqual(self.reconcile(rec(name="Cy Di", year=1980)), ({}, ["aaaaaaaa"]))
        self.assertEqual(self.reconcile(rec(year=1980)), ({("p0001", "aaaaaaaa"): "match:id"}, []))

    def test_ids_table_falls_back_to_wikidata(self):
        self.link_wikidata("bbbbbbbb")
        self.assertEqual(self.ids(), "bbbbbbbb")
        self.reconcile(rec())
        self.assertEqual(self.ids(), "aaaaaaaa")

    def test_table_uses_newest_season_and_our_country_names(self):
        self.raw("fbref_rosters.json", {"2023": [rec(position="FW", year=None)],
                                        "2022": [rec(nationality="Côte d'Ivoire")]})
        self.assertEqual(table.build(), [{"fbref_id": "aaaaaaaa", "name": "Ann Bo", "position": "FW",
                                          "birth_year": 2000, "nationality": "Croatia"}])
        self.raw("fbref_rosters.json", {"2022": [rec(nationality="Côte d'Ivoire")]})
        self.assertEqual(table.build()[0]["nationality"], "Ivory Coast")


if __name__ == "__main__":
    unittest.main()
