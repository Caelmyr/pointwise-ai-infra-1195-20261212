"""Whole-range certificates and the site-side scope gate (acceptance B)."""

from fractions import Fraction

from dedup_scope.interval.service import range_commitment
from dedup_scope.publication.contracts import CannotIssue
from dedup_scope.publication.service import (
    audit_release, issue, issue_range, issued, preview_range, put_evidence,
)
from dedup_scope.publication.certificate import make_range_certificate
from dedup_scope.rollout.decision import baseline_decision, scope_decision
from dedup_scope.rollout.service import (
    configure, deploy, deploy_legacy_gate, receipt,
)
from dedup_scope.journal.service import Journal
from tests.fixtures import JournalTestCase, raw_export


class TestRangeCertificate(JournalTestCase):
    def setUp(self):
        super().setUp()
        put_evidence(self.journal, raw_export())

    def test_range_certificate_binds_fingerprint_models_scope_and_gain(self):
        preview = preview_range(self.journal, "dupe-q", 500, 800)
        self.assertEqual(preview["uniform_gain"], "0")
        certificate = issue_range(self.journal, "dupe-q", 500, 800)
        self.assertTrue(certificate["created"])
        self.assertEqual(certificate["kind"], "range")
        self.assertEqual(certificate["scope"], [500, 800])
        self.assertEqual(certificate["gain"], "0")
        self.assertEqual(certificate["threshold"], 500)
        stored = issued(Journal(self.path), "dupe-q")["certificate"]
        self.assertEqual(stored, {k: v for k, v in certificate.items()
                                  if k not in ("created", "worst_thresholds")})
        self.assertEqual(audit_release(self.journal, "dupe-q")["status"], "verified")

    def test_only_one_central_issue_per_evidence_batch(self):
        issue_range(self.journal, "dupe-q", 500, 800)
        with self.assertRaises(CannotIssue):
            issue_range(self.journal, "dupe-q", 500, 700)
        with self.assertRaises(CannotIssue):
            issue(self.journal, "dupe-q")

    def test_point_issue_blocks_a_later_range_issue(self):
        issue(self.journal, "dupe-q")
        with self.assertRaises(CannotIssue):
            issue_range(self.journal, "dupe-q", 500, 800)

    def test_narrow_range_keeps_the_strong_anchor_gain(self):
        certificate = issue_range(self.journal, "dupe-q", 500, 500)
        self.assertEqual(certificate["gain"], "11/20")
        self.assertEqual(certificate["scope"], [500, 500])

    def test_negative_uniform_floor_cannot_be_issued(self):
        from dedup_scope.journal.service import Journal
        from pathlib import Path
        from tempfile import TemporaryDirectory

        raw = raw_export()
        # Concentrate all challenger mass below the anchor: high-threshold floors go negative.
        raw["challenger"]["fragments"][0]["bins"] = [[0, 500, 45], [500, 700, 0], [700, 800, 0], [800, 1001, 0]]
        raw["challenger"]["fragments"][1]["bins"] = [[0, 500, 55], [500, 700, 0], [700, 800, 0], [800, 1001, 0]]
        with TemporaryDirectory() as directory:
            weak_journal = Journal(Path(directory) / "weak.db")
            put_evidence(weak_journal, raw)
            with self.assertRaises(CannotIssue):
                issue_range(weak_journal, "dupe-q", 500, 800)

    def test_certificate_rejects_negative_uniform_gain(self):
        from dedup_scope.cohort.service import read_evidence
        from dedup_scope.interval.contracts import RangeCommitment

        evidence = read_evidence(raw_export())
        bad = RangeCommitment(
            evidence.campaign, "other-fingerprint", 500, 800, 100,
            Fraction(-1, 20), (501,), (), (),
        )
        with self.assertRaises(CannotIssue):
            make_range_certificate(evidence, bad)


