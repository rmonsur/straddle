"""What each kind of journal is worth: `python3 -m unittest discover moves`."""
import json
import re
import unittest

import verdict
import workload
from journal import events

M, A = "mch_1", "mch_1.7"
MOVE = f'virtax.machine{{virtax.machine.id={M} virtax.raft.position=40}}: '
SWITCH = f"T04 INFO {MOVE}w: the move's switch, step by step id={M} to=two attempt={A} held_us=140000"
RELEASE = f"T40 INFO w: the worker the machine moved to needs nothing more of it id={M} attempt={A} owed_ms=9"
PULL = f"T04 INFO w: the machine runs here before all of its memory came: the rest is asked for id={M} from=one attempt={A} bytes=4096"
RUN = f'T05 INFO w: a moved machine runs here, as it was told id={M} attempt="{A}" ran_us=8 restored=true'
RETRY = f"T09 INFO w: pages still to come are asked for again: no answer machine={M} attempt={A}"
CAME = f"T39 INFO w: every page of the moved machine is here id={M} attempt={A} bytes=4096"
LOST = f"T20 ERROR w: the pages still to come are lost, and the machine with them: gone id={M} attempt={A}"
ROUND = f"T03 INFO {MOVE}w: a round of the move went straight to the other worker id={M} round=0 sent_bytes=4096"
ABORT = f"T30 WARN {MOVE}w: the move is called off: its rounds cannot close: slowed id={M}"
SOURCE, TARGET = (ROUND, SWITCH, RELEASE), (PULL, RUN, CAME)


def at(text):
    """T07 is the seventh second of the test's own day."""
    return re.sub(r"\bT(\d\d)\b", lambda second: f"2026-12-30T00:{int(second[1]) // 60:02}:{int(second[1]) % 60:02}.000000Z", text)


def record(**changed):
    both = {"one": "x", "two": "x"}
    link = {name: {"before": 0, "after": 10000, "stayed": True} for name in both}
    whole = {"format": verdict.FORMAT, "machine": M, "from": "one", "to": "two", "expected": "late", "rate": "1gbit", "vx_exit": 0,
             "shaped": {"one": True, "two": True}, "after": {"on": "two", "phase": "running"}, "expired": False, "link": link,
             "cursors": both, "builds": both, "revisions": both, "machine_is": both, "clocks": both,
             "began": {"one": "T01", "two": "T01"}, "ended": {"one": "T99", "two": "T99"}, **changed}
    return json.loads(at(json.dumps(whole)))


def judged(source=SOURCE, target=TARGET, found=None, **changed):
    said = [events(at("\n".join(lines)), M) for lines in (source, target)]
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

    def test_both_servers_networks_must_be_known_and_have_carried_the_move(self):
        self.expect("INCOMPLETE", judged(shaped={"one": True}))
        for link in ({}, {"one": {"before": 0, "after": 10000, "stayed": True}},
                     {name: {"before": 0, "after": 10, "stayed": True} for name in ("one", "two")},
                     {name: {"before": 0, "after": 10000, "stayed": False} for name in ("one", "two")}):
            self.expect("INCOMPLETE", judged(link=link))

    def test_a_worker_that_started_again_asks_for_all_and_is_sent_what_it_lacks(self):
        again = PULL.replace("T04", "T10").replace("bytes=4096", "bytes=99999999")
        self.expect("PASS", judged(target=(PULL, RUN, again, CAME)))

    def test_a_journal_that_names_another_server_is_wrong(self):
        self.expect("FAIL", judged(source=(ROUND, SWITCH.replace("to=two", "to=one"), RELEASE)))
        self.expect("FAIL", judged(target=(PULL.replace("from=one", "from=two"), RUN, CAME)))

    def test_the_steps_must_be_in_their_order(self):
        self.expect("INCOMPLETE", judged(source=(ROUND, SWITCH, RELEASE.replace("T40", "T03"))))
        self.expect("INCOMPLETE", judged(target=(PULL, RUN.replace("T05", "T03"), CAME)))
        self.expect("INCOMPLETE", judged(target=(PULL, RUN, CAME.replace("T39", "T04"))))
        self.expect("INCOMPLETE", judged(source=(ROUND.replace("T03", "T30"), SWITCH, RELEASE)))

    def test_only_a_machine_that_was_restored_by_this_attempt_ran_there(self):
        self.expect("INCOMPLETE", judged(target=(PULL, RUN.replace(" restored=true", ""), CAME)))
        self.expect("INCOMPLETE", judged(target=(PULL, RUN.replace(A, "mch_1.6"), CAME)))
        self.expect("PASS", judged(target=(PULL, RUN, RUN.replace("T05", "T09").replace(" restored=true", ""), CAME)))

    def test_what_the_programs_found_counts(self):
        self.expect("FAIL", judged(found=workload.Found(wrong=["a page"])))
        self.expect("INCOMPLETE", judged(found=workload.Found(unshown=["a writer"])))

    def test_a_move_that_ended_the_ordinary_way_is_not_a_late_one(self):
        self.expect("FAIL", judged(source=(ROUND, SWITCH), target=(RUN,)))
        self.expect("PASS", judged(source=(ROUND, SWITCH), target=(RUN,), expected="ordinary"))
        self.expect("FAIL", judged(source=(ROUND, SWITCH), target=(RUN, LOST), expected="ordinary"))


