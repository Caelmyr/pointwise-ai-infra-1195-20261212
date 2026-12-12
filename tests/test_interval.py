"""Conservative coarse-bucket recall-gain bounds (acceptance A)."""

from copy import deepcopy
from fractions import Fraction
from unittest import TestCase

from dedup_scope.cohort.service import evidence_identity, read_evidence
from dedup_scope.interval.contracts import IntervalError
from dedup_scope.interval.service import bounds_at, interval_report, range_commitment
from tests.fixtures import evidence, raw_export


class TestIntervalBounds(TestCase):
    def test_shared_edges_keep_exact_point_gains(self):
        point = bounds_at(evidence(), 500)
        self.assertTrue(point.exact)
        self.assertEqual(point.status, "exact")
        self.assertEqual(point.gain_min, Fraction(11, 20))
        self.assertEqual(point.gain_max, Fraction(11, 20))
        self.assertIsNone(point.midpoint_gain)
        seven_hundred = bounds_at(evidence(), 700)
        self.assertEqual(seven_hundred.gain_min, Fraction(2, 5))

    def test_coarse_bucket_only_keeps_the_provable_floor(self):
        point = bounds_at(evidence(), 501)
        self.assertFalse(point.exact)
        self.assertEqual(point.status, "bounded")
        # The headline acceptance value: 11/20 at the edge must not be claimed at 501.
        self.assertEqual(point.gain_min, Fraction(1, 20))
        self.assertEqual(point.gain_max, Fraction(9, 10))
        self.assertNotEqual(point.gain_min, Fraction(11, 20))
        # The bucket midpoint is surfaced only as an explicitly non-guaranteed hint.
        self.assertEqual(point.midpoint_gain, Fraction(19, 40))
        self.assertNotIn("gain", point.wire())
        self.assertIn("illustrative_midpoint_gain", point.wire())

    def test_worst_case_inside_coarse_buckets_can_reach_zero(self):
        point = bounds_at(evidence(), 701)
        self.assertEqual(point.gain_min, Fraction(0, 1))
        self.assertEqual(point.gain_max, Fraction(1, 2))

    def test_whole_range_uniform_guarantee_is_the_minimum_floor(self):
        commitment = range_commitment(evidence(), 500, 800)
        self.assertEqual(commitment.uniform_gain, Fraction(0, 1))
        self.assertIn(701, commitment.worst_thresholds)
        narrow = range_commitment(evidence(), 500, 500)
        self.assertEqual(narrow.uniform_gain, Fraction(11, 20))
        # Exact shared edges inside the span are listed separately.
        self.assertEqual([p.threshold for p in narrow.exact_points], [500])

    def test_anchor_501_does_not_inherit_anchor_500_gain(self):
        raw = raw_export()
        raw["anchor"] = 501
        moved = read_evidence(raw)
        floor = bounds_at(moved, 501)
        self.assertEqual(floor.gain_min, Fraction(1, 20))
        self.assertNotEqual(floor.gain_min, Fraction(11, 20))

    def test_ordering_shards_and_fragment_replays_keep_the_verdict(self):
        raw = raw_export()
        baseline = evidence_identity(read_evidence(raw))
        repacked = deepcopy(raw)
        for run in ("reference", "challenger"):
            pieces = repacked[run]["fragments"]
            pieces.reverse()
            pieces.append(deepcopy(pieces[0]))
        candidate = read_evidence(repacked)
        self.assertEqual(evidence_identity(candidate), baseline)
        for threshold in (500, 501, 700, 701, 800):
            a = bounds_at(evidence(), threshold)
            b = bounds_at(candidate, threshold)
            self.assertEqual((a.gain_min, a.gain_max), (b.gain_min, b.gain_max))
        self.assertEqual(
            range_commitment(candidate, 500, 800).uniform_gain,
            range_commitment(evidence(), 500, 800).uniform_gain,
        )

    def test_shipped_sharded_sample_matches_the_primary_export(self):
        from pathlib import Path

        from dedup_scope.cohort.service import load_document

        path = Path(__file__).resolve().parents[1] / "data" / "dupe-q-shard.json"
        sharded = read_evidence(load_document(path))
        self.assertEqual(sharded.reference.histogram.bins, evidence().reference.histogram.bins)
        self.assertEqual(sharded.challenger.histogram.bins, evidence().challenger.histogram.bins)
        self.assertEqual(range_commitment(sharded, 500, 800).uniform_gain, Fraction(0, 1))

    def test_empty_population_is_reported_unavailable(self):
        raw = raw_export()
        for run in ("reference", "challenger"):
            for fragment in raw[run]["fragments"]:
                for bucket in fragment["bins"]:
                    bucket[2] = 0
        empty = read_evidence(raw)
        reading = bounds_at(empty, 500)
        self.assertEqual(reading.status, "empty_population")
        self.assertIsNone(reading.gain_min)
        with self.assertRaisesRegex(IntervalError, "empty_population"):
            range_commitment(empty, 500, 800)

    def test_range_must_stay_inside_the_campaign(self):
        with self.assertRaises(IntervalError):
            range_commitment(evidence(), 499, 800)
        with self.assertRaises(IntervalError):
            range_commitment(evidence(), 700, 801)
        with self.assertRaises(IntervalError):
            range_commitment(evidence(), 701, 700)

    def test_report_dedupes_request_order_and_keeps_bounds(self):
        report = interval_report(evidence(), [701, 500, 701])
        self.assertEqual([row["threshold"] for row in report["points"]], [701, 500])
        self.assertEqual(report["points"][0]["gain_min"], "0")
        with self.assertRaises(IntervalError):
            interval_report(evidence(), [])
