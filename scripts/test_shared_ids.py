"""Tests for the shared id + name rule. Run: python -m unittest test_shared_ids (from scripts/)."""
import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

import config
import reconcile
import registry
import source_ids


class SharedIdTest(unittest.TestCase):
    """Every date here differs from ours (2000-01-01), so name + date can't link."""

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
        registry.save([{"player_id": "p0001", "name": "Ann Bo", "birth_date": "2000-01-01"},
                       {"player_id": "p0002", "name": "Cy Di", "birth_date": "1990-01-01"}])
        self.link(transfermarkt="7", espn="5")

    def link(self, pid="p0001", **ids):
        source_ids.save([*source_ids.load(), *({"player_id": pid, "source": s, "source_player_id": i,
                         "match_method": "match:name", "verified": False} for s, i in ids.items())])

    def raw(self, name, data):
        (self.dir / name).write_text(json.dumps(data))

    def wikidata(self, name="Ann Bo", **ids):
        self.raw("wikidata_players.json", {"Q1": {"name": name, "aliases": [], "cltfc": True, "birth_date": ["2000-01-09"],
                                                  **{f"{s}_id": [i] for s, i in ids.items()}}})

    def run_it(self, source):
        out = io.StringIO()
        with redirect_stdout(out):
            reconcile.reconcile()
        self.out = out.getvalue()
        return {r["player_id"]: (r["source_player_id"], r["match_method"]) for r in source_ids.load() if r["source"] == source}

    def test_record_that_lists_our_id(self):
        self.wikidata(transfermarkt="7")
        self.assertEqual(self.run_it("wikidata"), {"p0001": ("Q1", "match:id")})
        self.assertIn("birth date differs", self.out)
        self.assertEqual(reconcile.load_review(), [])

    def test_name_must_match_too(self):
        self.wikidata(name="Someone Else", transfermarkt="7")
        self.assertEqual(self.run_it("wikidata"), {})
        self.assertEqual(len(reconcile.load_review()), 1)

    def test_as_many_different_ids_as_shared_is_not_enough(self):
        self.wikidata(transfermarkt="7", espn="999")
        self.assertEqual(self.run_it("wikidata"), {})

    def test_id_listed_on_a_linked_record(self):
        self.link(thesportsdb="T1")
        self.raw("thesportsdb_players.json", {"T1": {"strPlayer": "Ann Bo", "idAPIfootball": "44", "idESPN": "0"}})
        self.raw("apifootball_pool.json", [{"source_player_id": "44", "name": "A. Ann Bo", "alt_names": [],
                                            "birth_date": "2000-01-09", "seasons": [2023]}])
        self.assertEqual(self.run_it("apifootball"), {"p0001": ("44", "match:id")})

    def test_links_chain_in_one_run(self):
        self.wikidata(transfermarkt="7", fbref="ffffffff")
        self.raw("fbref_rosters.json", {"2022": [{"id": "ffffffff", "name": "Ann Bo", "position": "MF",
                                                  "birth_year": 1999, "nationality": "Ghana"}]})
        self.assertEqual(self.run_it("fbref"), {"p0001": ("ffffffff", "match:id")})

    def test_rejected_record_stays_out(self):
        self.wikidata(transfermarkt="7")
        reconcile.save_review([{"source": "wikidata", "source_player_id": "Q1", "name": "Ann Bo", "decision": "reject"}])
        self.assertEqual(self.run_it("wikidata"), {})


if __name__ == "__main__":
    unittest.main()