class Fault(unittest.TestCase):
    def status(self, source=SOURCE, target=TARGET, **changed):
        asked = {"kind": "cut", "on": "two", "began": "T10", "ended": "T20", "pending": True, "happened": True, **changed}
        return judged(source, target, fault=asked, fault_asked="cut").status

    def test_must_have_happened_while_pages_came(self):
        self.assertEqual(self.status(), "PASS")
        self.assertEqual(self.status(happened=False), "INCOMPLETE")
        self.assertEqual(self.status(began="T04"), "INCOMPLETE")
        self.assertEqual(self.status(began="T50"), "INCOMPLETE")
        self.assertEqual(self.status(ended=""), "INCOMPLETE")
        self.assertEqual(self.status(pending=False), "INCOMPLETE")

    def test_one_that_was_asked_for_and_left_no_record_shows(self):
        for left in ({}, None, {"kind": "cut"}, {"kind": "restart-target", "on": "two", "began": "T10", "ended": "T20", "pending": True, "happened": True}):
            self.assertEqual(judged(fault=left, fault_asked="cut").status, "INCOMPLETE")
        self.assertEqual(judged(fault={}).status, "INCOMPLETE")

    def test_on_the_old_server_is_held_against_its_own_clock(self):
        self.assertEqual(self.status(on="one"), "PASS")
        self.assertEqual(self.status(on="one", began="T45", ended="T50"), "INCOMPLETE")


class ExpectedAbort(unittest.TestCase):
    stays = {"expected": "abort", "vx_exit": verdict.VX_CALLED_OFF, "after": {"on": "one", "phase": "running"}}

    def test_only_for_the_move_that_was_to_be_called_off(self):
        self.assertEqual(judged((ROUND, ABORT), (), **self.stays).status, "EXPECTED_ABORT")
        self.assertEqual(judged((ROUND, ABORT), ()).status, "FAIL")

    def test_a_move_that_went_on_or_ended_otherwise_fails(self):
        self.assertEqual(judged(**{**self.stays, "vx_exit": 0}).status, "FAIL")
        other = ABORT.replace("its rounds cannot close", "the other worker is gone")
        self.assertEqual(judged((ROUND, other), (), **self.stays).status, "FAIL")

    def test_a_vx_that_did_not_end_or_ended_otherwise_shows_no_called_off_move(self):
        self.assertEqual(judged((ROUND, ABORT), (), **{**self.stays, "vx_exit": None}).status, "INCOMPLETE")
        self.assertEqual(judged((ROUND, ABORT), (), **{**self.stays, "vx_exit": 1}).status, "INCOMPLETE")

    def test_the_machine_must_still_run_where_it_was(self):
        self.assertEqual(judged((ROUND, ABORT), (), **{**self.stays, "after": {}}).status, "INCOMPLETE")
        self.assertEqual(judged((ROUND,), (), **self.stays).status, "INCOMPLETE")


class Drain(unittest.TestCase):
    drained = {"drained": "T20", "seconds": 16}
    reboot = {"status": 0, "boot_before": "a", "boot_after": "b", "asked": "T21", "waited": ["T22", "T39"],
              "went_down": "T45", "came_up": "T90", "alive": True}

    def status(self, drain=None, source=SOURCE, **changed):
        return judged(source, drain=drain or self.drained, reboot={**self.reboot, **changed}, reboot_asked=True).status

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
        self.assertEqual(self.status(boot_before=""), "INCOMPLETE")
        self.assertEqual(self.status(came_up="T02"), "INCOMPLETE")
        self.assertEqual(self.status(asked="T10"), "INCOMPLETE")
        self.assertEqual(judged(drain=self.drained, reboot_asked=True).status, "INCOMPLETE")
        self.assertEqual(self.status(status=1), "FAIL")

    def test_a_connection_that_the_restart_ended_is_no_failure_and_no_proof(self):
        self.assertEqual(self.status(status=255), "PASS")
        self.assertEqual(self.status(status=255, boot_after="a"), "INCOMPLETE")

    def test_a_server_that_went_down_before_the_last_page_had_gone_shows(self):
        self.assertEqual(self.status(went_down="T30"), "INCOMPLETE")

    def test_a_drain_that_is_held_up_may_try_many_times(self):
        again = ABORT.replace("position=40", "position=41")
        stays = {**ExpectedAbort.stays, "expected": "held-up", "vx_exit": 0}
        kept = {"drained": "", "seconds": 600}
        self.assertEqual(judged((ROUND, ABORT, again), (), drain=kept, **stays).status, "EXPECTED_ABORT")
        self.assertEqual(judged((ROUND, ABORT, again), (), drain=self.drained, **stays).status, "FAIL")


if __name__ == "__main__":
    unittest.main()
