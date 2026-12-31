"""python3 -m unittest discover moves"""
import unittest

import record


class Comparable(unittest.TestCase):
    def test_not_known_is_not_none(self):
        self.assertEqual(record.not_comparable({"format": 2, "beside": []}), [])
        for left in ({}, {"beside": None}, {"beside": ["database"]}, {"format": 3, "beside": []}, {"format": 3, "beside": [], "beside_after": ["database"]}):
            self.assertTrue(record.not_comparable(left), left)
        self.assertEqual(record.not_comparable({"format": 3, "beside": [], "beside_after": []}), [])


class Builds(unittest.TestCase):
    def test_a_build_must_be_the_one_it_is_called_and_the_same_on_both(self):
        stock, off, on = ({"built_from": by + "1", "move_late": late} for by, late in (("virtax@", "0"), ("virtax-straddle@", "0"), ("virtax-straddle@", "1")))
        for name, build, late, right in (("stock", stock, False, True), ("off", off, False, True), ("on", on, True, True), ("off", on, False, False),
                                         ("stock", off, False, False), ("", off, True, False), ("", on, True, True)):
            self.assertEqual(not record.wrong_builds({"build": name, "builds": {"one": build, "two": build}}, late), right, (name, build))
        self.assertTrue(record.wrong_builds({"builds": {"one": off, "two": on}}, False))


if __name__ == "__main__":
    unittest.main()
