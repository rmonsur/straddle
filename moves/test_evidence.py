"""python3 -m unittest discover moves"""
import contextlib
import io
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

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

    def test_a_file_in_a_folder_without_an_index_shows(self):
        (self.at / "new").mkdir()
        (self.at / "new" / "extra.txt").write_text("not told of")
        self.assertEqual(self.status(), 1)

    def test_an_index_that_names_nothing_shows(self):
        (self.at / "new").mkdir()
        (self.at / "new" / evidence.TEXTS).write_text("")
        self.assertEqual(self.status(), 1)

    def test_a_run_taken_out_with_its_line_breaks_the_seal(self):
        whole = evidence.sealed()
        with mock.patch.object(evidence, "SEAL", self.at / "seal"):
            evidence.SEAL.write_text(whole.split("\n", 1)[1])
            with mock.patch.object(evidence, "sealed", return_value=whole):
                self.assertEqual(len(evidence.broken_seal()), 1)

    def test_the_servers_name_in_its_cloud_is_not_published(self):
        said = "2026-12-30T07:39:40.875925+00:00 dev2.zone.project.internal sh[4132]: it still needs pages\n"
        with mock.patch.object(evidence.report, "text", return_value=said):
            self.assertEqual(evidence.kept_of("a", "hook", {"from": "two"}), said.replace("dev2.zone.project.internal", "two"))

    def test_a_drain_that_a_cluster_answered_for_is_judged_by_what_it_said(self):
        said = {"looks": "T1 T2 draining -\n"}
        with mock.patch.object(evidence.report, "text", side_effect=lambda _, kind: said.get(kind, "")), \
                mock.patch.object(evidence.owed, "reading", return_value="of the cluster"), \
                mock.patch.object(evidence.report, "report", return_value="of the move"):
            self.assertEqual(evidence.reading("a"), "of the cluster")
            said.clear()
            self.assertEqual(evidence.reading("a"), "of the move")

    def test_a_failed_test_shows(self):
        passed = "test a ... ok\ntest result: ok. 1 passed; 0 failed; 0 ignored"
        self.assertTrue(evidence.shows("tests-a.txt", passed))
        self.assertFalse(evidence.shows("tests-a.txt", ""))
        self.assertFalse(evidence.shows("tests-a.txt", passed + "\ntest result: FAILED. 0 passed; 1 failed; 0 ignored"))


if __name__ == "__main__":
    unittest.main()
