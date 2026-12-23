"""Tests for the TheSportsDB player fetch + table. Run: python -m unittest test_thesportsdb_players (from scripts/)."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import config
import fetch_thesportsdb_players as fetch
import table_players_thesportsdb as table


def hit(**kw):
    return {"idPlayer": "9", "strPlayer": "Benjamin Bender", "strSport": "Soccer", "dateBorn": "2001-03-07", **kw}


class FindTest(unittest.TestCase):
    player = {"player_id": "p1", "name": "Ben Bender", "birth_date": "2001-03-07",
              "alt_names": ["Benjamin Bender", "BEN BENDER"], "ids": {"idESPN": "288060"}}

    def find(self, results, rejected=()):
        asked = []

        def search(name):
            asked.append(name)
            return results.get(name, [])
        records = {h["idPlayer"]: h for hits in results.values() for h in hits}
        with mock.patch.object(fetch, "search", search), mock.patch.object(fetch, "lookup", records.get):
            return fetch.find(self.player, set(rejected)), asked

    def test_tries_each_spelling_once_until_birth_date_agrees(self):
        found, asked = self.find({
            "Ben Bender": [hit(strPlayer="Jonathan Bender", strSport="Basketball", dateBorn="1981-01-30")],
            "Benjamin Bender": [hit()]})
        self.assertEqual((found, asked), (("match", hit()), ["Ben Bender", "Benjamin Bender"]))

    def test_other_sports_and_strangers_are_ignored(self):
        self.assertEqual(self.find({"Ben Bender": [hit(strSport="Basketball")]})[0], (None, None))
        self.assertEqual(self.find({"Ben Bender": [hit(strPlayer="Someone Else")]})[0], (None, None))
        self.assertEqual(self.find({"Ben Bender": [hit(dateBorn="1981-01-30")]})[0], (None, None))

    def test_wrong_birth_date_needs_a_known_id(self):
        h = hit(dateBorn="2001-10-03", idESPN="288060")
        self.assertEqual(self.find({"Ben Bender": [h]})[0], ("match", h))
        ours = hit(dateBorn="2001-10-03", strTeam="Charlotte FC")
        self.assertEqual(self.find({"Ben Bender": [ours]})[0], ("review", ours))
        self.assertEqual(self.find({"Ben Bender": [h]}, rejected=["9"])[0], (None, None))
        namesake = {**h, "idWikidata": "Q2"}  # one id is ours, one isn't
        with mock.patch.dict(self.player["ids"], idWikidata="Q1"):
            self.assertEqual(self.find({"Ben Bender": [namesake]})[0], (None, None))


class TableTest(unittest.TestCase):
    def test_measurements(self):
        for text, cm in (("6 ft 2 in", 188), ("185 cm", 185), ("1.74 m (5 ft 7 in)", 174), ("5 ft 6 in (1.68 m)", 168),
                         ("6'2\"", 188), ("6 ft", 183), ("1.82", 182), ("", None), (None, None), ("tall", None)):
            self.assertEqual(table.height_cm(text), cm, text)
        for text, kg in (("157 lbs", 71.2), ("72 kg", 72.0), ("72 kg (159 lb)", 72.0), ("", None)):
            self.assertEqual(table.weight_kg(text), kg, text)

    def test_row(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(config, "RAW_DIR", Path(d)):
            (Path(d) / "thesportsdb_players.json").write_text(json.dumps({"9": hit(
                strNationality="USA", strPosition="Midfielder", strHeight="185 cm", strStatus="Active",
                strThumb="t.jpg", idESPN="5", idAPIfootball="0")}))
            self.assertEqual(table.build(), [{
                "thesportsdb_id": "9", "name": "Benjamin Bender", "birth_date": "2001-03-07",
                "nationality": "United States", "position": "MF", "height_cm": 185, "weight_kg": None,
                "photo_url": "t.jpg", "espn_id": "5", "wikidata_id": None,
                "apifootball_id": None, "transfermarkt_id": None}])


if __name__ == "__main__":
    unittest.main()
