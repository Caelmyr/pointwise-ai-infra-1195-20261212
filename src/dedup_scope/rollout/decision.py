"""Site-level rollout rules for point and whole-range certificates."""

from ..cohort.contracts import Evidence
from ..journal.contracts import Record
from ..publication.contracts import Certificate, gain_value
from ..scoregrid.service import threshold_value
from .contracts import Decision, Profile, RolloutError


def parse_profile(record: Record) -> Profile:
    try:
        body = record.payload
        return Profile(
            body["campaign"],
            body["site"],
            threshold_value(body["threshold"]),
            gain_value(body["minimum_gain"]),
            record.revision,
        )
    except (KeyError, TypeError, ValueError) as exc:
        raise RolloutError("stored profile cannot be read") from exc


def profile_at(evidence: Evidence, site: str, threshold: int, minimum: str, revision: int) -> Profile:
    threshold = threshold_value(threshold)
    if not evidence.low <= threshold <= evidence.high:
        raise RolloutError("site threshold is outside the campaign")
    gain = gain_value(minimum)
    if gain < 0:
        raise RolloutError("minimum gain must be nonnegative")
    return Profile(evidence.campaign, site, threshold, gain, revision)


def scope_decision(profile: Profile, request: str, certificate: Certificate | None) -> Decision:
    """Gate on the certificate's actual scope before comparing the gain promise."""
    if certificate is None:
        return Decision(profile, request, False, "missing_certificate", None, None, None)
    scope = [certificate.scope_low, certificate.scope_high]
    if not certificate.covers(profile.threshold):
        # The old success record authorized its own threshold only; a retuned
        # site outside the signed scope stays on the in-use model.
        return Decision(
            profile, request, False, "outside_certificate_scope",
            certificate.number, certificate.reference, None,
            certificate.reference, scope,
        )
    if certificate.gain < profile.minimum_gain:
        return Decision(
            profile, request, False, "below_minimum_gain",
            certificate.number, certificate.reference, None,
            certificate.reference, scope,
        )
    return Decision(
        profile,
        request,
        True,
        "anchor_release" if not certificate.is_range else "range_release",
        certificate.number,
        certificate.challenger,
        profile.threshold if certificate.is_range else certificate.threshold,
        certificate.reference,
        scope,
    )


# Legacy gate kept only to reproduce the historical miss in the regression
# suite: it compares the promised gain but never checks the certificate scope.
def baseline_decision(profile: Profile, request: str, certificate: Certificate | None) -> Decision:
    if certificate is None:
        return Decision(profile, request, False, "missing_certificate", None, None, None)
    if certificate.gain < profile.minimum_gain:
        return Decision(profile, request, False, "below_minimum_gain", certificate.number, None, None)
    return Decision(
        profile,
        request,
        True,
        "anchor_release",
        certificate.number,
        certificate.challenger,
        certificate.threshold,
    )
