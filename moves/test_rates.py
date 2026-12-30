"""python3 -m unittest discover moves"""
import unittest

import rates


def said(rate_at, seconds, who="0"):
    """What a writer says of itself, once a second."""
    return [{"who": who, "at": str(at), "rate": str(rate_at(at))} for at in seconds]


class Rates(unittest.TestCase):
    def test_a_rate_holds_for_the_time_before_it_was_said(self):
        spells = rates.spells_of([{"who": "0", "at": "0", "rate": "9"}, {"who": "0", "at": "4", "rate": "100"}, {"who": "0", "at": "20", "rate": "10"}], 1)
        self.assertEqual(rates.rate_in(spells, 0), (4 * 100 + 6 * 10) / 10)

    def test_the_writers_are_summed(self):
        both = said(lambda _: 30, range(21)) + said(lambda _: 12, range(21), "1")
        self.assertEqual(set(rates.windows(both, 2, 0)), {42})

    def test_the_slowest_ten_seconds_are_found_and_the_time_before_left_out(self):
        after = said(lambda at: 1 if at <= 10 else 50 if 30 < at <= 40 else 100, range(61))
        self.assertEqual(min(rates.windows(after, 1, 11)), 50)
        self.assertEqual(rates.windows(after, 1, 11)[-1], 100)

    def test_a_silent_writer_or_too_short_a_time_has_no_rate(self):
        self.assertEqual(rates.windows(said(lambda _: 30, range(21)), 2, 0), [])
        self.assertEqual(rates.windows(said(lambda _: 30, range(5)), 1, 0), [])
        self.assertEqual(rates.tell([], [], 1), [])


if __name__ == "__main__":
    unittest.main()
