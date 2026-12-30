"""python3 -m unittest discover moves"""
import contextlib
import io
import shutil
import tempfile
import unittest
from pathlib import Path

import evidence

A_RUN = evidence.ROOT / "2026-12-30" / "faults"
SPLIT = evidence.ROOT / "2026-12-30" / "split"


class Check(unittest.TestCase):
    def setUp(self):
        self.at = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.at)
        shutil.copytree(A_RUN, self.at / "runs")
        shutil.copytree(SPLIT, self.at / "texts")

    def status(self):
        with contextlib.redirect_stdout(io.StringIO()):
            return evidence.check(self.at)

    def test_what_is_as_it_was_packed_is_right(self):
        self.assertEqual(self.status(), 0)

    def test_a_run_taken_out_of_the_index_leaves_its_files(self):
        index = self.at / "runs" / evidence.INDEX
        index.write_text("".join(index.read_text().splitlines(keepends=True)[1:]))
        self.assertEqual(self.status(), 1)

    def test_a_missing_index_shows(self):
        (self.at / "runs" / evidence.INDEX).unlink()
        self.assertEqual(self.status(), 1)

    def test_a_changed_text_shows_and_a_wrong_one_with_a_new_digest_too(self):
        text = next((self.at / "texts").glob("split-*"))
        text.write_text(text.read_text().replace("664579", "664578"))
        self.assertEqual(self.status(), 1)
        evidence.texts(self.at / "texts", [file.name for file in (self.at / "texts").iterdir() if file.name != evidence.TEXTS])
        self.assertEqual(self.status(), 1)

    def test_a_failed_test_shows(self):
        passed = "test a ... ok\ntest result: ok. 1 passed; 0 failed; 0 ignored"
        self.assertTrue(evidence.shows("tests-a.txt", passed))
        self.assertFalse(evidence.shows("tests-a.txt", ""))
        self.assertFalse(evidence.shows("tests-a.txt", passed + "\ntest result: FAILED. 0 passed; 1 failed; 0 ignored"))


if __name__ == "__main__":
    unittest.main()
