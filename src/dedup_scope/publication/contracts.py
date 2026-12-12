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

POINT_KIND = "point"
RANGE_KIND = "range"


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
    kind: str = POINT_KIND
    low: int | None = None
    high: int | None = None

    @property
    def scope_low(self) -> int:
        return self.threshold if self.low is None else self.low

    @property
    def scope_high(self) -> int:
        return self.threshold if self.high is None else self.high

    @property
    def is_range(self) -> bool:
        return self.kind == RANGE_KIND

    def covers(self, threshold: int) -> bool:
        """A site threshold is only authorized inside the certificate's scope."""
        return self.scope_low <= threshold <= self.scope_high

    def wire(self) -> dict:
        result = {
            "campaign": self.campaign,
            "evidence": self.evidence,
            "number": self.number,
            "reference": self.reference,
            "challenger": self.challenger,
            "kind": self.kind,
            "threshold": self.threshold,
            "gain": str(self.gain),
        }
        if self.kind == RANGE_KIND:
            result["scope"] = [self.scope_low, self.scope_high]
            result["low"] = self.scope_low
            result["high"] = self.scope_high
        return result
