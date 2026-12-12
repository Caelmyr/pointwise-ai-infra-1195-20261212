"""Site configuration and immutable deployment receipts."""

from dataclasses import dataclass
from fractions import Fraction


class RolloutError(ValueError):
    pass


class MissingSite(RolloutError):
    pass


class MissingReceipt(RolloutError):
    pass


@dataclass(frozen=True, slots=True)
class Profile:
    campaign: str
    site: str
    threshold: int
    minimum_gain: Fraction
    revision: int

    def wire(self) -> dict:
        return {
            "campaign": self.campaign,
            "site": self.site,
            "threshold": self.threshold,
            "minimum_gain": str(self.minimum_gain),
            "revision": self.revision,
        }


@dataclass(frozen=True, slots=True)
class Decision:
    profile: Profile
    request: str
    admitted: bool
    reason: str
    certificate: str | None
    model: str | None
    applied_threshold: int | None
    fallback_model: str | None = None
    certificate_scope: list[int] | None = None

    def wire(self) -> dict:
        return {
            "campaign": self.profile.campaign,
            "site": self.profile.site,
            "request": self.request,
            "profile_revision": self.profile.revision,
            "requested_threshold": self.profile.threshold,
            "minimum_gain": str(self.profile.minimum_gain),
            "admitted": self.admitted,
            "reason": self.reason,
            "certificate": self.certificate,
            "model": self.model,
            "applied_threshold": self.applied_threshold,
            "fallback_model": self.fallback_model,
            "certificate_scope": self.certificate_scope,
        }