class TestScopeGate(JournalTestCase):
    def setUp(self):
        super().setUp()
        put_evidence(self.journal, raw_export())

    def test_narrow_certificate_launch_then_retune_is_rejected(self):
        issue(self.journal, "dupe-q")
        configure(self.journal, "dupe-q", "standard", 500, "0", 0)
        first = deploy(self.journal, "dupe-q", "standard", "launch-500")
        self.assertTrue(first["admitted"])
        self.assertEqual(first["applied_threshold"], 500)
        self.assertEqual(first["model"], "ranker-18")
        configure(self.journal, "dupe-q", "standard", 700, "0", 1)
        second = deploy(self.journal, "dupe-q", "standard", "launch-700")
        # The new threshold is outside the point certificate's [500, 500] scope.
        self.assertFalse(second["admitted"])
        self.assertEqual(second["reason"], "outside_certificate_scope")
        self.assertEqual(second["model"], "ranker-17")
        self.assertIsNone(second["applied_threshold"])
        # The historical receipt still reads back the original authorization.
        self.assertEqual(receipt(Journal(self.path), "dupe-q", "standard", "launch-500"), first)
        self.assertEqual(receipt(self.journal, "dupe-q", "standard", "launch-500")["applied_threshold"], 500)

    def test_wide_certificate_allows_retune_but_blocks_priority_site(self):
        issue_range(self.journal, "dupe-q", 500, 800)
        configure(self.journal, "dupe-q", "standard", 500, "0", 0)
        configure(self.journal, "dupe-q", "priority", 500, "1/3", 0)
        standard = deploy(self.journal, "dupe-q", "standard", "wide-500")
        priority = deploy(self.journal, "dupe-q", "priority", "wide-priority")
        self.assertTrue(standard["admitted"])
        self.assertFalse(priority["admitted"])
        self.assertEqual(priority["reason"], "below_minimum_gain")
        configure(self.journal, "dupe-q", "standard", 700, "0", 1)
        retuned = deploy(self.journal, "dupe-q", "standard", "wide-700")
        self.assertTrue(retuned["admitted"])
        self.assertEqual(retuned["applied_threshold"], 700)
        self.assertEqual(retuned["model"], "ranker-18")
        # The high edge of the scope is still covered; one integer past it would not be.
        configure(self.journal, "dupe-q", "standard", 800, "0", 2)
        at_edge = deploy(self.journal, "dupe-q", "standard", "wide-800")
        self.assertTrue(at_edge["admitted"])
        # A threshold beyond both the scope and the campaign cannot even be configured.
        from dedup_scope.rollout.contracts import RolloutError
        with self.assertRaises(RolloutError):
            configure(self.journal, "dupe-q", "standard", 801, "0", 3)
    def test_replay_returns_the_original_receipt_even_after_retune(self):
        issue(self.journal, "dupe-q")
        configure(self.journal, "dupe-q", "standard", 500, "0", 0)
        first = deploy(self.journal, "dupe-q", "standard", "same-id")
        configure(self.journal, "dupe-q", "standard", 700, "0", 1)
        # Replaying the same request id returns the stored 500 receipt, never a new 700 verdict.
        self.assertEqual(deploy(self.journal, "dupe-q", "standard", "same-id"), first)

    def test_gate_unit_covers_scope_before_gain(self):
        issue_range(self.journal, "dupe-q", 500, 700)
        from dedup_scope.publication.service import current_evidence
        from dedup_scope.rollout.service import require_site
        from dedup_scope.publication.service import find_certificate
        with self.journal.transaction() as cursor:
            evidence = current_evidence(self.journal, "dupe-q")
            cert = find_certificate(cursor, evidence)
        configure(self.journal, "dupe-q", "standard", 750, "0", 0)
        with self.journal.transaction() as cursor:
            profile = require_site(cursor, "dupe-q", "standard")
        decision = scope_decision(profile, "x", cert)
        self.assertEqual(decision.reason, "outside_certificate_scope")
        self.assertEqual(decision.fallback_model, "ranker-17")


class TestFailurePaths(JournalTestCase):
    """The two historical misses must remain reproducible on the same main chain."""

    def setUp(self):
        super().setUp()
        put_evidence(self.journal, raw_export())

    def test_gain_only_gate_wrongly_admits_a_retune_past_scope(self):
        # Correct narrow certificate, but the legacy gate ignores the scope.
        issue(self.journal, "dupe-q")
        configure(self.journal, "dupe-q", "standard", 500, "0", 0)
        good = deploy(self.journal, "dupe-q", "standard", "ok-500")
        self.assertTrue(good["admitted"])
        configure(self.journal, "dupe-q", "standard", 700, "0", 1)
        legacy = deploy_legacy_gate(self.journal, "dupe-q", "standard", "legacy-700")
        # The miss: the gain-only gate reuses the 11/20 anchor certificate at 700.
        self.assertTrue(legacy["admitted"])
        self.assertEqual(legacy["applied_threshold"], 500)
        # The real gate on the same data correctly refuses.
        fixed = deploy(self.journal, "dupe-q", "standard", "fixed-700")
        self.assertFalse(fixed["admitted"])
        self.assertEqual(fixed["reason"], "outside_certificate_scope")

    def test_over_strong_range_certificate_overpromises_to_the_priority_site(self):
        # The statistics fix alone is not enough: a certificate signed with the
        # bucket midpoint instead of the provable floor promises 11/20 everywhere.
        from dedup_scope.cohort.service import read_evidence
        from dedup_scope.publication.contracts import Certificate, RANGE_KIND

        evidence = read_evidence(raw_export())
        forged = Certificate(
            evidence.campaign, "0" * 64, "forged.range",
            evidence.reference.model, evidence.challenger.model,
            evidence.anchor, Fraction(11, 20), RANGE_KIND, 500, 800,
        )
        configure(self.journal, "dupe-q", "priority", 501, "1/3", 0)
        from dedup_scope.rollout.service import require_site
        with self.journal.transaction() as cursor:
            profile = require_site(cursor, "dupe-q", "priority")
        decision = scope_decision(profile, "overpromise", forged)
        # The scope gate cannot detect an over-strong guarantee: 11/20 >= 1/3.
        self.assertTrue(decision.admitted)
        # The real conservative floor at 501 is only 1/20, which must fail 1/3.
        floor = range_commitment(evidence, 501, 501).uniform_gain
        self.assertEqual(floor, Fraction(1, 20))
        self.assertLess(floor, Fraction(1, 3))

    def test_legacy_baseline_decision_still_models_the_old_behavior(self):
        issue(self.journal, "dupe-q")
        configure(self.journal, "dupe-q", "standard", 700, "0", 0)
        from dedup_scope.publication.service import current_evidence, find_certificate
        from dedup_scope.rollout.service import require_site
        with self.journal.transaction() as cursor:
            evidence = current_evidence(self.journal, "dupe-q")
            cert = find_certificate(cursor, evidence)
            profile = require_site(cursor, "dupe-q", "standard")
        legacy = baseline_decision(profile, "old", cert)
        current = scope_decision(profile, "new", cert)
        self.assertTrue(legacy.admitted)
        self.assertFalse(current.admitted)
        self.assertEqual(current.reason, "outside_certificate_scope")
