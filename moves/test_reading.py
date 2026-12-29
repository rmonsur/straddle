"""What the checks make of what servers answer: python3 -m unittest discover moves"""
import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

import evidence
import faults
import journal
import report
import shaping


class Shaping(unittest.TestCase):
    said = "class htb 1:20 root leaf 8001: prio 0 rate 1Gbit ceil 1Gbit burst 256Kb"

    def test_the_rate_must_be_the_one_asked_for(self):
        self.assertTrue(shaping.is_as_asked("1gbit", self.said))
        self.assertTrue(shaping.is_as_asked("2500mbit", "rate 2500Mbit ceil"))
        self.assertFalse(shaping.is_as_asked("2500mbit", self.said))
        self.assertFalse(shaping.is_as_asked("1gbit", ""))
        self.assertTrue(shaping.is_as_asked("off", ""))
        self.assertFalse(shaping.is_as_asked("off", self.said))


class Faults(unittest.TestCase):
    def happened(self, kind, said, status=0):
        return faults.told(kind, "two", said, status)["happened"]

    def test_a_restart_shows_by_another_process(self):
        self.assertTrue(self.happened("restart-target", "process 12\nbegan T10\nprocess 13\n"))
        self.assertFalse(self.happened("restart-target", "process 12\nbegan T10\nprocess 12\n"))
        self.assertFalse(self.happened("restart-target", "process 12\nbegan T10\n", 255))

    def test_a_cut_shows_by_what_it_dropped(self):
        self.assertTrue(self.happened("cut", "began T10\ndropped 7\n"))
        self.assertFalse(self.happened("cut", "began T10\ndropped 0\n"))
        self.assertFalse(self.happened("cut", ""))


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
