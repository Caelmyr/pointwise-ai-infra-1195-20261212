import random

from dedup_scope.cohort.service import read_evidence
from dedup_scope.observatory.contracts import ObservationError
from dedup_scope.observatory.rehearsal import repack, synthesize
from dedup_scope.observatory.service import benchmark, exercise, inspection, run_demo
from dedup_scope.publication.service import issue, put_evidence
from dedup_scope.rollout.service import configure
from tests.fixtures import JournalTestCase, raw_export


class TestObservatoryTests(JournalTestCase):
    def test_inspection_before_and_after_issue(self):
        put_evidence(self.journal, raw_export())
        self.assertIsNone(inspection(self.journal, "dupe-q")["certificate"])
        issue(self.journal, "dupe-q")
        self.assertEqual(inspection(self.journal, "dupe-q")["certificate"]["gain"], "11/20")

    def test_inspection_does_not_treat_retuned_site_as_anchor(self):
        put_evidence(self.journal, raw_export())
        issue(self.journal, "dupe-q")
        configure(self.journal, "dupe-q", "north", 500, "0", 0)
        self.assertTrue(inspection(self.journal, "dupe-q", "north")["at_published_threshold"])
        configure(self.journal, "dupe-q", "north", 700, "0", 1)
        self.assertFalse(inspection(self.journal, "dupe-q", "north")["at_published_threshold"])

    def test_repacked_fragments_preserve_histograms(self):
        raw = synthesize(4)
        original = read_evidence(raw)
        rearranged = read_evidence(repack(raw, random.Random(4)))
        self.assertEqual(rearranged.reference.histogram, original.reference.histogram)
        self.assertEqual(rearranged.challenger.histogram, original.challenger.histogram)

    def test_fuzz_reports_seed_and_partition_invariance(self):
        report = exercise(233, 6)
        self.assertTrue(report.wire()["ok"])
        self.assertEqual(report.wire()["cases"], 6)
        self.assertEqual(report, exercise(233, 6))

    def test_benchmark_reports_requested_work_and_measured_values(self):
        report = benchmark(3, 4)
        self.assertEqual(report.operations, 24)
        self.assertEqual(report.exact_points, 2)
        self.assertGreater(report.throughput, 0)
        self.assertGreater(report.peak_bytes, 0)
        with self.assertRaises(ObservationError):
            benchmark(0, 4)

    def test_demo_issues_and_retrieves_stable_receipts(self):
        initial = run_demo(self.journal, raw_export())
        repeated = run_demo(self.journal, raw_export())
        self.assertTrue(initial["standard"]["admitted"])
        self.assertTrue(initial["priority"]["admitted"])
        self.assertFalse(repeated["certificate"]["created"])
        self.assertEqual(repeated["standard"], initial["standard"])
