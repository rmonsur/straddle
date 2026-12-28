"""python3 -m unittest discover moves"""
import unittest

import watch


class Graph(unittest.TestCase):
    def test_draws_against_the_highest_rate_even_once_it_is_out_of_sight(self):
        slowed = [800.0, 800.0] + [200.0] * (4 * watch.WIDTH)
        bars, top = watch.graph(slowed)
        self.assertEqual(top, 800)
        self.assertEqual(bars, watch.BARS[2] * watch.WIDTH)

    def test_draws_nothing_before_the_first_reading(self):
        self.assertEqual(watch.graph([]), ("", 1))


class Orders(unittest.TestCase):
    def test_a_rate_is_by_the_clock_of_the_client(self):
        seen = watch.Seen()
        watch.take_orders(seen, "10.0 200")
        watch.take_orders(seen, "10.5 600")
        self.assertEqual((seen.rates, seen.orders), ([400.0], 300))

    def test_passes_over_what_is_not_a_reading(self):
        seen = watch.Seen()
        watch.take_orders(seen, "no such file")
        self.assertEqual(seen.rates, [])


if __name__ == "__main__":
    unittest.main()
