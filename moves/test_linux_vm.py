"""What scripts/linux-vm/judge makes of how an emulated machine ended."""
import subprocess
import tempfile
import unittest
from pathlib import Path

JUDGE = Path(__file__).resolve().parents[1] / "scripts" / "linux-vm" / "judge"
CASES = ("1", "1.1", "2")
WHOLE = "booting\r\nok: 6000 adds\r\nPASS 1\r\nPASS 1.1\r\nPASS 2\r\n"


def judged(console, status=0):
    with tempfile.NamedTemporaryFile("w", newline="") as log:
        log.write(console)
        log.flush()
        done = subprocess.run([str(JUDGE), "a guest", str(status), log.name, *CASES], capture_output=True, text=True)
    return done.returncode, done.stdout


class Judge(unittest.TestCase):
    def test_all_cases_and_a_healthy_end_pass(self):
        code, said = judged(WHOLE)
        self.assertEqual(code, 0, said)
        self.assertIn("all 3 cases passed", said)

    def test_an_unhealthy_end_fails_though_every_case_passed(self):
        for status, words in ((124, "did not end in the time"), (1, "ended with status 1")):
            code, said = judged(WHOLE, status)
            self.assertEqual(code, 1)
            self.assertIn(words, said)

    def test_a_missing_repeated_or_failed_case_fails(self):
        for console, words in ((WHOLE.replace("PASS 2\r\n", ""), "PASS 2 is there 0 times"),
                               (WHOLE.replace("PASS 2", "PASS 1"), "PASS 1 is there 2 times"),
                               (WHOLE + "PASS 3\r\n", "4 cases passed, not 3"),
                               (WHOLE + "FAIL it hung, after 2\r\n", "1 cases failed"),
                               (WHOLE + "[ 9.1] Kernel panic - not syncing\r\n", "its kernel broke"),
                               ("", "PASS 1 is there 0 times")):
            code, said = judged(console)
            self.assertEqual(code, 1, console)
            self.assertIn(words, said)

    def test_what_fails_shows_the_end_of_its_console_and_no_more(self):
        lines = "".join(f"line {number}\n" for number in range(200))
        _, said = judged(lines + "the last words\n")
        self.assertIn("the last words", said)
        self.assertNotIn("line 20\n", said)


if __name__ == "__main__":
    unittest.main()
