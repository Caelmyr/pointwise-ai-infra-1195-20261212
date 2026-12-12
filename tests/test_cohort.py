from copy import deepcopy
from unittest import TestCase

from dedup_scope.cohort.contracts import EvidenceError
from dedup_scope.cohort.service import evidence_identity, parse_document, read_evidence, summarize
from tests.fixtures import raw_export


class TestCohortTests(TestCase):
    def test_canonical_order_and_replayed_fragments(self):
        raw = raw_export()
        baseline = evidence_identity(read_evidence(raw))
        for field in ("reference", "challenger"):
            pieces = raw[field]["fragments"]
            pieces.reverse()
            pieces.append(deepcopy(pieces[0]))
        self.assertEqual(evidence_identity(read_evidence(raw)), baseline)

    def test_conflicting_fragment_replay(self):
        raw = raw_export()
        replay = deepcopy(raw["reference"]["fragments"][0])
        replay["bins"][0][2] += 1
        raw["reference"]["fragments"].append(replay)
        with self.assertRaisesRegex(EvidenceError, "conflicting"):
            read_evidence(raw)

    def test_cross_fold_exposure_is_rejected(self):
        raw = raw_export()
        raw["challenger"]["fold"] = "training-fold"
        with self.assertRaisesRegex(EvidenceError, "same checked population"):
            read_evidence(raw)

    def test_population_digest_must_match_even_with_same_count(self):
        raw = raw_export()
        raw["challenger"]["population"] = "fc" * 32
        with self.assertRaises(EvidenceError):
            read_evidence(raw)

    def test_matching_ids_do_not_replace_mass_conservation(self):
        raw = raw_export()
        raw["challenger"]["fragments"][0]["bins"][0][2] = 1
        with self.assertRaisesRegex(EvidenceError, "mass differs"):
            read_evidence(raw)

    def test_duplicate_keys_and_unexpected_fields(self):
        with self.assertRaisesRegex(EvidenceError, "duplicate JSON key"):
            parse_document('{"x":{"threshold":1,"threshold":2}}')
        raw = raw_export()
        raw["reference"]["raw_scores"] = [200, 500]
        with self.assertRaisesRegex(EvidenceError, "surplus"):
            read_evidence(raw)

    def test_auditor_sees_independent_partition_resolutions(self):
        summary = summarize(read_evidence(raw_export()))
        self.assertEqual(summary["positive_count"], 100)
        self.assertEqual(summary["reference_partition"]["buckets"], 3)
        self.assertEqual(summary["challenger_partition"]["buckets"], 4)
