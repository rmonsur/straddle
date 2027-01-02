"""What a drain on a cluster that keeps what is owed must show."""
import unittest
from unittest import mock

import owed
import workload
from journal import events
from test_verdict import A, CAME, LOST, M, PULL, RELEASE, RUN, SWITCH, at, record

WAITS = [f"T{second:02} T{second:02} draining {M}" for second in range(6, 39, 4)]
LOOKS = ("T01 T02 draining -", *WAITS, "T39 T40 drained -")
KILLED = {"after_ms": 50, "killed": "T05", "back": "T08", "happened": True}


def judged(seen=LOOKS, target=(PULL, RUN, CAME), found=None, **changed):
    source, arrived = (events(at("\n".join(lines)), M) for lines in ((SWITCH, RELEASE), target))
    return owed.judge(record(**changed), owed.looks(at("\n".join(seen))), source, arrived, found or workload.Found())


class Drain(unittest.TestCase):
    def expect(self, status, result):
        self.assertEqual(result.status, status, result.reasons)

    def test_passes_when_it_ends_after_the_last_page_and_said_why_it_waited(self):
        self.expect("PASS", judged())
        self.expect("PASS", judged(kill=KILLED))

    def test_one_called_drained_while_pages_came_fails(self):
        early = judged(seen=("T01 T02 draining -", f"T06 T06 draining {M}", "T07 T08 drained -"))
        self.expect("FAIL", early)
        self.assertIn("31.0 s before the last page", early.reasons[0])

    def test_a_cluster_that_does_not_name_the_machine_shows_nothing(self):
        self.expect("INCOMPLETE", judged(seen=("T06 T06 draining -", "T39 T40 drained -")))
        self.expect("INCOMPLETE", judged(seen=("T06 T06 draining mch_other", "T39 T40 drained -")))
        self.expect("INCOMPLETE", judged(seen=(f"T02 T02 draining {M}", "T39 T40 drained -")))

    def test_one_that_never_ends_is_not_shown_to_work(self):
        self.expect("INCOMPLETE", judged(seen=LOOKS[:-1]))
        self.expect("INCOMPLETE", judged(seen=()))

    def test_pages_must_come_late_and_all_of_them(self):
        self.expect("INCOMPLETE", judged(target=(PULL, RUN)))
        self.expect("INCOMPLETE", judged(target=(RUN,)))
        self.expect("INCOMPLETE", judged(target=(PULL, RUN, CAME.replace(A, "mch_1.6"))))
        self.expect("FAIL", judged(target=(PULL, RUN, LOST)))

    def test_a_kill_that_did_not_happen_is_not_a_kill(self):
        self.expect("INCOMPLETE", judged(kill={**KILLED, "happened": False}))

    def test_a_wrong_page_or_a_machine_elsewhere_fails(self):
        self.expect("FAIL", judged(found=workload.Found(["a page is wrong"])))
        self.expect("FAIL", judged(after={"on": "one", "phase": "running"}))


class Killed(unittest.TestCase):
    def test_only_another_process_shows_that_one_was_killed(self):
        self.assertTrue(owed.killed("killed t1 0 71 x\nback t2 90\n")["happened"])
        for said in ("", "killed t1 0 71 x", "killed t1 1 71 x\nback t2 90", "killed t1 0 71 x\nback t2 71", "killed t1 0 71 x\nback t2 0", "back t2 90"):
            self.assertFalse(owed.killed(said)["happened"], said)

    def test_it_was_between_the_two_only_where_the_cluster_had_it_and_the_note_did_not(self):
        between = owed.killed('killed t1 0 71 {"note":"prepared","on":"two","to":"two"}\nback t2 90\n')
        self.assertTrue(owed.was_between(between))
        for note, on in (("owed", "two"), ("prepared", "one"), ("", "two")):
            other = {**between, "found": {"note": note, "on": on, "to": "two"}}
            self.assertFalse(owed.was_between(other))
            self.expect_between("INCOMPLETE", other)
        self.expect_between("PASS", between)

    def expect_between(self, status, kill):
        self.assertEqual(judged(kill={**kill, "aim": owed.BETWEEN}).status, status)

    def test_a_line_that_was_cut_off_is_no_look(self):
        self.assertEqual(owed.looks("T1 T2 drained\nT1 T2 draining a,b\n"), [owed.Look("T1", "T2", "draining", ("a", "b"))])


class Cut(unittest.TestCase):
    CUT = {"boot_before": "a", "boot_after": "b", "asked": "T40"}

    def test_a_server_cut_off_must_have_started_anew(self):
        self.assertEqual(judged(cut=self.CUT).status, "PASS")
        for boot in ("", "a"):
            self.assertEqual(judged(cut={**self.CUT, "boot_after": boot}).status, "INCOMPLETE")

    def test_a_server_is_cut_off_only_once_the_cluster_called_it_drained(self):
        last = lambda *lines: owed.may_be_cut(owed.looks("\n".join(lines)))
        self.assertTrue(last(f"T1 T2 draining {M}", "T3 T4 drained -"))
        self.assertFalse(last(f"T1 T2 draining {M}"), "the watch ended first, and it holds the only pages")
        self.assertFalse(last(f"T3 T4 drained {M}"))
        self.assertFalse(last("T1 T2 drained -", f"T3 T4 draining {M}"))
        self.assertFalse(last())

    def test_a_drain_that_never_ends_cuts_nothing_off(self):
        kept, program = mock.Mock(), mock.Mock()
        kept.keep.side_effect = lambda _, text: text
        for said, cut in ((f"T1 T2 draining {M}\n", 0), ("T1 T2 drained -\n", 1)):
            watch = mock.Mock()
            watch.communicate.return_value = (said, None)
            with mock.patch.multiple(owed, started=mock.Mock(return_value=watch), settled=mock.DEFAULT, cut_off=mock.DEFAULT) as did, \
                    mock.patch.object(owed.servers, "boot", return_value="a"), mock.patch.object(owed.servers, "vx", return_value=("", 0)), \
                    mock.patch.object(owed.attempt, "finish"):
                owed.drained_once({"from": "two", "machine": M, "cursors": {}}, program, kept, owed.CUT)
            self.assertEqual(did["cut_off"].call_count, cut, said)


if __name__ == "__main__":
    unittest.main()
