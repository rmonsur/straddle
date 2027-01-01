"""python3 -m unittest discover moves"""
import unittest

import rates


def said(rate_at, seconds, who="0"):
    """What a writer says of itself, once a second."""
    return [{"who": who, "at": str(at), "rate": str(rate_at(at))} for at in seconds]


class Rates(unittest.TestCase):
    def test_running_totals_match_each_fractional_window(self):
        samples = []
        for n, step in enumerate((0.25, 0.8, 1.75, 12.35)):
            times = [1000.01 + n / 4 + i * step for i in range(240)]
            samples.extend(said(lambda at: int(at * 30) % 81, times, str(n)))
        spells = rates.spells_of(samples, 4)
        expected = [rates.rate_in(spells, start) for start in range(1004, 1050)]
        actual = rates.windows(samples, 4, 1003.25)
        self.assertEqual(len(actual), len(expected))
        for got, wanted in zip(actual, expected):
            self.assertAlmostEqual(got, wanted, places=8)
        self.assertEqual(rates.windows(samples, 4, 1003.25, last_only=True), expected[-1:])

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
