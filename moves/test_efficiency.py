"""Recompute the numerical claims in docs/efficiency.md from the public evidence."""
import io
import unittest
from pathlib import Path
from unittest import mock

import efficiency as eff
import efficiency_plot


class Costs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = eff.pairs()

    def test_counter_change_counts_both_directions_once(self):
        sample = dict(shaped=dict(one=True, two=True),
                      link=dict(one=dict(before=20, after=35, stayed=True),
                                two=dict(before=100, after=107, stayed=True)))
        self.assertEqual(eff.counted(sample), 22)
        for bad in (dict(after=None), dict(after=90), dict(stayed=False)):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                eff.counted({**sample, "link": {**sample["link"], "two": {**sample["link"]["two"], **bad}}})

    def test_every_pair_improves_and_the_totals_include_the_return_path(self):
        self.assertEqual(len(self.data), 6)
        self.assertEqual(len({r.slot for pair in self.data.values() for r in pair.values()}), 12)
        off, on = [eff.total(self.data, arm, "sent") for arm in ("off", "on")]
        self.assertEqual((off, on), (160340718801, 82808731082))
        self.assertEqual(round(100 * (1 - on / off), 1), 48.4)
        for pair in self.data.values():
            self.assertLess(pair["on"].sent, pair["off"].sent)

    def test_at_115_seconds_the_controls_still_have_three_rounds_to_finish(self):
        with mock.patch("sys.stdout", new_callable=io.StringIO) as output:
            eff.show(self.data)
        self.assertIn("At 115 s: on released source memory in 6/6 runs. Off had logged 3/6 copy rounds.",
                      output.getvalue())
        for pair in self.data.values():
            on, off = pair["on"], pair["off"]
            self.assertEqual((len(on.rounds_s), len(off.rounds_s)), (2, 6))
            self.assertLess(on.rounds_s[-1], on.end_s)
            self.assertLess(on.end_s, 115)
            self.assertLess(off.rounds_s[2], 115)
            self.assertGreater(off.rounds_s[3], 115)
            self.assertGreaterEqual(off.end_s, off.rounds_s[-1])
        for arm, expected in (("off", (213.65, 222.10)), ("on", (112.74, 114.27))):
            times = [p[arm].end_s for p in self.data.values()]
            self.assertEqual((round(min(times), 2), round(max(times), 2)), expected)

    def test_figure_comes_from_the_same_pairs(self):
        image = Path(__file__).resolve().parents[1] / "docs/img/source-release.svg"
        self.assertEqual(image.read_text(), efficiency_plot.chart(self.data))

    def test_stress_counts_are_for_all_three_full_runs(self):
        off, on = [eff.total(self.data, arm, "operations") for arm in ("off", "on")]
        self.assertEqual((off, on), (41926182, 55674462))
        for (task, _), pair in self.data.items():
            if task == "stress":
                self.assertGreater(pair["on"].operations, pair["off"].operations)

    def test_missing_pair_or_bad_seal_stops_comparison(self):
        with mock.patch.object(eff.evidence, "broken_seal", return_value=["altered"]):
            with self.assertRaisesRegex(ValueError, "EVIDENCE"):
                eff.pairs()
        with mock.patch.object(eff.evidence, "broken_seal", return_value=[]):
            with mock.patch.object(eff.second, "read", return_value=[]):
                with self.assertRaisesRegex(ValueError, "incomplete"):
                    eff.pairs()
