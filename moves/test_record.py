"""python3 -m unittest discover moves"""
import unittest

import programs
import record


class Comparable(unittest.TestCase):
    def test_not_known_is_not_none(self):
        self.assertEqual(record.not_comparable({"format": 2, "beside": []}), [])
        for left in ({}, {"beside": None}, {"beside": ["database"]}, {"format": 3, "beside": []}, {"format": 3, "beside": [], "beside_after": ["database"]}):
            self.assertTrue(record.not_comparable(left), left)
        self.assertEqual(record.not_comparable({"format": 3, "beside": [], "beside_after": []}), [])

    def test_a_move_that_was_asked_for_late_says_so(self):
        whole = {"format": 3, "beside": [], "beside_after": []}
        for load, right in ((63.0, True), (63.9, True), (89.4, False), (61.0, False)):
            self.assertEqual(not record.not_comparable({**whole, "timing": {"target_s": 63, "load_s": load}}), right, load)
        self.assertEqual(record.not_comparable({**whole, "timing": None}), [])

    def test_a_wait_says_how_long_the_load_had_run(self):
        self.assertEqual(programs.wait_until(63, 89.4), {"target_s": 63, "load_s": 89.4})
        waited = programs.wait_until(0.2, 0.0)
        self.assertGreaterEqual(waited["load_s"], 0.2)


class Builds(unittest.TestCase):
    def test_a_build_must_be_the_one_it_is_called_and_the_same_on_both(self):
        stock, off, on = ({"built_from": by + "1", "move_late": late} for by, late in (("virtax@", "0"), ("virtax-straddle@", "0"), ("virtax-straddle@", "1")))
        for name, build, late, right in (("stock", stock, False, True), ("off", off, False, True), ("on", on, True, True), ("off", on, False, False),
                                         ("stock", off, False, False), ("", off, True, False), ("", on, True, True)):
            self.assertEqual(not record.wrong_builds({"build": name, "builds": {"one": build, "two": build}}, late), right, (name, build))
        self.assertTrue(record.wrong_builds({"builds": {"one": off, "two": on}}, False))


if __name__ == "__main__":
    unittest.main()
