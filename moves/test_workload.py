"""python3 -m unittest discover moves"""
import mmap
import unittest

import workload
import writer


def writers(turns, at=100.0, boot="b1", run="aa", bad=0):
    return "\n".join(f"{at:.2f} boot {boot} run {run} writer {who} turn {turn} 200 MB/s longest 9 ms checked {turn} GiB bad {bad}"
                     for who, turn in enumerate(turns))


class Writers(unittest.TestCase):
    before, settled, after = writers([5, 5]), writers([7, 7], 150), writers([9, 9], 170)

    def check(self, before=None, settled=None, after=None):
        return workload.check_writers(before or self.before, settled or self.settled, after or self.after, 2)

    def test_each_must_read_all_of_its_memory_since_the_last_page(self):
        found = self.check()
        self.assertEqual((found.wrong, found.unshown), ([], []))
        self.assertTrue(self.check(after=writers([9, 8], 170)).unshown)

    def test_old_counters_said_again_show_nothing(self):
        self.assertTrue(self.check(settled=self.before, after=self.before).unshown)

    def test_the_last_reading_in_the_place_of_the_first_shows_nothing(self):
        self.assertTrue(self.check(before=self.after).unshown)
        self.assertTrue(self.check(settled=self.after).unshown)

    def test_one_silent_writer_shows(self):
        self.assertTrue(self.check(after=writers([9], 170)).unshown)
        self.assertTrue(self.check(before=writers([5])).unshown)

    def test_a_machine_that_started_again_is_wrong(self):
        self.assertTrue(self.check(after=writers([9, 9], 170, run="bb")).wrong)
        self.assertTrue(self.check(after=writers([9, 9], 170, boot="b2")).wrong)

    def test_a_bad_page_is_wrong(self):
        self.assertTrue(self.check(after=writers([9, 9], 170, bad=1)).wrong)
        self.assertTrue(self.check(after=self.after + "\nBAD writer 1 turn 8 block 3 pages [1]").wrong)


class Pattern(unittest.TestCase):
    def test_a_page_in_anothers_place_is_found(self):
        wanted, page = writer.block(4, 1, 0), mmap.PAGESIZE
        swapped = wanted[page:2 * page] + wanted[:page] + wanted[2 * page:]
        self.assertEqual(writer.bad_pages(swapped, wanted), [0, 1])

    def test_every_writer_turn_and_block_has_pages_of_its_own(self):
        blocks = [writer.block(4, 1, 0), writer.block(5, 1, 0), writer.block(4, 2, 0), writer.block(4, 1, writer.BLOCK)]
        pages = [block[at:at + mmap.PAGESIZE] for block in blocks for at in range(0, writer.BLOCK, mmap.PAGESIZE)]
        self.assertEqual(len(set(pages)), len(pages))


def orders(last, process=9, session="session 9 1.5\n", end="\n"):
    return session + "".join(f"{order} {process}\nTime: 1.0 ms\n" for order in range(1, last + 1)) + end


class Orders(unittest.TestCase):
    kept = "1\n2\n3\n4\n5\nsession 9 1.5\n"

    def check(self, after=None, kept=None, settled=None):
        return workload.check_orders(orders(2, end=""), settled or orders(3, end=""), after or orders(4), kept or self.kept)

    def test_every_confirmed_order_is_there_and_more_come(self):
        found = self.check()
        self.assertEqual((found.wrong, found.unshown), ([], []))
        self.assertTrue(self.check(settled=orders(4, end=""), after=orders(4)).unshown)

    def test_display_uses_the_same_receipts_as_the_verdict(self):
        after = orders(4).replace("4 9\nTime: 1.0", "4 9\nTime: 8.5") + "5 9"
        self.assertEqual(self.check(after=after).measurements,
                         {"confirmed": 4, "new": 2, "exported": 5, "p99": 8.5, "max_ms": 8.5})
        self.assertTrue(self.check(after=after.replace("3 9", "8 9")).wrong)

    def test_order_and_time_boundaries_survive_terminal_line_endings(self):
        text = "1 9\r\nTime: 2.5 ms\r\n2 9\rTime: 9 ms\n3 9 extra\n"
        self.assertEqual(workload.orders_of(text), [(1, "9"), (2, "9")])
        self.assertEqual(workload.answers(text), [2.5, 9.0])

    def test_a_missing_order_or_another_connection_is_wrong(self):
        self.assertIn("1 confirmed orders are not in the database", self.check(kept="1\n2\n4\nsession 9 1.5").wrong)
        self.assertTrue(self.check(kept="1\n2\n3\n4\nsession 9 7.5").wrong)
        self.assertTrue(self.check(after=orders(3) + "4 10\nTime: 1.0 ms\n\n").wrong)
        self.assertTrue(self.check(after=orders(4) + "LOST the connection ended\n").wrong)

    def test_what_cannot_be_read_shows_nothing(self):
        self.assertTrue(self.check(kept="psql: error").unshown)


if __name__ == "__main__":
    unittest.main()
