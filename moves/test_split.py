"""python3 -m unittest discover moves"""
import unittest

import split

M = "mch_1"


def vmm(pid, cpu, link, second_of="", used=1.0, counts=(0, 10, 20, 0)):
    return {"pid": pid, "second_of": second_of, "links": [link] if link else [], "cpus": {cpu: used} if cpu else {}, "counts": counts}


def cluster(used=1.0, first=(0, 10, 20, 0), second=(0, 20, 10, 0), pid=7):
    """Two machines on two servers at once, and an ordinary VMM."""
    return {"one": [vmm(3, "virtax-cpu-0", [5001, 7301], counts=(0, 90, 90, 0)), vmm(4, "virtax-cpu-0", [5000, 7300], used=used, counts=first), vmm(5, "", None)],
            "two": [vmm(8, "virtax-cpu-1", [7301, 5001], "mch_2", counts=(0, 90, 90, 0)), vmm(pid, "virtax-cpu-1", [7300, 5000], M, used, second)]}


class Pair(unittest.TestCase):
    def test_each_of_two_machines_at_once_has_its_own_sides(self):
        sides, _ = split.pair(M, cluster())
        self.assertEqual((sides["one"]["pid"], sides["two"]["pid"]), (4, 7))
        sides, _ = split.pair("mch_2", cluster())
        self.assertEqual((sides["one"]["pid"], sides["two"]["pid"]), (3, 8))

    def test_the_second_side_may_be_on_the_first_server(self):
        turned = {"one": cluster()["two"], "two": cluster()["one"]}
        self.assertEqual(split.pair(M, turned)[0]["two"]["pid"], 4)

    def test_what_is_not_there_or_there_twice_is_no_pair(self):
        self.assertIsNone(split.pair("mch_3", cluster())[0])
        twice = cluster()
        twice["one"].append(vmm(9, "virtax-cpu-0", [5000, 7300]))
        self.assertIsNone(split.pair(M, twice)[0])
        alone = {**cluster(), "one": [vmm(4, "virtax-cpu-0", [6000, 7300])]}
        self.assertIsNone(split.pair(M, alone)[0])


class Missing(unittest.TestCase):
    later = dict(used=5.0, first=(0, 50, 80, 0), second=(0, 80, 50, 0))

    def missing(self, console=split.WORK_DID, status=0, commands=("straddle-work",), **changed):
        before, now = split.pair(M, cluster())[0], split.pair(M, cluster(**{**self.later, **changed}))[0]
        return split.missing(before, now, console, status, commands)

    def test_nothing_when_both_ran_and_pages_went_both_ways(self):
        self.assertEqual(self.missing(), [])
        self.assertEqual(self.missing(console="2", commands=("nproc",)), [])

    def test_one_reading_shows_nothing(self):
        self.assertTrue(split.missing(None, split.pair(M, cluster())[0], split.WORK_DID, 0, ["straddle-work"]))

    def test_standing_still_shows(self):
        self.assertTrue(self.missing(used=1.0))
        self.assertTrue(self.missing(first=(0, 10, 20, 0), second=(0, 20, 10, 0)))

    def test_pages_that_the_other_never_sent_show(self):
        self.assertTrue(self.missing(second=(0, 500, 50, 0)))

    def test_another_process_is_another_machine(self):
        self.assertTrue(self.missing(pid=70))

    def test_the_console_counts(self):
        self.assertTrue(self.missing(status=1))
        self.assertTrue(self.missing(status=None))
        self.assertTrue(self.missing(console="664578 primes"))


if __name__ == "__main__":
    unittest.main()
