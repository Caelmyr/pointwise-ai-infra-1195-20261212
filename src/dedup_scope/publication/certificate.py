"""Build and read back the shared-edge release record."""

from ..cohort.contracts import Evidence
from ..cohort.service import evidence_identity
from ..diagnostic.contracts import Reading
from ..scoregrid.service import threshold_value
from .contracts import CannotIssue, Certificate, PublicationError, gain_value


def make_point_certificate(evidence: Evidence, reading: Reading) -> Certificate:
    if reading.threshold != evidence.anchor:
        raise CannotIssue("fixed release requires the campaign anchor")
    if reading.rates is None:
        raise CannotIssue(f"anchor has no exact recall evidence: {reading.status}")
    if reading.rates.improvement < 0:
        raise CannotIssue("a negative recall gain cannot be published")
    fingerprint = evidence_identity(evidence)
    return Certificate(
        evidence.campaign, fingerprint, f"{evidence.campaign}.{fingerprint[:16]}",
        evidence.reference.model, evidence.challenger.model, evidence.anchor, reading.rates.improvement,
    )


def decode_certificate(payload: dict) -> Certificate:
    try:
        certificate = Certificate(
            payload["campaign"],
            payload["evidence"],
            payload["number"],
            payload["reference"],
            payload["challenger"],
            threshold_value(payload["threshold"]),
            gain_value(payload["gain"]),
        )
    except (KeyError, TypeError, ValueError) as exc:
        raise PublicationError("stored certificate is invalid") from exc
    if certificate.gain < 0:
        raise PublicationError("stored certificate has a negative guarantee")
    return certificate


def corroborate(certificate: Certificate, evidence: Evidence) -> None:
    if certificate.campaign != evidence.campaign or certificate.evidence != evidence_identity(evidence):
        raise PublicationError("certificate does not identify the stored evidence")
    if (certificate.reference, certificate.challenger) != (evidence.reference.model, evidence.challenger.model):
        raise PublicationError("certificate names different models than the evaluation")
    if certificate.threshold != evidence.anchor:
        raise PublicationError("certificate does not match the campaign anchor")
