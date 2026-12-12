"""Accept evaluation exports and store one signed record per campaign."""

from ..cohort.contracts import Evidence
from ..cohort.service import campaign_key, evidence_identity, read_evidence, summarize
from ..diagnostic.service import reading_at
from ..interval.service import range_commitment
from ..journal.service import Cursor, Journal
from .certificate import (
    corroborate, decode_certificate, make_point_certificate, make_range_certificate,
)
from .contracts import CampaignConflict, CannotIssue, Certificate, MissingCampaign


EVIDENCE_STREAM = "evidence"
CERTIFICATE_STREAM = "certificate"


def put_evidence(journal: Journal, raw: object) -> dict:
    evidence = read_evidence(raw)
    wire = evidence.wire()
    with journal.transaction(write=True) as cursor:
        previous = cursor.latest(EVIDENCE_STREAM, evidence.campaign)
        if previous is None:
            cursor.append(EVIDENCE_STREAM, evidence.campaign, wire, 0)
            created = True
        elif previous.payload == wire:
            created = False
        else:
            raise CampaignConflict("campaign already has a different checked export")
    return dict(summarize(evidence), created=created)


def require_evidence(cursor: Cursor, campaign: str) -> Evidence:
    row = cursor.latest(EVIDENCE_STREAM, campaign_key(campaign))
    if row is None:
        raise MissingCampaign(f"evidence for {campaign} was not imported")
    return read_evidence(row.payload)


def current_evidence(journal: Journal, campaign: str) -> Evidence:
    with journal.transaction() as cursor:
        return require_evidence(cursor, campaign)


def find_certificate(cursor: Cursor, evidence: Evidence) -> Certificate | None:
    row = cursor.latest(CERTIFICATE_STREAM, evidence.campaign)
    if row is None:
        return None
    current = decode_certificate(row.payload)
    corroborate(current, evidence)
    return current


def issue(journal: Journal, campaign: str) -> dict:
    with journal.transaction(write=True) as cursor:
        evidence = require_evidence(cursor, campaign)
        prior = find_certificate(cursor, evidence)
        if prior is not None:
            if prior.is_range:
                raise CannotIssue(
                    f"campaign {campaign} already holds range certificate {prior.number}; "
                    "only one central issue is allowed"
                )
            return dict(prior.wire(), created=False)
        reading = reading_at(evidence, evidence.anchor)
        cert = make_point_certificate(evidence, reading)
        cursor.append(CERTIFICATE_STREAM, campaign, cert.wire(), 0)
        return dict(cert.wire(), created=True)


def preview_range(journal: Journal, campaign: str, low: int, high: int) -> dict:
    """Compute the conservative range promise without consuming the signing slot."""
    evidence = current_evidence(journal, campaign)
    return range_commitment(evidence, low, high).wire()


def issue_range(journal: Journal, campaign: str, low: int, high: int) -> dict:
    """Sign the single central certificate as a uniform whole-range guarantee."""
    with journal.transaction(write=True) as cursor:
        evidence = require_evidence(cursor, campaign)
        prior = find_certificate(cursor, evidence)
        if prior is not None:
            raise CannotIssue(
                f"campaign {campaign} already holds certificate {prior.number}; only one central issue is allowed"
            )
        commitment = range_commitment(evidence, low, high)
        cert = make_range_certificate(evidence, commitment)
        cursor.append(CERTIFICATE_STREAM, campaign, cert.wire(), 0)
        return dict(cert.wire(), created=True, worst_thresholds=list(commitment.worst_thresholds))


def issued(journal: Journal, campaign: str) -> dict:
    with journal.transaction() as cursor:
        evidence = require_evidence(cursor, campaign)
        cert = find_certificate(cursor, evidence)
        return {
            "campaign": evidence.campaign,
            "evidence": evidence_identity(evidence),
            "certificate": cert.wire() if cert is not None else None,
        }


def audit_release(journal: Journal, campaign: str) -> dict:
    """Read the archived evidence and the certificate under one read snapshot."""
    with journal.transaction() as cursor:
        evidence = require_evidence(cursor, campaign)
        audit = summarize(evidence)
        certificate = find_certificate(cursor, evidence)
        if certificate is None:
            return dict(audit, status="unsigned", certificate=None)
        if certificate.is_range:
            commitment = range_commitment(evidence, certificate.scope_low, certificate.scope_high)
            actual = commitment.uniform_gain
        else:
            anchor = reading_at(evidence, evidence.anchor)
            actual = anchor.rates.improvement if anchor.rates is not None else None
        return dict(
            audit,
            status="verified" if actual == certificate.gain else "inconsistent",
            certificate=certificate.wire(),
            witnessed_gain=str(actual) if actual is not None else None,
        )
