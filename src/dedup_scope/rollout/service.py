"""Retune site policy and record each deployment request once."""

from ..cohort.service import campaign_key, consumer_key, request_key
from ..journal.service import Cursor, Journal
from ..publication.service import find_certificate, require_evidence
from .contracts import MissingReceipt, MissingSite, Profile, RolloutError
from .decision import baseline_decision, parse_profile, profile_at, scope_decision


PROFILE_STREAM = "site"
RECEIPT_STREAM = "rollout"


def site_identity(campaign: str, site: str) -> str:
    return f"{campaign_key(campaign)}/{consumer_key(site)}"


def request_identity(campaign: str, site: str, request: str) -> str:
    return f"{site_identity(campaign, site)}/{request_key(request)}"


def require_site(cursor: Cursor, campaign: str, site: str) -> Profile:
    row = cursor.latest(PROFILE_STREAM, site_identity(campaign, site))
    if row is None:
        raise MissingSite(f"site {site} has no configuration for {campaign}")
    return parse_profile(row)


def configure(journal: Journal, campaign: str, site: str, threshold: int, minimum: str, expected: int) -> dict:
    key = site_identity(campaign, site)
    if type(expected) is not int or expected < 0:
        raise RolloutError("expected revision must be a nonnegative integer")
    with journal.transaction(write=True) as cursor:
        evidence = require_evidence(cursor, campaign)
        profile = profile_at(evidence, site, threshold, minimum, expected + 1)
        row = cursor.append(PROFILE_STREAM, key, profile.wire(), expected)
        return parse_profile(row).wire()


def site_status(journal: Journal, campaign: str, site: str, revision: int | None = None) -> dict:
    with journal.transaction() as cursor:
        if revision is None:
            return require_site(cursor, campaign, site).wire()
        if type(revision) is not int or not 1 <= revision <= 2**63 - 1:
            raise RolloutError("site revision must be a positive integer")
        row = cursor.read(PROFILE_STREAM, site_identity(campaign, site), revision)
        if row is None:
            raise MissingSite("site revision could not be found")
        return parse_profile(row).wire()


def deploy(journal: Journal, campaign: str, site: str, request: str) -> dict:
    key = request_identity(campaign, site, request)
    with journal.transaction(write=True) as cursor:
        existing = cursor.latest(RECEIPT_STREAM, key)
        if existing is not None:
            return existing.payload
        evidence = require_evidence(cursor, campaign)
        profile = require_site(cursor, campaign, site)
        cert = find_certificate(cursor, evidence)
        result = scope_decision(profile, request, cert).wire()
        cursor.append(RECEIPT_STREAM, key, result, 0)
        return result


def deploy_legacy_gate(journal: Journal, campaign: str, site: str, request: str) -> dict:
    """Reproduce the historical gain-only gate (no scope check) for regression.

    This deliberately bypasses the certificate scope so the failure mode
    "correct statistics, but a deploy gate that never checks the scope" can be
    demonstrated and locked down by tests. It is never used by the real deploy.
    """
    key = request_identity(campaign, site, request)
    with journal.transaction(write=True) as cursor:
        existing = cursor.latest(RECEIPT_STREAM, key)
        if existing is not None:
            return existing.payload
        evidence = require_evidence(cursor, campaign)
        profile = require_site(cursor, campaign, site)
        cert = find_certificate(cursor, evidence)
        result = baseline_decision(profile, request, cert).wire()
        cursor.append(RECEIPT_STREAM, key, result, 0)
        return result


def receipt(journal: Journal, campaign: str, site: str, request: str) -> dict:
    with journal.transaction() as cursor:
        row = cursor.latest(RECEIPT_STREAM, request_identity(campaign, site, request))
        if row is None:
            raise MissingReceipt("deployment request could not be found")
        return row.payload


def configuration_history(journal: Journal, campaign: str, site: str, limit: int = 10) -> dict:
    if type(limit) is not int or not 1 <= limit <= 100:
        raise RolloutError("history size must be between 1 and 100")
    key = site_identity(campaign, site)
    with journal.transaction() as cursor:
        current = require_site(cursor, campaign, site)
        earliest = max(1, current.revision - limit + 1)
        changes = []
        for revision in range(earliest, current.revision + 1):
            row = cursor.read(PROFILE_STREAM, key, revision)
            if row is None:
                raise RolloutError("site configuration history has a missing revision")
            changes.append(parse_profile(row).wire())
    return {"site": site, "campaign": campaign, "earlier_changes": earliest > 1, "changes": changes}
