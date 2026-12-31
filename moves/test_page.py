"""python3 -m unittest discover moves"""
import json
import unittest

import page


class Page(unittest.TestCase):
    def test_is_what_the_evidence_makes_of_it(self):
        self.assertTrue(page.PAGE.read_text() == page.page(), "run moves/page.py")

    def test_its_numbers_can_be_read_and_it_fetches_nothing(self):
        text = page.PAGE.read_text()
        told = json.loads(text.split("<script id=dataset type=application/json>")[1].split("</script>")[0])
        self.assertGreaterEqual(len(told["runs"]), 24)
        for word in ("src=", "fetch(", "@import", "url("):
            self.assertNotIn(word, text)

    def test_every_run_the_ledger_began_is_told(self):
        lines = [json.loads(line) for line in (page.ANNOUNCED / "ledger.jsonl").read_text().splitlines()]
        begun = [line["slot"] for line in lines if line["event"] == "START"]
        self.assertEqual([run["slot"] for run in page.announced()], begun)
        self.assertIn("INCOMPLETE", [run["outcome"] for run in page.announced()])


if __name__ == "__main__":
    unittest.main()
