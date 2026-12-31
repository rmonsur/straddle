"""The tables of the second benchmark: python3 -m unittest discover moves"""
import unittest

import second


def row(workload, arm, block, **more):
    return {"slot": f"{workload}{arm}{block}", "workload": workload, "arm": arm, "block": block, "load": "full", "outcome": "COMPLETE_LATE", "comparable": True, "why": "", **more}


class Tables(unittest.TestCase):
    def test_a_median_shows_every_run_beside_it(self):
        self.assertEqual(second.spread([83.24, None, 90.0, 85.0], 1), "85.0 (83.2 / - / 90.0 / 85.0)")
        self.assertEqual(second.spread([None, None]), "-")

    def test_all_that_began_count_and_only_moves_that_ended_have_times(self):
        rows = [row("writers", "on", "1", vx=80.0), row("writers", "on", "2", vx=221.0, outcome="POLICY_ABORT"), row("writers", "on", "3", vx=None, outcome="INCOMPLETE")]
        line = next(line for line in second.ended(rows).splitlines() if line.startswith("| writers | on"))
        self.assertIn("1 of 3", line)
        self.assertIn("80.0 (80.0 / - / -)", line)

    def test_a_late_move_is_counted_and_its_time_is_not(self):
        rows = [row("writers", "on", "1", vx=80.0, comparable=False), row("writers", "on", "2", vx=84.0)]
        line = next(line for line in second.ended(rows).splitlines() if line.startswith("| writers | on"))
        self.assertIn("2 of 2", line)
        self.assertIn("84.0 (- / 84.0)", line)

    def test_a_share_is_of_the_still_run_of_the_same_block(self):
        rows = [row("pgbench", "none", "1", rate_since=1000), row("pgbench", "none", "2", rate_since=500), row("pgbench", "on", "2", rate_since=450), row("pgbench", "on", "1", rate_since=800),
                row("pgbench", "on", "3", rate_since=800)]
        self.assertEqual(second.shares(rows, "pgbench", "on", "rate_since"), "85 (90 / 80 / -)")

    def test_the_sweep_is_told_by_its_load_and_not_in_the_blocks(self):
        rows = [row("writers", "on", "sweep", load="120", vx=70.0), row("writers", "off", "sweep", load="60", vx=45.0)]
        self.assertLess(second.sweep(rows).index("| 60 |"), second.sweep(rows).index("| 120 |"))
        self.assertIn("0 of 0", second.ended(rows))


if __name__ == "__main__":
    unittest.main()
