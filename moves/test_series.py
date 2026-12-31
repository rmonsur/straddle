"""The plan, the ledger and the files of a benchmark: python3 -m unittest discover moves"""
import gzip
import hashlib
import json
import tempfile
import unittest
from pathlib import Path

import for_site
import pgbench_log
import report
import series
import transactions

PLAN = (series.ANNOUNCED / "plan.tsv").read_text()
LEDGER = (series.ANNOUNCED / "ledger.jsonl").read_text()
LINES = [json.loads(line) for line in LEDGER.splitlines()]
FILES = [log.name.split("-")[1] for log in series.ANNOUNCED.glob("bench-*.json.gz")]
FIRST, LOST, EXTRA = LINES[2]["slot"], "edfd904544e2", "again1edfd90"
RUN = "bench-bb030bfd07b4-pgbench-1gbit-on"


def chained(lines):
    """The lines as a ledger that is whole in itself, so that only what a test
    changed can be wrong with it."""
    text = ""
    for line in lines:
        fields = {name: said for name, said in line.items() if name not in ("n", "event", "utc", "before")}
        text += series.ledger.added(text, line["event"], fields, line["utc"]) + "\n"
    return text


def of(slot, event):
    return next(at for at, line in enumerate(LINES) if line.get("slot") == slot and line["event"] == event)


class Series(unittest.TestCase):
    def wrong(self, lines, files=FILES, plan=PLAN):
        return series.broken(plan, chained(lines), files)

    def test_the_benchmark_fits_together(self):
        self.assertEqual(self.wrong(LINES), [])
        rows = series.rows()
        begun = [line["slot"] for line in LINES if line["event"] == "START"]
        self.assertEqual([row["slot"] for row in rows], begun)
        self.assertEqual([row["slot"] for row in rows if row["extra"]], [EXTRA])
        self.assertEqual([row["slot"] for row in rows if row["outcome"] == "INCOMPLETE"], [LOST])

    def test_what_does_not_fit_stops_the_page(self):
        start, end = of(FIRST, "START"), of(FIRST, "END")
        turned = [*LINES]
        turned[start], turned[end] = turned[end], turned[start]
        changed = {
            "an end is not there": [*LINES[:end], *LINES[end + 1:]],
            "a start is not there": [*LINES[:start], *LINES[start + 1:]],
            "the end comes before the start": turned,
            "a slot is there twice": [*LINES[:end + 1], *LINES[start:]],
            "another arm than planned": [{**line, "arm": "on"} if at == start else line for at, line in enumerate(LINES)],
            "an extra run that was not named before": [line for line in LINES if line.get("about") != EXTRA],
            "a word that the rules do not have": [{**line, "outcome": "FINE"} if at == end else line for at, line in enumerate(LINES)],
            "a start with only a name, of a run that was made": [{"event": "START", "utc": "", "slot": FIRST} if at == start else line for at, line in enumerate(LINES)],
        }
        for what, lines in changed.items():
            with self.subTest(what):
                self.assertTrue(self.wrong(lines))
        self.assertTrue(self.wrong(LINES, [*FILES, "abc"]))
        self.assertTrue(self.wrong(LINES, [*FILES, FILES[0]]))
        self.assertTrue(self.wrong(LINES, FILES[1:]))
        self.assertTrue(self.wrong(LINES, plan=PLAN.replace("\t63\n", "\t64\n", 1)))

    def test_a_slot_that_was_not_run_is_told(self):
        last = PLAN.splitlines()[-1].split("\t")[0]
        start, end = of(last, "START"), of(last, "END")
        files = [slot for slot in FILES if slot != last]
        over = {**LINES[end], "outcome": "NOT_RUN", "why": "the_time_was_over"}
        for begun in (LINES[start], {"event": "START", "utc": "", "slot": last}):
            lines = [*LINES[:start], begun, over, *LINES[end + 1:]]
            self.assertEqual(self.wrong(lines, files), [])
            row = next(row for row in series.joined(PLAN, chained(lines)) if row["slot"] == last)
            self.assertEqual((row["outcome"], row["why"], row["arm"]), ("NOT_RUN", "the time was over", "on"))
        without = [line for line in LINES if line.get("slot") != last]
        self.assertEqual(self.wrong(without, files), [])
        self.assertEqual([row["outcome"] for row in series.joined(PLAN, chained(without)) if row["slot"] == last], ["NOT_BEGUN"])


