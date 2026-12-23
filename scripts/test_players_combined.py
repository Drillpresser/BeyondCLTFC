"""Tests for players_combined. Run: python -m unittest test_players_combined (from scripts/)."""
import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

import registry
import table_players_combined as table


class CombinedTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        for target, attr, value in ((table, "TABLES_DIR", self.dir), (registry, "PATH", self.dir / "players.json")):
            p = mock.patch.object(target, attr, value)
            p.start()
            self.addCleanup(p.stop)
        self.players("p0001")

    def players(self, *pids):
        registry.save([{"player_id": p, "name": "Ann Bo", "birth_date": "2000-01-01"} for p in pids])
        self.write("player_ids", [{"player_id": p, **{c: p for c in table.SOURCES.values()}} for p in pids])

    def write(self, name, rows):
        (self.dir / f"{name}.json").write_text(json.dumps(rows))

    def source(self, source, pid="p0001", **fields):
        self.write(f"players_{source}", [{table.SOURCES[source]: pid, **fields}])

    def run_table(self):
        out = io.StringIO()
        with redirect_stdout(out):
            table.main()
        return json.loads((self.dir / "players_combined.json").read_text()), out.getvalue()

    def test_rules(self):
        self.source("asa", broad_position="MF", height_cm=170, weight_kg=70.0, nationality="Ghana", birth_date="2000-01-01")
        self.source("espn", position="FW", height_cm=185, weight_kg=71.5, nationality="Ghana", headshot_url="e.png", birth_date="2000-01-02")
        self.source("transfermarkt", position="MF", height_cm=186, nationality=["Ghana", "Togo"], photo_url=None, birth_date="2000-01-01")
        self.source("wikipedia", position="MF", country="Togo")
        ((row,), _) = self.run_table()
        self.assertEqual(row, {"player_id": "p0001", "name": "Ann Bo", "birth_date": "2000-01-01", "nationality": "Ghana",
                               "position": "MF", "height_cm": 185, "weight_kg": 70.8, "photo_url": "e.png"})

    def test_ties(self):
        self.source("asa", nationality="Ghana", broad_position="MF", birth_date="2000-01-02")
        self.source("wikidata", nationality="Togo", position="FW", birth_date="2000-01-01")
        ((row,), out) = self.run_table()
        self.assertEqual((row["birth_date"], row["nationality"], row["position"]), ("2000-01-01", "Togo", None))
        self.assertIn("tie", out)
        # Two countries on Wikidata don't break a tie.
        (self.dir / "players_combined.json").unlink()
        self.source("asa", nationality="Ghana")
        self.source("wikidata", nationality="Ghana, Togo")
        self.source("fbref", nationality="Togo")
        self.assertIsNone(self.run_table()[0][0]["nationality"])

    def test_later_runs_only_fill_blanks_and_add_players(self):
        self.source("asa", nationality="Ghana")
        self.run_table()
        self.source("asa", nationality="Togo", height_cm=180)
        rows, _ = self.run_table()
        self.assertEqual((rows[0]["nationality"], rows[0]["height_cm"]), ("Ghana", 180))
        self.players("p0001", "p0002")
        self.source("asa", pid="p0002", nationality="Mali")
        rows, _ = self.run_table()
        self.assertEqual([(r["player_id"], r["nationality"]) for r in rows], [("p0001", "Ghana"), ("p0002", "Mali")])


if __name__ == "__main__":
    unittest.main()
