"""Coalition release records and explicit business refusal codes."""

from dataclasses import dataclass
from fractions import Fraction
import re


class PublicationError(ValueError):
    pass


class MissingCampaign(PublicationError):
    pass


class CampaignConflict(PublicationError):
    pass


class CannotIssue(PublicationError):
    pass


_GAIN = re.compile(r"-?[0-9]{1,20}(?:/[1-9][0-9]{0,19}|\.[0-9]{1,20})?")


def gain_value(raw: object) -> Fraction:
    if not isinstance(raw, str) or _GAIN.fullmatch(raw) is None:
        raise PublicationError("gain must be an exact decimal or fraction string")
    gain = Fraction(raw)
    if not -1 <= gain <= 1:
        raise PublicationError("gain must be within [-1,1]")
    return gain


@dataclass(frozen=True, slots=True)
class Certificate:
    campaign: str
    evidence: str
    number: str
    reference: str
    challenger: str
    threshold: int
    gain: Fraction

    def wire(self) -> dict:
        return {
            "campaign": self.campaign,
            "evidence": self.evidence,
            "number": self.number,
            "reference": self.reference,
            "challenger": self.challenger,
            "threshold": self.threshold,
            "gain": str(self.gain),
        }
