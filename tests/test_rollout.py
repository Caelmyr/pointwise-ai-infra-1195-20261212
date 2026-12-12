from dedup_scope.journal.contracts import JournalConflict
from dedup_scope.journal.service import Journal
from dedup_scope.publication.service import issue, put_evidence
from dedup_scope.rollout.contracts import MissingReceipt, MissingSite, RolloutError
from dedup_scope.rollout.service import configuration_history, configure, deploy, receipt, site_status
from tests.fixtures import JournalTestCase, raw_export


class TestRolloutTests(JournalTestCase):
    def setUp(self):
        super().setUp()
        put_evidence(self.journal, raw_export())

    def test_normal_anchor_launch_stores_the_actual_threshold(self):
        configure(self.journal, "dupe-q", "north", 500, "1/3", 0)
        issue(self.journal, "dupe-q")
        result = deploy(self.journal, "dupe-q", "north", "launch-a")
        self.assertTrue(result["admitted"])
        self.assertEqual(result["applied_threshold"], 500)
        self.assertEqual(result["model"], "ranker-18")

    def test_missing_certificate_and_failed_gain_have_different_reasons(self):
        configure(self.journal, "dupe-q", "north", 500, "3/4", 0)
        self.assertEqual(deploy(self.journal, "dupe-q", "north", "first")["reason"], "missing_certificate")
        issue(self.journal, "dupe-q")
        row = deploy(self.journal, "dupe-q", "north", "second")
        self.assertFalse(row["admitted"])
        self.assertEqual(row["reason"], "below_minimum_gain")
        self.assertIsNone(row["applied_threshold"])

    def test_retune_reads_current_profile_and_historical_receipt(self):
        configure(self.journal, "dupe-q", "north", 500, "0", 0)
        issue(self.journal, "dupe-q")
        previous = deploy(self.journal, "dupe-q", "north", "first")
        configure(self.journal, "dupe-q", "north", 700, "0", 1)
        reopened = Journal(self.path)
        self.assertEqual(receipt(reopened, "dupe-q", "north", "first"), previous)
        self.assertEqual(deploy(reopened, "dupe-q", "north", "first"), previous)
        self.assertEqual(site_status(reopened, "dupe-q", "north")["threshold"], 700)

    def test_stale_retune_is_rejected(self):
        configure(self.journal, "dupe-q", "north", 500, "0", 0)
        with self.assertRaises(JournalConflict):
            configure(self.journal, "dupe-q", "north", 700, "0", 0)
        self.assertEqual(site_status(self.journal, "dupe-q", "north")["threshold"], 500)

    def test_out_of_range_tuning_is_rejected(self):
        with self.assertRaises(RolloutError):
            configure(self.journal, "dupe-q", "north", 801, "0", 0)
        with self.assertRaises(MissingSite):
            site_status(self.journal, "dupe-q", "north")

    def test_history_paginates_and_profiles_are_isolated(self):
        configure(self.journal, "dupe-q", "north", 500, "0", 0)
        configure(self.journal, "dupe-q", "south", 810 - 10, "0", 0)
        configure(self.journal, "dupe-q", "north", 775, "1/2", 1)
        latest = configuration_history(self.journal, "dupe-q", "north", limit=1)
        self.assertTrue(latest["earlier_changes"])
        self.assertEqual([p["threshold"] for p in latest["changes"]], [775])
        self.assertEqual(site_status(self.journal, "dupe-q", "north", 1)["threshold"], 500)
        self.assertEqual(site_status(self.journal, "dupe-q", "south")["threshold"], 800)

    def test_request_is_scoped_to_the_site(self):
        configure(self.journal, "dupe-q", "north", 500, "0", 0)
        configure(self.journal, "dupe-q", "south", 500, "0", 0)
        deploy(self.journal, "dupe-q", "north", "test-id")
        with self.assertRaises(MissingReceipt):
            receipt(self.journal, "dupe-q", "south", "test-id")