class Times(unittest.TestCase):
    def test_what_is_not_whole_is_no_success_or_shows_no_times(self):
        kinds = {file.name.split(".")[-2]: gzip.decompress(file.read_bytes()).decode() for file in series.ANNOUNCED.glob(f"{RUN}.*.gz")}
        changed = (("as it is", {}, "PASS"),
                   ("another history", {"sums": kinds["sums"].replace("history 573299", "history 1")}, "FAIL"),
                   ("a history twice", {"sums": f"{kinds['sums'].strip()}|history 573299"}, "INCOMPLETE"),
                   ("seconds that come to nothing", {"seconds": "0 0\n"}, "INCOMPLETE"),
                   ("a second left out", {"seconds": kinds["seconds"].replace("7 ", "8 ", 1)}, "INCOMPLETE"),
                   ("no summary", {"spans": ""}, "PASS"))
        for what, edits, wanted in changed:
            with self.subTest(what), tempfile.TemporaryDirectory() as scratch:
                log = Path(scratch) / RUN
                for kind, text in {**kinds, **edits}.items():
                    Path(f"{log}.{kind}").write_text(text)
                lines, result = report.report(log)
                self.assertEqual(result.status, wanted)
                self.assertEqual(any("TIMES NOT SHOWN" in line for line in lines), what == "no summary")

    def test_no_times_are_shown_of_a_run_without_them(self):
        row = next(row for row in series.rows() if row["name"] == RUN)
        self.assertEqual(len(for_site.pgbench_of(row)), 1)
        self.assertEqual(for_site.pgbench_of({**row, "name": "bench-none"}), [])

    def test_the_summary_is_read_whole_or_not_at_all(self):
        spans = report.text(series.ANNOUNCED / RUN, "spans")
        self.assertEqual(transactions.summary(spans)["since"]["rate"], 1211)
        for text in ("", spans.splitlines()[0], spans.replace("since", "before"), spans.replace("1211", "")):
            self.assertEqual(transactions.summary(text), {})

    def test_no_five_seconds_lie_on_both_sides_of_the_moment(self):
        for line in json.loads(for_site.DATA.read_text())["pgbench"]:
            self.assertIn(0, [second for second, _ in line["points"]])


class Log(unittest.TestCase):
    def test_a_transaction_that_is_not_there_shows(self):
        log = "".join(f"{who} {n + 1} 1000 0 {100 + n} {who}\n" for n in range(20) for who in range(2))
        spans = transactions.spans(log, pgbench_log.origin(log) - 0.2, 5, pgbench_log.LONG)
        out = "number of transactions actually processed: 40\n"
        seconds = transactions.each_second(log)
        self.assertEqual(pgbench_log.unlike(log, 200, spans, seconds, out), [])
        self.assertTrue(pgbench_log.unlike(log.replace("1 7 1000", "1 8 1000"), 200, spans, seconds, out))
        self.assertIn("another number of transactions", pgbench_log.unlike(log, 200, spans, seconds, out.replace("40", "41")))
        self.assertIn("another summary", pgbench_log.unlike(log, 200, spans.replace("median 1.0", "median 2.0"), seconds, out))

    def test_the_files_are_the_ones_that_were_named(self):
        note = [line for line in LINES if line.get("files_tsv_sha256")]
        self.assertEqual([line["files_tsv_sha256"] for line in note], [hashlib.sha256((pgbench_log.PACKED / pgbench_log.FILES).read_bytes()).hexdigest()])


if __name__ == "__main__":
    unittest.main()
