"""The benchmark's own rules: python3 -m unittest discover moves"""
import json
import sys
import unittest
from pathlib import Path

import transactions
import verdict
import workload
from test_verdict import ABORT, PULL, ROUND, RUN, SOURCE, SWITCH, TARGET, A, M, at, events, record

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "bench"))
import ledger
import outcome
import plan

PLAIN = RUN.replace(f' attempt="{A}"', "")
OUT = "number of transactions actually processed: 200\nnumber of failed transactions: 0 (0.000%)\nexit 0\n"
SECONDS = "0 120\n1 80\n"
SUMS = "history 200|missing 0|balances 0|malformed 0|sizes 0"


class Plan(unittest.TestCase):
    def test_every_arm_has_one_slot_in_each_block_with_one_seed_and_moment(self):
        slots = plan.slots(7, "ab")
        self.assertEqual(plan.read(plan.written(slots)), [{name: str(said) for name, said in slot.items()} for slot in slots])
        self.assertEqual(len({slot["slot"] for slot in slots}), 11)
        for name, rate, has_still in plan.BLOCKS:
            block = [slot for slot in slots if (slot["workload"], slot["rate"]) == (name, rate)]
            self.assertEqual(sorted(slot["arm"] for slot in block), sorted((*plan.ARMS, *(["none"] if has_still else []))))
            self.assertEqual(len({(slot["seed"], slot["after_s"]) for slot in block}), 1)
            self.assertTrue(all(60 <= slot["after_s"] <= 90 for slot in block))

    def test_another_number_gives_another_order(self):
        orders = {tuple(slot["arm"] for slot in plan.slots(7, str(number))) for number in range(20)}
        self.assertGreater(len(orders), 5)


class Ledger(unittest.TestCase):
    def written(self, *events):
        text = ""
        for event, slot in events:
            text += ledger.added(text, event, {"slot": slot}, "now") + "\n"
        return text

    def test_a_line_that_was_changed_or_taken_out_shows(self):
        whole = self.written(("START", "a"), ("END", "a"), ("START", "b"), ("END", "b"))
        self.assertEqual(ledger.broken(whole), [])
        lines = whole.splitlines(keepends=True)
        for changed in ("".join(lines[:1] + lines[2:]), whole.replace('"slot": "a"', '"slot": "c"', 1), "".join(lines[2:])):
            self.assertTrue(ledger.broken(changed))

    def test_a_run_without_an_end_or_begun_twice_shows(self):
        self.assertTrue(ledger.broken(self.written(("START", "a"))))
        self.assertTrue(ledger.broken(self.written(("START", "a"), ("END", "a"), ("START", "a"), ("END", "a"))))
        self.assertTrue(ledger.broken(self.written(("END", "a"))))


class Pgbench(unittest.TestCase):
    def test_the_database_must_hold_what_the_client_was_told(self):
        self.assertEqual((transactions.check(OUT, SUMS, "", SECONDS).wrong, transactions.check(OUT, SUMS, "", SECONDS).unshown), ([], []))
        for name in transactions.ZERO:
            self.assertTrue(transactions.check(OUT, SUMS.replace(f"{name} 0", f"{name} 2"), "", SECONDS).wrong)
        self.assertTrue(transactions.check(OUT.replace("exit 0", "exit 2"), SUMS, "", SECONDS).wrong)
        self.assertTrue(transactions.check(OUT.replace("transactions: 0", "transactions: 3"), SUMS, "", SECONDS).wrong)
        self.assertTrue(transactions.check("", SUMS, "", SECONDS).unshown)
        self.assertTrue(transactions.check(OUT, "ERROR", "", SECONDS).unshown)
        self.assertTrue(transactions.check(OUT, SUMS.replace("200", "199"), "", SECONDS).wrong)
        self.assertTrue(transactions.check(OUT + OUT, SUMS, "", SECONDS).unshown)
        self.assertTrue(transactions.check(OUT, SUMS, "", "0 120\n2 80\n").unshown)

    def test_a_connection_that_hangs_shows_beside_one_that_goes_on(self):
        log = "".join(f"0 {n} 1000 0 {100 + n} 0\n" for n in range(20)) + "1 0 1000 0 100 0\n1 1 9000000 0 115 0\n"
        said = transactions.spans(log, 100, 5, 20).splitlines()
        self.assertIn("longest between two of one connection 1000 ms", said[0])
        self.assertIn("longest 9000 ms, longest between two of one connection 15000 ms", said[1])
        self.assertIn("0 seconds with none", said[1])

    def test_each_second_is_counted_from_where_the_first_began(self):
        log = "0 0 500000 0 100 700000\n0 1 1000 0 101 100000\n1 0 1000 0 103 300000\n"
        self.assertEqual(transactions.each_second(log), "0 2\n1 0\n2 0\n3 1\n")
        self.assertEqual(transactions.each_second(""), "")


class Outcome(unittest.TestCase):
    def word(self, source, target, arm, found=None, **changed):
        late = "1" if arm == "on" else "0"
        build = {**record()["builds"]["one"], "move_late": late, "built_from": "virtax@0.1.23" if arm in ("stock", "none") else "virtax-straddle@1"}
        now = record(expected="open", builds={"one": build, "two": build}, build="stock" if arm == "none" else arm, **changed)
        sides, found = [events(at("\n".join(lines)), M) for lines in (source, target)], found or workload.Found()
        ended = now if now["expected"] == "still" else {**now, "expected": verdict.ended_as(now, *sides)}
        return outcome.outcome(now, *sides, verdict.judge(ended, *sides, found), found, arm)

    def test_each_end_has_its_word(self):
        stays = {"after": {"on": "one", "phase": "running"}, "vx_exit": verdict.VX_CALLED_OFF}
        self.assertEqual(self.word(SOURCE, TARGET, "on"), "COMPLETE_LATE")
        self.assertEqual(self.word((ROUND, SWITCH), (PLAIN,), "stock"), "COMPLETE_ORDINARY")
        self.assertEqual(self.word((ROUND, ABORT), (), "stock", **stays), "POLICY_ABORT")
        self.assertEqual(self.word((ROUND, ABORT.replace("its rounds cannot close", "the disk is behind")), (), "on", **stays), "ABORTED_FOR_ANOTHER_REASON")
        self.assertEqual(self.word((ROUND, SWITCH), (PULL, RUN), "on"), "INCOMPLETE")
        self.assertEqual(self.word(SOURCE, TARGET, "off"), "INVALID_SETUP")
        self.assertEqual(self.word(SOURCE, TARGET, "on", workload.Found(wrong=["a page"])), "LOSS_OR_CORRUPTION")

    def test_a_run_without_a_move(self):
        now = {**record(expected="still", after={"on": "one", "phase": "running"}), "vx_exit": None}
        self.assertEqual(verdict.judge(now, [], [], workload.Found()).status, "PASS")
        self.assertEqual(verdict.judge(now, events(at(ROUND), M), [], workload.Found()).status, "FAIL")


if __name__ == "__main__":
    unittest.main()
