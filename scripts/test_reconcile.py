"""Tests for reconcile.py --link and --confirm. Run: python -m unittest test_reconcile (from scripts/)."""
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


class LinkTest(unittest.TestCase):
    """A player whose source record has a conflicting birth date (Hamady Diop)."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        d = Path(tmp.name)
        for target, attr, value in (
            (config, "RAW_DIR", d),
            (reconcile, "REVIEW_PATH", d / "player_review.json"),
            (registry, "PATH", d / "players.json"),
            (source_ids, "PATH", d / "player_source_ids.json"),
        ):
            p = mock.patch.object(target, attr, value)
            p.start()
            self.addCleanup(p.stop)
        (d / "apifootball_pool.json").write_text(json.dumps([
            {"source_player_id": "406707", "name": "Hamady Diop", "alt_names": [],
             "birth_date": "2001-12-26", "seasons": [2023]}]))
        registry.save([
            {"player_id": "p0031", "name": "Hamady Diop", "birth_date": "2002-06-06"},
            {"player_id": "p0032", "name": "Harrison Afful", "birth_date": "1986-07-24"}])
        self.run_cli()  # queues 406707 for review

    def run_cli(self, *args):
        with mock.patch("sys.argv", ["reconcile.py", *args]), redirect_stdout(io.StringIO()):
            reconcile.main()

    def test_link_adds_verified_row_and_clears_review(self):
        self.assertEqual(len(reconcile.load_review()), 1)
        self.run_cli("--link", "apifootball:406707", "p0031")
        self.run_cli()  # the next pipeline run must leave it alone
        self.assertEqual(source_ids.load(), [{
            "player_id": "p0031", "source": "apifootball", "source_player_id": "406707",
            "match_method": "manual", "verified": True}])
        self.assertEqual(reconcile.load_review(), [])
        self.assertEqual(len(registry.load()), 2)

    def assert_refused(self, *args):
        before = source_ids.load(), reconcile.load_review()
        with self.assertRaises(SystemExit):
            self.run_cli("--link", *args)
        self.assertEqual((source_ids.load(), reconcile.load_review()), before)

    def test_refuses_unknown_player(self):
        self.assert_refused("apifootball:406707", "p9999")

    def test_refuses_ref_not_in_review(self):
        self.assert_refused("apifootball:1", "p0031")

    def test_refuses_to_replace_verified_link(self):
        source_ids.save([{"player_id": "p0031", "source": "apifootball", "source_player_id": "5",
                          "match_method": "manual", "verified": True}])
        self.assert_refused("apifootball:406707", "p0031")

    def test_confirm_refuses_same_name_as_existing_player(self):
        with self.assertRaises(SystemExit) as e:
            self.run_cli("--confirm", "apifootball:406707")
        self.assertIn("--link apifootball:406707 p0031", str(e.exception))
        self.assertEqual(len(registry.load()), 2)
        self.assertIsNone(reconcile.load_review()[0]["decision"])

    def test_confirm_adds_player_with_new_name(self):
        registry.save([p for p in registry.load() if p["player_id"] != "p0031"])
        self.run_cli("--confirm", "apifootball:406707")
        self.assertEqual([p["name"] for p in registry.load()], ["Harrison Afful", "Hamady Diop"])
        self.assertEqual(reconcile.load_review(), [])

    def test_reject_still_works_for_same_name(self):
        self.run_cli("--reject", "apifootball:406707")
        self.assertEqual(reconcile.load_review()[0]["decision"], "reject")


if __name__ == "__main__":
    unittest.main()
