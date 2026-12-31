"""The second announced benchmark: python3 -m unittest discover moves"""
import sys
import types
import unittest
from collections import Counter
from pathlib import Path
from unittest import mock

import stress
import timed
import transactions
import writer

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "bench"))
import plan
import plan_second

BOOT = "boot 1b4e28ba\n"
GOOD = (f"{BOOT}began\nstress-ng: info:  [7] dispatching hogs: 4 vm\nstress-ng: metrc: [7] vm   123456    360.02    900.00\n"
        f"stress-ng: info:  [7] skipped: 0\nstress-ng: info:  [7] passed: 4: vm (4)\nstress-ng: info:  [7] failed: 0\nexit 0\n{BOOT}")


class Plan(unittest.TestCase):
    def test_each_build_is_once_at_each_place_and_shares_its_moment_with_its_block(self):
        for number in range(12):
            slots = plan_second.slots(7, str(number))
            self.assertEqual(len({slot["slot"] for slot in slots}), 44)
            for workload, controls in plan_second.WORKLOADS.items():
                blocks = [[slot for slot in slots if (slot["block"], slot["workload"]) == (block, workload)] for block in (1, 2, 3)]
                orders = [[slot["arm"] for slot in block if slot["arm"] in plan.ARMS] for block in blocks]
                self.assertTrue(all(len({order[at] for order in orders}) == 3 for at in range(3)))
                for block in blocks:
                    self.assertEqual(Counter(slot["arm"] for slot in block), Counter((*plan.ARMS, *controls)))
                    self.assertEqual(len({(slot["seed"], slot["after_s"]) for slot in block}), 1)
            self.assertTrue(all(60 <= slot["after_s"] <= 90 for slot in slots))
            swept = [(slot["load"], slot["arm"]) for slot in slots if slot["block"] == plan_second.SWEEP]
            self.assertEqual(sorted(swept), sorted((load, arm) for load in plan_second.LOADS for arm in plan_second.SWEPT))

    def test_another_number_gives_another_order(self):
        self.assertGreater(len({tuple(slot["arm"] for slot in plan_second.slots(7, str(number))) for number in range(20)}), 15)

    def test_it_is_read_as_it_was_written(self):
        slots = plan_second.slots(7, "ab")
        self.assertEqual(plan.read(plan.written(slots, plan_second.COLUMNS)), [{name: str(said) for name, said in slot.items()} for slot in slots])


class Stress(unittest.TestCase):
    def test_it_must_run_before_and_find_all_right_at_its_end(self):
        before = f"{BOOT}began\n"
        self.assertEqual((stress.check(before, GOOD).wrong, stress.check(before, GOOD).unshown), ([], []))
        for text in (GOOD.replace("exit 0", "exit 2"), GOOD.replace("1b4e28ba", "other", 1), GOOD + GOOD, GOOD.replace("skipped", "fail: [7] vm: detected 3 bit errors")):
            self.assertTrue(stress.check(before, text).wrong)
        for text in ("", GOOD.replace("exit 0\n", ""), GOOD.replace("passed: 4: vm (4)", "passed: 3: vm (3)"), before):
            self.assertTrue(stress.check(before, text).unshown)
        self.assertTrue(stress.check("", GOOD).unshown)
        self.assertTrue(stress.check(GOOD, GOOD).unshown)


class Timed(unittest.TestCase):
    def ask(self, files):
        kept = types.SimpleNamespace(keep=mock.Mock())
        with mock.patch.object(timed, "cluster") as cluster, mock.patch.object(timed, "told", side_effect=lambda _, kind: files.get(kind, "")), \
                mock.patch.object(timed.time, "sleep"), mock.patch.object(timed.time, "monotonic", side_effect=range(0, 9000, 50)), mock.patch("builtins.print"):
            done = timed.move({"machine": "mch_1", "to": "two"}, {"go": [100.0, 100.5], "target_s": 63.0}, kept, 300)
        return done, cluster.call_args.args

    def test_the_move_is_asked_for_by_the_servers_clock(self):
        done, asked = self.ask({"asked": "163.52", "answered": "246.9", "exit": "0", "out": "moved"})
        self.assertEqual(asked[:2], ("vx-at", "163.5"))
        self.assertEqual((done["vx_exit"], done["vx_seconds"], done["timing"]["load_s"]), (0, 83.4, 63.02))

    def test_a_move_without_an_end_is_no_answer(self):
        done, _ = self.ask({"asked": "163.52"})
        self.assertEqual((done["vx_exit"], done["vx_seconds"], done["timing"]["load_s"]), (None, None, 63.02))
        self.assertNotIn("load_s", self.ask({})[0]["timing"])


class Pace(unittest.TestCase):
    def test_a_writer_keeps_to_its_pace_once_its_memory_is_full(self):
        clock = {"now": 0.0}
        said = []

        def sleep(seconds):
            clock["now"] += seconds
            if clock["now"] > 10:
                raise KeyboardInterrupt

        fake = types.SimpleNamespace(monotonic=lambda: clock["now"], sleep=sleep, time=lambda: clock["now"])
        with mock.patch.object(writer, "time", fake), mock.patch("builtins.print", side_effect=lambda *words, **_: said.append(words[0])):
            with self.assertRaises(KeyboardInterrupt):
                writer.write(0, 4 << 20, "b", "r", 4e6)
        rates = [int(line.split(" MB/s")[0].split()[-1]) for line in said[2:]]
        self.assertTrue(rates and all(3 <= rate <= 5 for rate in rates), rates)


class Span(unittest.TestCase):
    def test_a_moment_between_two_seconds_is_kept(self):
        log = "".join(f"0 {n} 1000 0 {100 + n} 500000\n" for n in range(20))
        self.assertTrue(transactions.summary(transactions.spans(log, 100, 5.02, 20)))


if __name__ == "__main__":
    unittest.main()
