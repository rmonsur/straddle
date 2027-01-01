"""docs/benchmark-2.md has the tables that the analysis makes of the evidence, and no others in their place."""
import contextlib
import io
import unittest
from unittest import mock

import evidence
import record
import report
import second
import series

RULES = evidence.ROOT.parent / "docs" / "benchmark-2.md"


class Told(unittest.TestCase):
    def test_every_line_of_the_analysis_is_in_the_report(self):
        made = io.StringIO()
        with mock.patch("sys.argv", ["second.py"]), contextlib.redirect_stdout(made):
            second.main()
        told = RULES.read_text().splitlines()
        self.assertEqual([line for line in made.getvalue().splitlines() if line.startswith("|") and line not in told], [])

    def test_no_slot_of_the_plan_is_missing(self):
        slots = (series.SECOND / "plan.tsv").read_text().splitlines()[1:]
        self.assertEqual([row["slot"] for row in series.rows(series.SECOND)], [slot.split("\t")[0] for slot in slots])

    def test_every_run_has_the_second_of_its_move_and_counts_only_with_it(self):
        for log in series.SECOND.glob("second-*.json.gz"):
            kept = report.record_of(log.with_name(log.name.partition(".")[0]))
            self.assertIn("load_s", kept["timing"], log.name)
            if record.not_comparable(kept):
                continue
            for timing in ({name: said for name, said in kept["timing"].items() if name != "load_s"}, {**kept["timing"], "load_s": kept["timing"]["load_s"] + 2}):
                self.assertNotEqual(record.not_comparable({**kept, "timing": timing}), [], log.name)


if __name__ == "__main__":
    unittest.main()
