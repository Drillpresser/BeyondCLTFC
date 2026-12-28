import unittest

import fetch_espn
import table_player_seasons_espn as t

STATS = ["apps", "starts", "minutes", "yellow_cards", "red_cards", "second_yellow_cards",
         "fouls_committed", "fouls_suffered", "duels_won", "duels_lost", "touches",
         "accurate_passes", "inaccurate_passes", "goals", "assists", "shots_on_target",
         "shots_off_target", "tackles", "saves", "clean_sheets", "goals_conceded"]


def row(**kw):
    base = {"season": 2024, "season_label": "2024 MLS", "league": "MLS", "league_slug": "usa.1",
            "team": "Charlotte FC", "stage": "Regular Season", "national": False,
            "apps": 1, "goals": 1}
    return {**base, **kw}


def raw(*rows):
    return {"7": {"id": "7", "seasons": list(rows)}}


class FetchStats(unittest.TestCase):
    def test_new_espn_stat_names_are_kept(self):
        names = ["secondYellow", "foulsCommitted", "foulsSuffered", "duelsWon", "duelsLost",
                 "touches", "accuratePasses", "inaccuratePasses", "shotsOffTarget", "totalTackles"]
        doc = {"splits": {"categories": [{"stats": [{"name": n, "value": 2.0} for n in names]}]}}
        self.assertEqual(
            set(fetch_espn.stats_from(doc)),
            {"second_yellow_cards", "fouls_committed", "fouls_suffered", "duels_won", "duels_lost",
             "touches", "accurate_passes", "inaccurate_passes", "shots_off_target", "tackles"})


class Build(unittest.TestCase):
    def test_columns(self):
        out = t.build(raw(row()))
        self.assertEqual(list(out[0]), ["espn_id", "season", "team", "competition", "stage", *STATS])
        self.assertEqual((out[0]["espn_id"], out[0]["season"], out[0]["competition"], out[0]["stage"]),
                         ("7", "2024", "MLS", "regular"))
        self.assertIsNone(out[0]["touches"])

    def test_national_teams_and_friendlies_are_left_out(self):
        out = t.build(raw(row(team="Poland", national=True),
                          row(league_slug="club.friendly", league="Club Friendly")))
        self.assertEqual(out, [])

    def test_rows_fetched_before_the_national_flag_are_left_out(self):
        old = row()
        del old["national"], old["stage"]
        self.assertEqual(t.build(raw(old)), [])

    def test_league_playoff_rounds_are_one_playoffs_row(self):
        out = t.build(raw(row(), row(stage="Eastern Conference Playoffs - Round 1", goals=2),
                          row(stage="MLS Cup", goals=3)))
        self.assertEqual([(r["stage"], r["apps"], r["goals"]) for r in out],
                         [("regular", 1, 1), ("playoffs", 2, 5)])

    def test_cup_rounds_are_one_row_with_no_stage(self):
        cup = dict(league="English FA Cup", league_slug="eng.fa", season_label="2015/16 English FA Cup")
        out = t.build(raw(row(stage="Round 3", touches=None, **cup),
                          row(stage="Round 4", touches=5, **cup)))
        self.assertEqual([(r["season"], r["stage"], r["apps"], r["touches"]) for r in out],
                         [("2015-16", None, 2, 5)])


if __name__ == "__main__":
    unittest.main()
