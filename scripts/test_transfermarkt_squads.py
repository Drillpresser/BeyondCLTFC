"""Tests for the Transfermarkt squad fetch + table. Run: python -m unittest test_transfermarkt_squads (from scripts/)."""
import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

import config
import fetch_transfermarkt_squads as fetch
import reconcile
import table_players_transfermarkt as table


def player(pid="1", **kw):
    return {"id": pid, "name": "A Player", "dateOfBirth": "2000-01-01", "nationality": ["United States"], **kw}


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        p = mock.patch.object(config, "RAW_DIR", self.dir)
        p.start()
        self.addCleanup(p.stop)
        self.path = self.dir / "transfermarkt_squads.json"

    def write(self, squads):
        self.path.write_text(json.dumps(squads))

    def read(self):
        return json.loads(self.path.read_text())


class FetchTest(Base):
    def run_fetch(self, **kw):
        with mock.patch.object(fetch, "get_squad", **kw) as m, mock.patch.object(fetch.time, "sleep"), \
                redirect_stdout(io.StringIO()):
            try:
                fetch.main()
                code = 0
            except SystemExit as e:
                code = e.code
        return code, [c.args[0] for c in m.call_args_list]

    def full(self):
        return {str(s): [player()] for s in fetch.seasons()}

    def test_first_run_fetches_every_season(self):
        code, asked = self.run_fetch(return_value=[player()])
        self.assertEqual((code, sorted(asked)), (0, fetch.seasons()))
        self.assertEqual(self.read(), self.full())

    def test_later_run_makes_one_request(self):
        self.write(self.full())
        _, asked = self.run_fetch(return_value=[player("2")])
        self.assertEqual(asked, [fetch.seasons()[-1]])
        self.assertEqual(self.read()[str(asked[0])], [player("2")])

    def test_failure_stops_at_once_and_keeps_data(self):
        self.write({"2022": [player()]})
        code, asked = self.run_fetch(side_effect=RuntimeError("403"))
        self.assertTrue(code)
        self.assertEqual(len(asked), 1)
        self.assertEqual(self.read(), {"2022": [player()]})

    def test_season_id_is_one_behind_and_bad_replies_are_refused(self):
        resp = mock.Mock()
        resp.json.return_value = {"id": "78435", "players": [player()]}
        with mock.patch.object(fetch.requests, "get", return_value=resp) as get:
            self.assertEqual(fetch.get_squad(2022), [player()])
            self.assertEqual(get.call_args.kwargs["params"], {"season_id": 2021})
            for bad in ({"id": "78435", "players": []}, {"id": "1", "players": [player()]}, {"detail": "x"}):
                resp.json.return_value = bad
                with self.assertRaises(ValueError):
                    fetch.get_squad(2022)


class TableTest(Base):
    def test_newest_list_wins_and_blanks_fall_back(self):
        self.write({"2022": [player(height=180, foot="left", joinedOn="2022-01-01")],
                    "2023": [player(height=181, foot=None, joinedOn=None, nationality=["Cote d'Ivoire", "France"])]})
        (row,) = table.build()
        self.assertEqual(row, {
            "transfermarkt_id": "1", "name": "A Player", "birth_date": "2000-01-01",
            "nationality": ["Ivory Coast", "France"], "height_cm": 181, "foot": "left", "position": None,
            "photo_url": None, "joined_on": "2022-01-01", "signed_from": None})


class ReconcileListTest(Base):
    def test_one_candidate_per_player_with_seasons(self):
        self.write({"2023": [player()], "2022": [player()]})
        self.assertEqual(reconcile.source_lists(), {"transfermarkt": [{
            "source": "transfermarkt", "source_player_id": "1", "name": "A Player",
            "birth_date": "2000-01-01", "alt_names": [], "seasons": [2022, 2023]}]})


if __name__ == "__main__":
    unittest.main()
