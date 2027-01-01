"""What the checks make of what servers answer: python3 -m unittest discover moves"""
import contextlib
import io
import json
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

import attempt
import evidence
import faults
import journal
import report
import shaping


class Shaping(unittest.TestCase):
    said = "class htb 1:20 root leaf 8001: prio 0 rate 1Gbit ceil 1Gbit burst 256Kb"

    def test_what_the_class_carried_is_read(self):
        self.assertEqual(shaping.sent(self.said + "\n Sent 4096 bytes 3 pkt (dropped 0)\n rate 0bit 0pps"), 4096)
        self.assertIsNone(shaping.sent(""))

    def test_the_rate_must_be_the_one_asked_for(self):
        self.assertTrue(shaping.is_as_asked("1gbit", self.said))
        self.assertTrue(shaping.is_as_asked("2500mbit", "rate 2500Mbit ceil"))
        self.assertFalse(shaping.is_as_asked("2500mbit", self.said))
        self.assertFalse(shaping.is_as_asked("1gbit", ""))
        self.assertTrue(shaping.is_as_asked("off", ""))
        self.assertFalse(shaping.is_as_asked("off", self.said))


class Injection(unittest.TestCase):
    def test_one_that_raises_stays_in_the_record_as_one_that_did_not_happen(self):
        with mock.patch.object(attempt.faults, "happen", side_effect=RuntimeError("no answer")), mock.patch.object(threading, "excepthook"), \
                mock.patch.object(attempt.servers, "vx", return_value=("moved", 0)), contextlib.redirect_stdout(io.StringIO()):
            fault = attempt.move({"machine": "mch_1", "to": "two"}, "cut", {}, mock.Mock())["fault"]
        self.assertEqual((fault["kind"], fault["happened"]), ("cut", False))
        self.assertIn("no answer", fault["why"])


class Faults(unittest.TestCase):
    def happened(self, kind, said, status=0):
        return faults.told(kind, "two", said, status)["happened"]

    def test_a_restart_shows_by_another_process(self):
        self.assertTrue(self.happened("restart-target", "pending\nprocess 12\nbegan T10\nended T11\nprocess 13\n"))
        self.assertFalse(self.happened("restart-target", "pending\nprocess 12\nbegan T10\nended T11\nprocess 12\n"))
        self.assertFalse(self.happened("restart-target", "over\n"))
        self.assertFalse(self.happened("restart-target", "process 12\nbegan T10\n", 255))

    def test_a_cut_shows_by_what_it_dropped(self):
        self.assertTrue(self.happened("cut", "pending\nbegan T10\nended T20\ndropped 7\n"))
        self.assertFalse(self.happened("cut", "pending\nbegan T10\nended T20\ndropped 0\n"))
        self.assertFalse(self.happened("cut", "pending\nbegan T10\ndropped 7\n"))

    def test_nothing_is_broken_once_the_last_page_has_come(self):
        """Runs the command itself, with programs in place of the server's."""
        comes, came = {"mch_1": {"unfinished": {"comes": {}}}}, {"mch_1": {}}
        for journal, held, wanted in (("the rest is asked for id=mch_1", comes, True), (f"{faults.OVER['target']} id=mch_1", comes, False),
                                      ("the rest is asked for id=mch_1", came, False), ("the rest is asked for id=mch_1", None, False),
                                      (f"{faults.OVER['target']} id=mch_2", comes, True)):
            with tempfile.TemporaryDirectory() as at, mock.patch.object(faults, "HELD", f"{at}/held.json"):
                Path(at, "held.json").write_text(json.dumps(held) if held else "")
                # The unmodified command still runs in Bash, including its Python
                # JSON reader. Stub only the host tools, without a fresh executable
                # file and interpreter for every mock invocation.
                stubs = """
                    sudo() { "$@"; }
                    journalctl() { echo "$JOURNAL"; }
                    python3() { "$PYTHON" -IS "$@"; }
                    iptables() { echo '9 1 DROP tcp multiport'; }
                    sleep() { :; }
                    systemctl() { if [ "$1" = show ]; then echo "$PID"; else PID=13; fi; }
                    PID=12
                """
                for kind in ("restart-target", "cut"):
                    done = subprocess.run(["bash", "-c", stubs + faults.command(kind, "target", "c", "mch_1")],
                                          capture_output=True, text=True,
                                          env={"PATH": "/usr/bin:/bin", "PYTHON": sys.executable, "JOURNAL": journal})
                    now = faults.told(kind, "two", done.stdout, done.returncode)
                    self.assertEqual((now["pending"], now["happened"]), (wanted, wanted), done.stdout + done.stderr)
        self.assertFalse(self.happened("cut", ""))

    def test_a_journal_that_cannot_be_read_breaks_nothing(self):
        with tempfile.TemporaryDirectory() as at:
            fail = 'sudo() { [ "$1" = journalctl ] && return 1; touch "$MARKER"; }\n'
            done = subprocess.run(["bash", "-c", fail + faults.command("cut", "target", "c", "mch_1")],
                                  capture_output=True, text=True, env={"PATH": "/usr/bin:/bin", "MARKER": f"{at}/broken"})
            self.assertEqual((done.returncode, done.stdout.strip(), Path(at, "broken").exists()), (faults.UNREAD, "unread", False))


class Journal(unittest.TestCase):
    def test_reads_colours_quotes_and_the_machine_of_a_span(self):
        line = '\x1b[2m2026-12-30T01:00:00.1Z\x1b[0m INFO m{virtax.machine.id=mch_1 virtax.raft.position=7}: a round of the move went straight round=2 mb_per_s="119" ran_us=Some(80)'
        event, = journal.events(line, "mch_1")
        self.assertEqual((event.name, event.utc, event.position), ("round", "2026-12-30T01:00:00.1Z", "7"))
        self.assertEqual((event.fields["mb_per_s"], event.number("ran_us")), ("119", 80))


class Report(unittest.TestCase):
    def test_an_attempt_without_a_record_is_incomplete(self):
        with tempfile.TemporaryDirectory() as at:
            self.assertEqual(report.report(f"{at}/none")[1].status, "INCOMPLETE")

    def test_an_attempt_whose_files_are_missing_is_incomplete(self):
        with tempfile.TemporaryDirectory() as at:
            record = {"machine": "mch_1", "from": "one", "to": "two", "expected": "late", "vx_exit": 0,
                      "shaped": {"one": True}, "after": {"on": "two", "phase": "running"}}
            Path(f"{at}/a.json").write_text(json.dumps(record))
            self.assertEqual(report.report(f"{at}/a")[1].status, "INCOMPLETE")

    def test_a_packed_run_reads_the_same_and_holds_nothing_else(self):
        with tempfile.TemporaryDirectory() as at:
            record = {"machine": "mch_1", "from": "one", "to": "two", "expected": "late", "vx_exit": 0, "after": {}}
            Path(f"{at}/a.json").write_text(json.dumps(record))
            Path(f"{at}/a.target").write_text("T5 INFO w: a moved machine runs here, as it was told id=mch_1\nT6 a secret id=mch_1\n")
            with contextlib.redirect_stdout(io.StringIO()):
                evidence.pack(f"{at}/out", [f"{at}/a"])
                self.assertEqual(evidence.check(f"{at}/out"), 0)
                self.assertNotIn("secret", report.text(f"{at}/out/a", "target"))
                Path(f"{at}/out/a.target.gz").write_bytes(evidence.zipped(""))
                self.assertEqual(evidence.check(f"{at}/out"), 1)


if __name__ == "__main__":
    unittest.main()
