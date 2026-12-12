from concurrent.futures import ThreadPoolExecutor
from fractions import Fraction

from dedup_scope.journal.service import Journal, stream_sizes
from dedup_scope.publication.contracts import CampaignConflict, CannotIssue, MissingCampaign, PublicationError, gain_value
from dedup_scope.publication.service import audit_release, issue, issued, put_evidence
from tests.fixtures import JournalTestCase, raw_export


class TestPublicationTests(JournalTestCase):
    def test_publish_and_read_after_reopen(self):
        put_evidence(self.journal, raw_export())
        certificate = issue(self.journal, "dupe-q")
        stored = issued(Journal(self.path), "dupe-q")["certificate"]
        self.assertEqual(stored["number"], certificate["number"])
        self.assertEqual(stored["gain"], "11/20")
        self.assertEqual(audit_release(self.journal, "dupe-q")["status"], "verified")

    def test_retry_idempotency_reserves_one_document(self):
        put_evidence(self.journal, raw_export())
        self.assertFalse(put_evidence(self.journal, raw_export())["created"])
        first = issue(self.journal, "dupe-q")
        second = issue(self.journal, "dupe-q")
        self.assertEqual(first["number"], second["number"])
        self.assertFalse(second["created"])
        self.assertEqual(stream_sizes(self.journal), {"evidence": 1, "certificate": 1})

    def test_concurrent_issues_hold_the_one_slot(self):
        put_evidence(self.journal, raw_export())
        with ThreadPoolExecutor(max_workers=2) as workers:
            results = list(workers.map(lambda _: issue(self.journal, "dupe-q"), range(2)))
        self.assertEqual(len({item["number"] for item in results}), 1)
        self.assertEqual(sum(item["created"] for item in results), 1)

    def test_existing_binding_cannot_be_replaced(self):
        raw = raw_export()
        put_evidence(self.journal, raw)
        raw["anchor"] = 700
        with self.assertRaises(CampaignConflict):
            put_evidence(self.journal, raw)

    def test_unsigned_and_missing_campaign_are_distinct(self):
        with self.assertRaises(MissingCampaign):
            issued(self.journal, "dupe-q")
        put_evidence(self.journal, raw_export())
        self.assertIsNone(issued(self.journal, "dupe-q")["certificate"])
        self.assertEqual(audit_release(self.journal, "dupe-q")["status"], "unsigned")

    def test_nonshared_anchor_cannot_use_fixed_workflow(self):
        raw = raw_export()
        raw["anchor"] = 501
        put_evidence(self.journal, raw)
        with self.assertRaises(CannotIssue):
            issue(self.journal, "dupe-q")

    def test_gain_parser_does_not_compare_rounded_floats(self):
        self.assertEqual(gain_value("0.5000000000000000001") > Fraction(1, 2), True)
        for invalid in ("NaN", "1/0", "1.1", 0.1):
            with self.assertRaises(PublicationError):
                gain_value(invalid)
