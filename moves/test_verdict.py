"""What each kind of journal is worth: `python3 -m unittest discover moves`."""
import unittest

import verdict
import workload
from journal import events

M, A = "mch_1", "mch_1.7"
MOVE = f'virtax.machine{{virtax.machine.id={M} virtax.raft.position=40}}: '
SWITCH = f"T04 INFO {MOVE}w: the move's switch, step by step id={M} to=two attempt={A} held_us=140000"
RELEASE = f"T40 INFO w: the worker the machine moved to needs nothing more of it id={M} attempt={A} owed_ms=9"
PULL = f"T04 INFO w: the machine runs here before all of its memory came: the rest is asked for id={M} from=one attempt={A} bytes=4096"
RUN = f"T05 INFO w: a moved machine runs here, as it was told id={M} ran_us=8 restored=true"
RETRY = f"T09 INFO w: pages still to come are asked for again: no answer machine={M} attempt={A}"
CAME = f"T39 INFO w: every page of the moved machine is here id={M} attempt={A} bytes=4096"
LOST = f"T20 ERROR w: the pages still to come are lost, and the machine with them: gone id={M} attempt={A}"
ROUND = f"T03 INFO {MOVE}w: a round of the move went straight to the other worker id={M} round=0"
ABORT = f"T30 WARN {MOVE}w: the move is called off: its rounds cannot close: slowed id={M}"
SOURCE, TARGET = (ROUND, SWITCH, RELEASE), (PULL, RUN, CAME)


def record(**changed):
    return {"machine": M, "from": "one", "to": "two", "expected": "late", "vx_exit": 0, "shaped": {"one": True, "two": True},
            "after": {"on": "two", "phase": "running"}, **changed}


def judged(source=SOURCE, target=TARGET, found=None, **changed):
    said = [events("\n".join(lines), M) for lines in (source, target)]
    return verdict.judge(record(**changed), *said, found or workload.Found())


class LateMove(unittest.TestCase):
    def expect(self, status, result):
        self.assertEqual(result.status, status, result.reasons)
        self.assertEqual(result.exit == 0, status in ("PASS", "EXPECTED_ABORT"))

    def test_passes_when_all_of_it_is_shown(self):
        self.expect("PASS", judged())

    def test_a_retry_passes_only_with_the_last_page_after_it(self):
        self.expect("INCOMPLETE", judged(target=(PULL, RUN, RETRY)))
        self.expect("PASS", judged(target=(PULL, RUN, RETRY, CAME)))

    def test_an_empty_journal_shows_nothing(self):
        self.expect("INCOMPLETE", judged(target=()))
        self.expect("INCOMPLETE", judged(source=()))

    def test_every_step_must_be_shown(self):
        self.expect("INCOMPLETE", judged(source=(ROUND, SWITCH)))
        self.expect("INCOMPLETE", judged(target=(PULL, CAME)))
        self.expect("INCOMPLETE", judged(expired=True))

    def test_another_attempts_end_is_not_this_ones(self):
        self.expect("INCOMPLETE", judged(target=(PULL, RUN, CAME.replace(A, "mch_1.6"))))
        self.expect("INCOMPLETE", judged(source=(SWITCH, RELEASE.replace(A, "mch_1.6"))))

    def test_journals_that_name_no_attempt_are_not_enough(self):
        self.expect("INCOMPLETE", judged(*([line.replace(f" attempt={A}", "") for line in side] for side in (SOURCE, TARGET))))

    def test_another_machines_journal_is_not_read(self):
        self.expect("INCOMPLETE", judged(target=[line.replace(M, "mch_12") for line in TARGET]))

    def test_lost_pages_fail_even_beside_a_last_page(self):
        self.expect("FAIL", judged(target=(PULL, RUN, LOST)))
        self.expect("FAIL", judged(target=(PULL, RUN, CAME, LOST)))

    def test_the_wrong_server_fails(self):
        self.expect("FAIL", judged(after={"on": "one", "phase": "running"}))
        self.expect("FAIL", judged(after={"on": "two", "phase": "stopped"}))
        self.expect("INCOMPLETE", judged(after={}))

    def test_a_setup_that_failed_or_is_not_known(self):
        self.expect("FAIL", judged(shaped={"one": True, "two": False}))
        self.expect("INCOMPLETE", judged(shaped=None))
        self.expect("FAIL", judged(vx_exit=1))

    def test_what_the_programs_found_counts(self):
        self.expect("FAIL", judged(found=workload.Found(wrong=["a page"])))
        self.expect("INCOMPLETE", judged(found=workload.Found(unshown=["a writer"])))

    def test_a_move_that_ended_the_ordinary_way_is_not_a_late_one(self):
        self.expect("FAIL", judged(source=(SWITCH,), target=(RUN,)))
        self.expect("PASS", judged(source=(SWITCH,), target=(RUN,), expected="ordinary"))


