"""Takes real runs from evidence/, changes one thing at a time, and wants none
of them to be a success any more: python3 -m unittest discover moves"""
import copy
import functools
import json
import unittest
from pathlib import Path

import evidence
import report
import verdict
from record import LOOKS_TWICE, not_comparable
from journal import NAMES, events

# These are for whoever reads the record. No verdict follows from them.
TOLD_ONLY = {"beside", "beside_after", "set", "build", "vx_seconds", "seconds", "came_up_by", "why", "fault_asked", "reboot_asked", "program", "writers",
             # It decides whether a run's times count: moves/test_second_told.py.
             "timing"}
# What a verdict wants of a record, but only from some format on.
ONLY_NEW = {"format", "cursors", "builds", "revisions", "machine_is", "clocks", "link", "ended"}
LONG_AGO, FAR_OFF = "2001-01-01T00:00:00.000000Z", "2099-01-01T00:00:00.000000Z"
WANTED = {verdict.LATE: {"switch", "release", "pull", "run", "complete"}, verdict.ORDINARY: {"switch", "run"}, verdict.ABORT: {"abort"}, verdict.STILL: set()}


# The same journal is judged with many records.
parsed = functools.lru_cache(maxsize=64)(events)


def as_judged(log):
    """The record with the end it is judged by: of some runs nobody had said it."""
    record = report.record_of(log)
    if record["expected"] != verdict.OPEN:
        return record
    return {**record, "expected": verdict.ended_as(record, *(parsed(report.text(log, side), record["machine"]) for side in evidence.JOURNALS))}


def one_of_each():
    """The first successful run of each kind that the evidence has."""
    kinds = {}
    for index in sorted(evidence.ROOT.rglob(evidence.INDEX)):
        for line in index.read_text().splitlines():
            log = index.parent / line.split("\t")[0]
            record = as_judged(log)
            kind = (record["expected"], (record.get("fault") or {}).get("kind"), "drain" in record, "reboot" in record, record["program"], record.get("format", 1))
            if kind not in kinds:
                # Exercise the full verdict first and keep its workload observations.
                # Only the records and journals change in the subtests below.
                _, _, found, result = report.inspect_run(log, record)
                if result.exit == 0:
                    texts = {side: report.text(log, side) for side in (*evidence.JOURNALS, "hook")}
                    kinds[kind] = (log, record, texts, found)
    return list(kinds.values())


def leaves(value, path=()):
    """Every path in a record that ends in something said."""
    if not isinstance(value, dict):
        return [path]
    return [path, *(found for name, inner in value.items() for found in leaves(inner, (*path, name)))]


def without(record, path):
    changed = copy.deepcopy(record)
    inner = changed
    for name in path[:-1]:
        inner = inner[name]
    del inner[path[-1]]
    return changed


