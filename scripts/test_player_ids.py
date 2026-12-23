"""Tests for the player_ids table. Run: python -m unittest test_player_ids (from scripts/)."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import config
import registry
import source_ids
import table_player_ids as table


class PlayerIdsTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        for target, attr, value in ((config, "RAW_DIR", self.dir), (registry, "PATH", self.dir / "players.json"),
                                    (source_ids, "PATH", self.dir / "player_source_ids.json")):
            p = mock.patch.object(target, attr, value)
            p.start()
            self.addCleanup(p.stop)
        registry.save([{"player_id": "p1", "name": "Ann Bo", "birth_date": "2000-01-01"},
                       {"player_id": "p2", "name": "Cy Di", "birth_date": "2000-01-02"}])
        self.raw("wikidata_players.json", {"Q1": {"name": "Ann Bo", "aliases": [], "fbref_id": ["f1"],
                                                  "wikipedia_title": ["Ann Bo"], "transfermarkt_id": ["7"]},
                                           "Q2": {"name": "Cy Di", "aliases": [], "fbref_id": ["f2"]}})
        self.links = [{"player_id": "p1", "source": s, "source_player_id": i, "match_method": "match:name",
                       "verified": False} for s, i in (("wikidata", "Q1"), ("transfermarkt", "8"))]

    def raw(self, name, data):
        (self.dir / name).write_text(json.dumps(data))

    def test_saving_a_match_fills_the_table(self):
        source_ids.save(self.links)
        ann, cy = json.loads((self.dir / "player_ids.json").read_text())
        self.assertEqual({k: v for k, v in ann.items() if v}, {
            "player_id": "p1", "name": "Ann Bo", "transfermarkt_id": "8", "wikidata_id": "Q1",
            "wikipedia_title": "Ann Bo", "fbref_id": "f1"})
        # Q2 looks like Cy, but nothing links it: no ids until there is a match.
        self.assertEqual({k: v for k, v in cy.items() if v}, {"player_id": "p2", "name": "Cy Di"})
        self.assertEqual(list(ann), ["player_id", "name", *table.COLUMNS])

    def test_conflicts_between_sources(self):
        source_ids.save(self.links)
        self.assertEqual(table.conflicts(), [("p1", "Ann Bo", "transfermarkt_id", "8", "wikidata", "7")])


if __name__ == "__main__":
    unittest.main()
