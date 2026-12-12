from unittest import TestCase

from dedup_scope.scoregrid.contracts import GridError
from dedup_scope.scoregrid.service import (
    coarsen, exact_edges, exact_window_mass, grouped_windows, known_at, merge_fragments,
    partition_profile, read_histogram, threshold_value,
)


class TestScoreGridTests(TestCase):
    def setUp(self):
        self.histogram = read_histogram([[0, 1, 2], [1, 500, 3], [500, 1001, 5]])

    def test_boundary_counts_do_not_double_count(self):
        self.assertEqual(exact_edges(self.histogram), {0: 10, 1: 8, 500: 5})
        self.assertEqual(known_at(self.histogram, 1), 8)
        self.assertIsNone(known_at(self.histogram, 2))

    def test_rejects_overlap_gap_and_bad_terminal(self):
        invalid = (
            [[0, 500, 0], [499, 1001, 0]],
            [[0, 500, 0], [501, 1001, 0]],
            [[0, 1000, 1]],
        )
        for raw in invalid:
            with self.subTest(raw=raw), self.assertRaises(GridError):
                read_histogram(raw)

    def test_strict_integers_and_threshold_domain(self):
        for raw in ([[0, 1001, True]], [[0, 1001, 1.0]], [[0, 1001, -1]]):
            with self.subTest(raw=raw), self.assertRaises(GridError):
                read_histogram(raw)
        for threshold in (-1, 1001, False, "500"):
            with self.subTest(threshold=threshold), self.assertRaises(GridError):
                threshold_value(threshold)
        self.assertEqual(threshold_value(1000), 1000)

    def test_fragment_mass_and_total_limit(self):
        result = merge_fragments([self.histogram, self.histogram])
        self.assertEqual(result.wire(), [[0, 1, 4], [1, 500, 6], [500, 1001, 10]])
        huge = read_histogram([[0, 1001, 10**18]])
        with self.assertRaisesRegex(GridError, "mass"):
            merge_fragments([huge, huge])

    def test_rejects_mixed_partitions_within_producer(self):
        override = read_histogram([[0, 1001, 10]])
        with self.assertRaisesRegex(GridError, "same partition"):
            merge_fragments([self.histogram, override])

    def test_coarsening_keeps_mass_and_published_edges(self):
        combined = coarsen(self.histogram, [0, 500])
        self.assertEqual(combined.wire(), [[0, 500, 5], [500, 1001, 5]])
        self.assertEqual(known_at(combined, 500), known_at(self.histogram, 500))
        with self.assertRaises(GridError):
            coarsen(self.histogram, [0, 2])

    def test_window_and_partition_description(self):
        self.assertEqual(exact_window_mass(self.histogram, 1, 1001), 8)
        self.assertIsNone(exact_window_mass(self.histogram, 2, 500))
        with self.assertRaises(GridError):
            exact_window_mass(self.histogram, 500, 500)
        self.assertEqual(partition_profile(self.histogram)["widest_occupied"], [500, 1001, 5])
        self.assertEqual(partition_profile(self.histogram)["single_score_mass"], 2)

    def test_grouped_windows_keep_unknown_windows_explicit(self):
        windows = grouped_windows(self.histogram, [0, 1, 2, 500, 1001])
        self.assertEqual([window["mass"] for window in windows], [2, None, None, 5])
        with self.assertRaises(GridError):
            grouped_windows(self.histogram, [0, 500, 500])