class Fault(unittest.TestCase):
    def status(self, source=SOURCE, target=TARGET, **changed):
        asked = {"kind": "cut", "on": "two", "began": "T10", "happened": True, **changed}
        return judged(source, target, fault=asked).status

    def test_must_have_happened_while_pages_came(self):
        self.assertEqual(self.status(), "PASS")
        self.assertEqual(self.status(happened=False), "INCOMPLETE")
        self.assertEqual(self.status(began="T04"), "INCOMPLETE")
        self.assertEqual(self.status(began="T50"), "INCOMPLETE")

    def test_on_the_old_server_is_held_against_its_own_clock(self):
        self.assertEqual(self.status(on="one"), "PASS")
        self.assertEqual(self.status(on="one", began="T45"), "INCOMPLETE")


class ExpectedAbort(unittest.TestCase):
    stays = {"expected": "abort", "vx_exit": 1, "after": {"on": "one", "phase": "running"}}

    def test_only_for_the_move_that_was_to_be_called_off(self):
        self.assertEqual(judged((ROUND, ABORT), (), **self.stays).status, "EXPECTED_ABORT")
        self.assertEqual(judged((ROUND, ABORT), ()).status, "FAIL")

    def test_a_move_that_went_on_or_ended_otherwise_fails(self):
        self.assertEqual(judged(**{**self.stays, "vx_exit": 0}).status, "FAIL")
        other = ABORT.replace("its rounds cannot close", "the other worker is gone")
        self.assertEqual(judged((ROUND, other), (), **self.stays).status, "FAIL")

    def test_the_machine_must_still_run_where_it_was(self):
        self.assertEqual(judged((ROUND, ABORT), (), **{**self.stays, "after": {}}).status, "INCOMPLETE")
        self.assertEqual(judged((ROUND,), (), **self.stays).status, "INCOMPLETE")


class Drain(unittest.TestCase):
    drained = {"drained": "T20", "seconds": 16}
    reboot = {"status": 0, "boot_before": "a", "boot_after": "b", "asked": "T21", "waited": ["T22", "T39"],
              "went_down": "T45", "came_up": "T90", "alive": True}

    def status(self, drain=None, source=SOURCE, **changed):
        return judged(source, drain=drain or self.drained, reboot={**self.reboot, **changed}).status

    def test_a_drain_passes_once_virtax_says_so_and_the_last_page_went(self):
        self.assertEqual(judged(drain=self.drained).status, "PASS")
        self.assertEqual(judged(drain={"drained": "", "seconds": 600}).status, "INCOMPLETE")
        self.assertEqual(judged((ROUND, SWITCH), drain=self.drained).status, "INCOMPLETE")

    def test_a_restart_passes_only_if_the_server_waited_and_came_back(self):
        self.assertEqual(self.status(), "PASS")
        self.assertEqual(self.status(boot_after="a"), "INCOMPLETE")
        self.assertEqual(self.status(boot_after=""), "INCOMPLETE")
        self.assertEqual(self.status(waited=[]), "INCOMPLETE")
        self.assertEqual(self.status(alive=False), "INCOMPLETE")
        self.assertEqual(self.status(status=1), "FAIL")

    def test_a_connection_that_the_restart_ended_is_no_failure_and_no_proof(self):
        self.assertEqual(self.status(status=255), "PASS")
        self.assertEqual(self.status(status=255, boot_after="a"), "INCOMPLETE")

    def test_a_server_that_went_down_before_the_last_page_had_gone_shows(self):
        self.assertEqual(self.status(went_down="T30"), "INCOMPLETE")

    def test_a_drain_that_is_held_up_may_try_many_times(self):
        again = ABORT.replace("position=40", "position=41")
        stays = {**ExpectedAbort.stays, "expected": "held-up"}
        kept = {"drained": "", "seconds": 600}
        self.assertEqual(judged((ROUND, ABORT, again), (), drain=kept, **stays).status, "EXPECTED_ABORT")
        self.assertEqual(judged((ROUND, ABORT, again), (), drain=self.drained, **stays).status, "FAIL")


if __name__ == "__main__":
    unittest.main()
