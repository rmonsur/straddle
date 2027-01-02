"""What scripts/try tells someone who runs it from a fresh checkout."""
import contextlib
import importlib.machinery
import importlib.util
import io
import unittest
from pathlib import Path
from unittest import mock

PATH = Path(__file__).resolve().parents[1] / "scripts" / "try"


def script():
    loader = importlib.machinery.SourceFileLoader("try_script", str(PATH))
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader("try_script", loader))
    with mock.patch("sys.dont_write_bytecode", True):
        loader.exec_module(module)
    return module


class Try(unittest.TestCase):
    def setUp(self):
        self.tried, self.told = script(), io.StringIO()

    def replayed(self, failed):
        def check(_):
            print("the last line of the check")
            return failed
        with mock.patch.object(self.tried.evidence, "check", check), contextlib.redirect_stdout(self.told):
            self.tried.replay()

    def test_evidence_that_does_not_hold_ends_it_before_any_result(self):
        with self.assertRaises(SystemExit) as ended:
            self.replayed(failed=1)
        self.assertIn("Evidence check failed", str(ended.exception))
        self.assertNotIn("Can the source turn off yet", self.told.getvalue())

    def test_it_tells_the_shutdown_and_the_comparison(self):
        self.replayed(failed=0)
        for line in ("+32.15 s   Guest no longer needs the source", "writers        0/3      0/3     3/3", "stress-ng      0/3      0/3     3/3"):
            self.assertIn(line, self.told.getvalue())

    def test_it_tells_the_drains_of_the_branch_and_the_one_that_shows_nothing(self):
        self.replayed(failed=0)
        for line in ("branch drain-obligation", "Killed before it noted the switch   3 recovered, 1 incomplete   +0.1 to +1.0 s       8.0 to 14.0 s",
                     "Server reset after \"drained\"        3 passed ", "its longest gap was 524 s", "losing either host before the last page can lose the VM"):
            self.assertIn(line, self.told.getvalue())

    def test_without_rust_it_says_what_to_do(self):
        with mock.patch.object(self.tried.shutil, "which", return_value=None), self.assertRaises(SystemExit) as ended:
            self.tried.engine()
        self.assertIn("scripts/try --replay", str(ended.exception))


if __name__ == "__main__":
    unittest.main()
