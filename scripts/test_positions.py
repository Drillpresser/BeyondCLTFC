"""Tests for the shared position codes. Run: python -m unittest test_positions (from scripts/)."""
import unittest

from positions import position


class PositionTest(unittest.TestCase):
    def test_labels(self):
        for code, labels in {
            "DF": ["Defender", "Left-Back", "Right-Back", "Center-back", "Centre-Back", "Defense", "Full-back", "DF"],
            "MF": ["Midfielder", "Attacking Midfielder", "Defensive Midfield", "Winger", "Left Wing", "CDM", "CAM", "ML", "MR"],
            "FW": ["Striker", "Forward", "Attacker", "Centre-Forward"],
            "GK": ["Goalkeeper", "GK"],
        }.items():
            for label in labels:
                self.assertEqual(position(label), code, label)

    def test_fbref(self):
        for value, code in {"DF (CB)": "DF", "FW-MF": "FW", "DF-MF": "DF", "FW-MF (AM, right)": "MF",
                            "DF-MF (FB-WM, right)": "DF", "DF-MF (CB-DM-FB)": "DF", "MF (AM-CM-DM)": "MF"}.items():
            self.assertEqual(position(value), code, value)

    def test_several_none_and_unknown(self):
        self.assertEqual(position(["forward", "midfielder", "winger"]), "MF")
        self.assertEqual(position(["forward", "midfielder"]), "FW")
        for empty in (None, "", [], "Manager"):
            self.assertIsNone(position(empty))
        with self.assertRaises(ValueError):
            position("Sweeper keeper")


if __name__ == "__main__":
    unittest.main()
