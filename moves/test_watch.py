"""python3 -m unittest discover moves"""
import unittest

import watch
import watch_drain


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


class Placement(unittest.TestCase):
    def test_the_machine_is_shown_on_its_new_server_once_it_runs_there(self):
        seen = watch.Seen(at="one")
        watch.take_worker(seen, "the machine runs here before all of its memory came bytes=4194304", "two")
        self.assertEqual((seen.at, seen.runs), ("one", False))
        self.assertEqual(watch.progress(seen), [])
        watch.take_worker(seen, "a moved machine runs here, as it was told", "two")
        self.assertEqual((seen.at, seen.runs), ("two", True))
        self.assertIn("4 MiB were still to come", watch.progress(seen)[0])


class Drain(unittest.TestCase):
    def test_tells_each_thing_once_and_in_order(self):
        seen = watch_drain.Seen()
        for name, line in (("boot", "boot aaaaaaaaaa"), ("member", "serving"), ("check", "mch_1 runs on two, which is drained"),
                           ("log", "a moved machine runs here, as it was told id=mch_1"), ("member", "drained"), ("member", "drained"),
                           ("log", "a machine that moved away still needs pages from here"), ("boot", "silent"), ("boot", "silent"),
                           ("log", "every page of the moved machine is here id=mch_1"), ("boot", "silent"), ("boot", "silent"),
                           ("boot", "boot bbbbbbbbbb"), ("check", "PASS")):
            watch_drain.TAKES[name](seen, line)
        self.assertEqual(len(seen.told), 7)
        self.assertEqual((seen.at, seen.member, seen.silent), ("one", "drained", False))
        self.assertIn("is up again: boot aaaaaaaa was, bbbbbbbb is", seen.told[-1][1])
        self.assertTrue(seen.ended)

    def test_a_server_that_closed_its_logins_is_not_down_while_it_still_has_pages(self):
        seen = watch_drain.Seen()
        for name, line in (("boot", "boot aaaaaaaaaa"), ("check", "mch_1 runs on two, which is drained"), ("member", "drained"), ("boot", "silent")):
            watch_drain.TAKES[name](seen, line)
        self.assertEqual((seen.told[-1][1], watch_drain.stands(seen)[0]), (watch_drain.WAITS, "shutting down, and waits"))
        watch_drain.take_log(seen, "every page of the moved machine is here id=mch_1")
        watch_drain.take_boot(seen, "silent")
        self.assertEqual((seen.told[-1][1], watch_drain.stands(seen)[0]), (watch_drain.DOWN, "down"))


if __name__ == "__main__":
    unittest.main()
