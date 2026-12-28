import unittest

import import_fbref_rosters as fbref_import
import season_table
import table_player_seasons_apifootball as af
import table_player_seasons_asa as asa
import table_player_seasons_fbref as fb
import table_player_seasons_wikipedia as wiki


class Shared(unittest.TestCase):
    def test_zero_is_blank(self):
        row = season_table.row(("apps", "goals", "assists"), {"apps": 3, "goals": 0}, id="1")
        self.assertEqual(row, {"id": "1", "apps": 3, "goals": None, "assists": None})


class ApiFootball(unittest.TestCase):
    def test_club_rows_only(self):
        base = {"season": 2022, "league": "Major League Soccer", "country": "USA",
                "apps": 2, "minutes": 90, "goals": 0, "assists": None}
        raw = {"5": {"seasons": [
            {**base, "team": "Charlotte"},
            {**base, "team": "Poland", "league": "World Cup", "country": "World"},
            {**base, "team": "Israel U21"},
            {**base, "team": "Nottingham Forest U21"},
            {**base, "team": "Charlotte", "league": "Friendlies Clubs"},
        ]}}
        out = af.build(raw, {"Poland", "Israel"})
        self.assertEqual([r["team"] for r in out], ["Charlotte", "Nottingham Forest U21"])
        self.assertEqual((out[0]["apifootball_id"], out[0]["season"], out[0]["goals"]), ("5", "2022", None))


class Wikipedia(unittest.TestCase):
    def test_split_season_label_and_totals(self):
        raw = {"Kris": [{"season": "2019–10", "year": 2019, "club": "Gorica", "division": "1. HNL",
                         "league_apps": 36, "league_goals": 0, "total_apps": 37, "total_goals": 0}]}
        out = wiki.build(raw, {"Kris": "Kris Kahlina"})
        self.assertEqual(out, [{"wiki_title": "Kris Kahlina", "season": "2019-20", "team": "Gorica",
                                "competition": "1. HNL", "stage": None, "apps": 36, "goals": None,
                                "total_apps": 37, "total_goals": None}])


class Asa(unittest.TestCase):
    def test_team_name_and_assists(self):
        raw = [{"player_id": "p", "team_id": "t", "season_name": "2022", "minutes_played": 10,
                "shots": 1, "shots_on_target": 0, "goals": 0, "primary_assists": 2, "key_passes": 3}]
        out = asa.build(raw, [{"team_id": "t", "team_name": "Charlotte FC"}])
        self.assertEqual(out, [{"asa_id": "p", "season": "2022", "team": "Charlotte FC",
                                "competition": "MLS", "stage": None, "minutes": 10, "shots": 1,
                                "shots_on_target": None, "goals": None, "assists": 2, "key_passes": 3}])


def cells(tag="td", **stats):
    return "<tr>" + "".join(f'<{tag} data-stat="{k}">{v}</{tag}>' for k, v in stats.items()) + "</tr>"


PAGE = ('<table id="stats_player_summary_bc307884"><thead></thead><tbody>'
        + cells(year_id="2021-2022", team='<a href="x">Charlotte</a>', comp_level="<span>1.</span> <a>MLS</a>",
                dom_lg_games="28", dom_lg_minutes="1,645", dom_lg_goals="3", dom_lg_assists="0",
                intl_cup_games="", all_games="28")
        + '</tbody><tfoot>' + cells(year_id="5 Seasons", team="3 Clubs", dom_lg_games="81") + '</tfoot></table>')


class Fbref(unittest.TestCase):
    def test_pages_are_read_per_competition_without_totals(self):
        stats = fbref_import.parse_stats(PAGE)
        self.assertEqual(stats, {"bc307884": [
            {"season": "2021-22", "team": "Charlotte", "competition": "MLS",
             "apps": 28, "minutes": 1645, "goals": 3, "assists": 0}]})
        out = fb.build(stats)
        self.assertEqual((out[0]["fbref_id"], out[0]["assists"], out[0]["clean_sheets"]),
                         ("bc307884", None, None))

    def test_keeper_cup_rows(self):
        page = ('<table id="stats_keeper_summary_53e360bb"><tbody>'
                + cells(year_id="2022", team="Charlotte", comp_level="1. MLS", dom_cup_games="1",
                        dom_cup_minutes="90", dom_cup_gk_goals_against="3", dom_cup_gk_clean_sheets="0")
                + "</tbody></table>")
        self.assertEqual(fbref_import.parse_stats(page)["53e360bb"], [
            {"season": "2022", "team": "Charlotte", "competition": "Domestic cups",
             "apps": 1, "minutes": 90, "goals_conceded": 3, "clean_sheets": 0}])


if __name__ == "__main__":
    unittest.main()