class Tampered(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.runs = one_of_each()

    def judged(self, record, texts, found):
        source, target = (parsed(texts[side], record.get("machine") or "none") for side in evidence.JOURNALS)
        return verdict.judge(record, source, target, found, texts.get("hook", ""))

    def spoilt(self, what, log, record, texts, found):
        with self.subTest(run=log.name, changed=what):
            self.assertNotEqual(self.judged(record, texts, found).exit, 0)

    def test_as_they_are_they_are_successes(self):
        self.assertGreaterEqual(len(self.runs), 8)
        for log, record, texts, found in self.runs:
            self.assertEqual(self.judged(record, texts, found).exit, 0, log.name)

    def test_no_word_of_a_record_can_be_left_out(self):
        for log, record, texts, found in self.runs:
            for path in leaves(record)[1:]:
                is_new = record.get("format", 1) < verdict.FORMAT and path[0] in ONLY_NEW
                if set(path) & TOLD_ONLY or is_new or self.says_nothing(record, path):
                    continue
                self.spoilt("/".join(path), log, without(record, path), texts, found)

    @staticmethod
    def says_nothing(record, path):
        """Without these words the record is a true one of a simpler run, or
        they are for the other server's part in it, or name what is built."""
        return (path in (("fault",), ("drain",), ("reboot",), ("format",)) 
                or path[0] == "link" and path[2:] != ("stayed",) and record["expected"] == verdict.STILL
                or path[0] == "link" and (path[1:2] == (record["to"],) and path[2:] != ("stayed",) or bool(record.get("reboot")))
                or path[0] == "fault" and path[-1] in ("status", "process", "dropped") and record.get("format", 1) < verdict.FORMAT or path[:1] == ("rate",) or path[0] == "drain" and path[-1] == "seconds")

    def test_no_step_of_a_move_can_be_missing_or_of_another_time(self):
        for log, record, texts, found in self.runs:
            for side in evidence.JOURNALS:
                lines = texts[side].splitlines()
                for name, mark in ((name, mark) for mark, name in NAMES.items() if name in WANTED[record["expected"]]):
                    if not any(mark in line for line in lines):
                        continue
                    left = "\n".join(line for line in lines if mark not in line)
                    self.spoilt(f"no {name}", log, record, {**texts, side: left}, found)
                    for when in (LONG_AGO, *([FAR_OFF] if record.get("format", 1) >= verdict.FORMAT else [])):
                        moved = "\n".join(when + line[line.index(" "):] if mark in line else line for line in lines)
                        self.spoilt(f"{name} at {when}", log, record, {**texts, side: moved}, found)

    def test_no_journal_can_name_other_servers_or_another_attempt(self):
        for log, record, texts, found in self.runs:
            if record["expected"] in (verdict.ABORT, verdict.STILL):
                continue
            swapped = {"to=one ": "to=two ", "to=two ": "to=one "}[f"to={record['to']} "]
            self.spoilt("the switch's server", log, record, {**texts, "source": texts["source"].replace(f"to={record['to']} ", swapped)}, found)
            if record["expected"] == verdict.LATE:
                for side in evidence.JOURNALS:
                    self.spoilt(f"the attempt in {side}", log, record, {**texts, side: texts[side].replace("attempt=", "attempt=other")}, found)

    def test_a_restart_shows_only_with_the_servers_own_lines(self):
        for log, record, texts, found in self.runs:
            if record.get("reboot") and record.get("format", 1) >= verdict.FORMAT:
                self.spoilt("no hook", log, record, {**texts, "hook": ""}, found)

    def test_lost_pages_and_a_vx_that_never_ended_spoil_every_run(self):
        for log, record, texts, found in self.runs:
            for side in evidence.JOURNALS:
                line = f"{record['began'][record['to']]} ERROR w: the pages still to come are lost, and the machine with them id={record['machine']}"
                self.spoilt(f"pages lost in {side}", log, record, {**texts, side: f"{texts[side]}\n{line}"}, found)
            if record["expected"] == verdict.STILL:
                continue
            self.spoilt("vx did not end", log, {**record, "vx_exit": None}, texts, found)
            self.spoilt("no journals", log, record, {"source": "", "target": ""}, found)

    def test_a_run_in_which_nothing_moves_may_show_no_step_of_a_move(self):
        still = [run for run in self.runs if run[1]["expected"] == verdict.STILL]
        moved = next(run for run in self.runs if run[1]["expected"] == verdict.LATE)
        self.assertTrue(still)
        for log, record, texts, found in still:
            for side in evidence.JOURNALS:
                shown = moved[2][side].replace(moved[1]["machine"], record["machine"])
                self.spoilt(f"a move in {side}", log, record, {**texts, side: shown}, found)
            self.spoilt("it is elsewhere", log, {**record, "after": {**record["after"], "on": record["to"]}}, texts, found)

    def test_times_are_not_compared_unless_no_other_machine_is_known_to_have_run(self):
        for log, record, _, _ in self.runs:
            for name in ("beside", *(["beside_after"] if record.get("format", 1) >= LOOKS_TWICE else [])):
                for changed in ({key: value for key, value in record.items() if key != name}, {**record, name: ["another"]}):
                    with self.subTest(run=log.name, changed=name):
                        self.assertTrue(not_comparable(changed))


if __name__ == "__main__":
    unittest.main()
