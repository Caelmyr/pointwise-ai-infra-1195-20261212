from fractions import Fraction
from unittest import TestCase

from dedup_scope.cohort.service import read_evidence
from dedup_scope.diagnostic.contracts import DiagnosticError, RatePair
from dedup_scope.diagnostic.service import read_points, reading_at, readiness, shared_edges, window_overview
from tests.fixtures import evidence, raw_export


class TestDiagnosticTests(TestCase):
    def test_shared_anchor_uses_real_population(self):
        row = reading_at(evidence(), 500)
        self.assertEqual(row.status, "exact")
        self.assertEqual(row.rates.reference, Fraction(45, 100))
        self.assertEqual(row.rates.challenger, Fraction(1))
        self.assertEqual(row.rates.improvement, Fraction(11, 20))

    def test_normalizes_by_effective_mass_not_fragment_count(self):
        raw = raw_export()
        replacement = {
            "reference": [[0, 500, 50], [500, 700, 20], [700, 1001, 5]],
            "challenger": [[0, 500, 0], [500, 700, 40], [700, 800, 30], [800, 1001, 5]],
        }
        for model, bins in replacement.items():
            raw[model]["fragments"][0]["bins"] = bins
        # Candidate and reference share the same cohort. Its two fragments are not equal size.
        reading = reading_at(read_evidence(raw), 500)
        self.assertEqual(reading.rates.population, 125)
        self.assertEqual(reading.rates.improvement, Fraction(3, 5))

    def test_large_counts_keep_exact_comparison(self):
        huge = 2**57 + 3
        rate = RatePair(huge - 2, huge - 1, huge)
        self.assertEqual(rate.wire()["positive_count"], huge)
        self.assertEqual(rate.improvement, Fraction(1, huge))

    def test_empty_positive_population_is_unavailable(self):
        raw = raw_export()
        for run in ("reference", "challenger"):
            for frag in raw[run]["fragments"]:
                for row in frag["bins"]:
                    row[2] = 0
        reading = reading_at(read_evidence(raw), 500).wire()
        self.assertEqual(reading["status"], "empty_population")
        self.assertNotIn("gain", reading)

    def test_unilateral_edge_is_not_exact(self):
        report = shared_edges(evidence())
        self.assertEqual(report["partition"], {"reference_only": [], "challenger_only": [800], "shared": [500, 700]})
        row = reading_at(evidence(), 800)
        self.assertTrue(row.challenger_edge)
        self.assertIsNone(row.rates)

    def test_report_order_and_range(self):
        report = read_points(evidence(), [700, 500, 700, 501])
        self.assertEqual([r["threshold"] for r in report["points"]], [700, 500, 501])
        for bad in ([], [499]):
            with self.subTest(bad=bad), self.assertRaises(DiagnosticError):
                read_points(evidence(), bad)

    def test_window_counts_report_unresolved_positions(self):
        window = window_overview(evidence(), 500, 800)
        self.assertEqual(window["unknown_count"], 299)
        self.assertEqual(readiness(evidence())["unresolved_thresholds"], 299)
        with self.assertRaises(DiagnosticError):
            window_overview(evidence(), 800, 500)
