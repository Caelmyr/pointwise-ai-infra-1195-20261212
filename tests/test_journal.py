from concurrent.futures import ThreadPoolExecutor
import sqlite3

from dedup_scope.journal.contracts import JournalConflict, JournalError
from dedup_scope.journal.service import Journal, browse, stream_sizes
from tests.fixtures import JournalTestCase


class TestJournalTests(JournalTestCase):
    def test_reopen_preserves_receipt_payload_and_revision(self):
        with self.journal.transaction(write=True) as cursor:
            cursor.append("receipt", "doc", {"ticks": 2**58 + 1}, 0)
        with Journal(self.path).transaction() as cursor:
            found = cursor.read("receipt", "doc", 1)
        self.assertEqual(found.payload, {"ticks": 2**58 + 1})
        self.assertEqual(found.revision, 1)

    def test_rolls_back_multiple_writes_after_failure(self):
        with self.assertRaisesRegex(RuntimeError, "unavailable"):
            with self.journal.transaction(write=True) as cursor:
                cursor.append("certificate", "batch", {"id": "c"}, 0)
                cursor.append("receipt", "request", {"id": "r"}, 0)
                raise RuntimeError("unavailable")
        self.assertEqual(browse(self.journal, None, 0, 50).records, ())

    def test_latest_isolated_from_previous_revision(self):
        with self.journal.transaction(write=True) as cursor:
            cursor.append("configuration", "s1", {"score": 500}, 0)
            cursor.append("configuration", "s1", {"score": 700}, 1)
            self.assertEqual(cursor.read("configuration", "s1", 1).payload["score"], 500)
            self.assertEqual(cursor.latest("configuration", "s1").payload["score"], 700)

    def test_two_concurrent_writers_cannot_adopt_same_revision(self):
        def writer(payload):
            try:
                with self.journal.transaction(write=True) as cursor:
                    cursor.append("config", "s1", {"value": payload}, 0)
            except JournalConflict:
                return False
            return True

        with ThreadPoolExecutor(max_workers=2) as executor:
            self.assertEqual(sorted(executor.map(writer, (500, 700))), [False, True])
        self.assertEqual(stream_sizes(self.journal), {"config": 1})

    def test_cursor_pagination_is_monotonic(self):
        with self.journal.transaction(write=True) as cursor:
            cursor.append("stage", "b", {"id": "b"}, 0)
            cursor.append("config", "a", {"id": "a"}, 0)
            cursor.append("stage", "a", {"id": "a"}, 0)
        page = browse(self.journal, "stage", 0, 1)
        rest = browse(self.journal, "stage", page.after, 1)
        self.assertTrue(page.more)
        self.assertFalse(rest.more)
        self.assertEqual((page.records[0].identity, rest.records[0].identity), ("b", "a"))
        self.assertGreater(rest.after, page.after)

    def test_read_transaction_is_not_writable(self):
        with self.assertRaises(sqlite3.OperationalError):
            with self.journal.transaction() as cursor:
                cursor.append("attempt", "bad", {"x": 1}, 0)

    def test_invalid_page_and_payload(self):
        with self.assertRaises(JournalError):
            browse(self.journal, None, 0, 0)
        with self.assertRaises(JournalError):
            with self.journal.transaction(write=True) as cursor:
                cursor.append("attempt", "bad", {"value": float("nan")}, 0)
