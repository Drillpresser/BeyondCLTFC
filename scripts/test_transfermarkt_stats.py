import unittest

import import_transfermarkt_stats as imp
import table_player_seasons_transfermarkt as table


def header(*titles):
    return ('<div class="grid-row"><button>Season </button><button>Competition </button><button>Club </button>'
            + "".join(f'<button><img class="icon" alt="{t}" title="{t}"></button>' for t in titles) + "</div>")


def row(season, comp, club, *values):
    apps, *rest = values
    return (f'<div role="row" class="grid-row"><div class="tm-grid__cell x">{season}</div>'
            f'<a href="/c" class="tm-grid__cell align-left"><img alt="Long" title="Long"> {comp}</a>'
            f'<div class="grid__cell ac"><a href="/v" title="{club}"><picture><img alt="{club}"></picture></a></div>'
            f'<a href="/d" class="tm-grid__cell">{apps}</a>'
            + "".join(f'<div class="tm-grid__cell">{v}</div>' for v in rest) + "</div>")


def page(*rows, count=None, titles=("Appearances", "Goals", "Minutes played")):
    return ('<link rel="canonical" href="https://www.transfermarkt.us/a/leistungsdatendetails/spieler/972143">'
            f'<div role="table" aria-rowcount="{len(rows) if count is None else count}">' + header(*titles)
            + '<div role="rowgroup">' + "".join(rows) + "</div></div>")


class Parse(unittest.TestCase):
    def test_rows(self):
        pid, rows = imp.parse(page(row("25/26", "MLS", "Charlotte FC", "2", "-", "1,649&#39;"),
                                   row("2022", "Leagues Cup", "A &amp; B", "-", "-", "-")))
        self.assertEqual(pid, "972143")
        self.assertEqual(rows, [
            {"season": "2025-26", "competition": "MLS", "club": "Charlotte FC", "apps": 2, "minutes": 1649},
            {"season": "2022", "competition": "Leagues Cup", "club": "A & B"}])

    def test_goalkeeper_columns(self):
        _, rows = imp.parse(page(row("99/00", "MLS", "X", "4", "5", "1"),
                                 titles=("Appearances", "Goals conceded", "Clean sheets")))
        self.assertEqual(rows[0]["season"], "1999-00")
        self.assertEqual((rows[0]["goals_conceded"], rows[0]["clean_sheets"]), (5, 1))

    def test_missed_rows_and_unknown_columns_are_errors(self):
        with self.assertRaises(ValueError):
            imp.parse(page(row("2022", "MLS", "X", "1", "1", "1"), count=2))
        with self.assertRaises(ValueError):
            imp.parse(page(row("2022", "MLS", "X", "1"), titles=("Points",)))


class Table(unittest.TestCase):
    def test_playoffs_national_teams_and_blanks(self):
        base = {"season": "2022", "club": "Charlotte FC", "apps": 1, "goals": 0}
        raw = {"7": [{**base, "competition": "MLS"}, {**base, "competition": "MLS Cup Playoffs"},
                     {**base, "competition": "US Open Cup"}, {**base, "competition": "Euro", "club": "Poland U21"},
                     {**base, "competition": "Club Friendlies"},
                     {"season": "2021", "club": "Charlotte FC", "competition": "MLS"},
                     {**base, "season": "-", "competition": "U23 Cup"}]}
        out = table.build(raw, {"Poland"})
        self.assertEqual([(r["competition"], r["stage"]) for r in out],
                         [("MLS", "regular"), ("MLS", "playoffs"), ("US Open Cup", None)])
        self.assertEqual((out[0]["transfermarkt_id"], out[0]["team"], out[0]["goals"], out[0]["minutes"]),
                         ("7", "Charlotte FC", None, None))


if __name__ == "__main__":
    unittest.main()
