"""python3 -m unittest discover moves"""
import json
import unittest

import for_site


class Site(unittest.TestCase):
    def test_its_numbers_are_what_the_evidence_makes_of_them(self):
        self.assertTrue(for_site.DATA.read_text() == for_site.text(), "run moves/for_site.py")

    def test_each_compared_move_has_a_line_that_begins_before_it(self):
        lines = json.loads(for_site.DATA.read_text())["speed"]
        self.assertEqual(len(lines), 9)
        self.assertTrue(all(line["points"][0][0] < 0 < line["points"][-1][0] for line in lines))


if __name__ == "__main__":
    unittest.main()
