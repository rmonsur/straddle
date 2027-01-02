"""The worker is killed in the one moment it is meant to be, or left running."""
import contextlib
import io
import os
import signal
import subprocess
import sys
import time
import unittest
from unittest import mock

import between

M = "mch_1"
QUICK = {"BEFORE_STEPS": 0, "STEP": 0, "BACK_SECONDS": 0.2, "WAIT_SECONDS": 1, "MOST_STEPS": 3}


class Between(unittest.TestCase):
    def setUp(self):
        self.worker = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
        self.addCleanup(self.worker.wait)
        self.addCleanup(self.worker.kill)
        for told in (signal.SIGTERM, signal.SIGHUP):
            self.addCleanup(signal.signal, told, signal.getsignal(told))

    def run_with(self, on, notes, serving=None):
        """Against a real process; only what the server would say is made up."""
        said, notes = io.StringIO(), iter(notes)
        last = ["prepared"]

        def noted(_):
            last[0] = next(notes, last[0])
            return last[0]
        placed = on if callable(on) else lambda *_: on
        with mock.patch.multiple(between, process=serving or (lambda: self.worker.pid), noted=noted, placed_on=placed, reached=dict, **QUICK), \
                mock.patch.object(sys, "argv", ["between.py", M, "two"]), contextlib.redirect_stdout(said):
            try:
                between.main()
            except SystemExit as ended:
                return said.getvalue(), str(ended)
        return said.getvalue(), ""

    def assert_runs_on(self):
        self.assertIsNone(self.worker.poll(), "the worker was killed")
        for _ in range(50):
            state = subprocess.run(["ps", "-o", "stat=", "-p", str(self.worker.pid)], capture_output=True, text=True).stdout.strip()
            if not state.startswith("T"):
                return
            time.sleep(0.02)
        self.fail("the worker was left stopped")

    def test_it_kills_where_the_cluster_has_the_switch_and_the_note_does_not(self):
        said, _ = self.run_with("two", ["prepared"])
        self.assertEqual(self.worker.wait(timeout=5), -signal.SIGKILL)
        self.assertTrue(said.startswith("killed "), said)

    def test_a_missed_moment_kills_nothing(self):
        for on, notes in (("two", ["prepared", "owed"]), ("one", ["prepared", ""]), ("two", ["prepared", ""])):
            said, ended = self.run_with(on, notes)
            self.assertNotIn("killed", said)
            self.assertIn("missed", ended)
            self.assert_runs_on()

    def test_a_switch_that_is_never_agreed_kills_nothing(self):
        said, ended = self.run_with("one", ["prepared"])
        self.assertEqual(said, "")
        self.assertIn("not agreed", ended)
        self.assert_runs_on()

    def test_a_cluster_that_cannot_be_asked_leaves_the_worker_running(self):
        def fails(*_):
            raise OSError("vx is gone")
        with self.assertRaises(OSError):
            self.run_with(fails, ["prepared"])
        self.assert_runs_on()

    def test_being_told_to_end_leaves_the_worker_running(self):
        def ended_meanwhile(*_):
            os.kill(os.getpid(), signal.SIGTERM)
            return "one"
        said, _ = self.run_with(ended_meanwhile, ["prepared"])
        self.assertEqual(said, "")
        self.assert_runs_on()

    def test_a_worker_that_is_not_running_is_not_signalled(self):
        with mock.patch.object(between.os, "kill") as kill:
            _, ended = self.run_with("two", ["prepared"], serving=lambda: 0)
        kill.assert_not_called()
        self.assertIn("no worker", ended)

    def test_vx_has_only_so_long_while_the_worker_stands_still(self):
        slow = subprocess.TimeoutExpired("vx", 1)
        with mock.patch.object(between.subprocess, "run", side_effect=slow) as run:
            self.assertIsNone(between.placed_on(M, {}))
        self.assertEqual(run.call_args.kwargs["timeout"], between.ASK_SECONDS)


if __name__ == "__main__":
    unittest.main()
