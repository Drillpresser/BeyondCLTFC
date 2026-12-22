"""Tests for the Wikidata player fetch + table. Run: python -m unittest test_wikidata_players (from scripts/)."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import config
import fetch_wikidata_players as fetch
import reconcile
import registry
import table_players_wikidata as table
from matching import name_match


def rec(**kw):
    return {"name": "Ann Bo", "aliases": [], "cltfc": True, "birth_date": ["2000-01-01"], **kw}


class LookupTest(unittest.TestCase):
    def pick(self, *hits):
        player = {"player_id": "p1", "name": "Nicholas Holliday", "alt_names": ["Nick Holliday"], "birth_date": "2006-01-17"}
        return fetch.pick_by_name([player], [dict(zip(("qid", "name", "birth_date"), h), aliases=[]) for h in hits])

    def test_needs_name_and_birth_date(self):
        self.assertEqual(self.pick(("Q1", "Nick Holliday", "2006-01-17")), {"p1": "Q1"})
        self.assertEqual(self.pick(("Q1", "Nick Holliday", "2006-01-18")), {})
        self.assertEqual(self.pick(("Q1", "Someone Else", "2006-01-17")), {})

    def test_two_hits_are_not_guessed(self):
        self.assertEqual(self.pick(("Q1", "Nick Holliday", "2006-01-17"), ("Q2", "Nick Holliday", "2006-01-17")), {})


class QueryTest(unittest.TestCase):
    def run_query(self, *codes):
        replies = []
        for c in codes:
            r = mock.Mock(status_code=c, headers={})
            r.json.return_value = {"results": {"bindings": []}}
            r.raise_for_status.side_effect = RuntimeError(c) if c >= 400 else None
            replies.append(r)
        with mock.patch.object(fetch.requests, "post", side_effect=replies) as post, mock.patch.object(fetch.time, "sleep"):
            try:
                return fetch.query("q"), post.call_count
            except RuntimeError as e:
                return str(e), post.call_count

    def test_retries_passing_errors_only(self):
        self.assertEqual(self.run_query(502, 429, 200), ([], 3))
        self.assertEqual(self.run_query(400), ("400", 1))
        self.assertEqual(self.run_query(502, 502, 502, 502), ("502", 4))


class RawTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        p = mock.patch.object(config, "RAW_DIR", Path(tmp.name))
        p.start()
        self.addCleanup(p.stop)
        r = mock.patch.object(registry, "PATH", Path(tmp.name) / "players.json")
        r.start()
        self.addCleanup(r.stop)

    def write(self, recs):
        (config.RAW_DIR / "wikidata_players.json").write_text(json.dumps(recs))

    def test_table_row(self):
        self.write({"Q9": rec(nationality=["United States"], position=["midfielder", "winger"], height_m=["1.8800"],
                              photo_url=["http://commons.wikimedia.org/x.jpg"], transfermarkt_id=["7"])})
        self.assertEqual(table.build(), [{
            "wikidata_id": "Q9", "name": "Ann Bo", "birth_date": "2000-01-01", "nationality": "United States",
            "position": "Midfielder, Winger", "height_cm": 188, "photo_url": "https://commons.wikimedia.org/x.jpg",
            "transfermarkt_id": "7", "fbref_id": None, "mls_id": None, "sofascore_id": None, "espn_id": None}])

    def test_several_values(self):
        registry.save([{"player_id": "p1", "name": "Ann Bo", "birth_date": "2000-02-01"}])
        self.write({"Q9": rec(birth_date=["2000-01-01", "2000-02-01"], nationality=["Ghana", "United States"])})
        row = table.build()[0]
        self.assertEqual((row["birth_date"], row["nationality"]), ("2000-02-01", "Ghana, United States"))
        cand = reconcile.source_lists()["wikidata"][0]
        self.assertTrue(name_match(cand, {"name": "Ann Bo", "birth_date": "2000-02-01"}))
        self.assertFalse(name_match(cand, {"name": "Ann Bo", "birth_date": "2000-03-01"}))

    def test_only_members_count_as_a_list(self):
        self.write({"Q1": rec(), "Q2": rec(cltfc=False)})
        self.assertEqual([c["source_player_id"] for c in reconcile.source_lists()["wikidata"]], ["Q1"])


if __name__ == "__main__":
    unittest.main()
