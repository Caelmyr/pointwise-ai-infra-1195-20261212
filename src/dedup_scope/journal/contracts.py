"""Public interface for the release audit journal."""

from dataclasses import dataclass


class JournalError(RuntimeError):
    """The journal could not honor the operation."""


class JournalConflict(JournalError):
    """Another record is at the expected identity or revision."""


@dataclass(frozen=True, slots=True)
class Record:
    sequence: int
    stream: str
    identity: str
    revision: int
    payload: dict

    def public(self) -> dict:
        return {
            "sequence": self.sequence,
            "stream": self.stream,
            "identity": self.identity,
            "revision": self.revision,
            "data": self.payload,
        }


@dataclass(frozen=True, slots=True)
class Page:
    records: tuple[Record, ...]
    after: int
    more: bool

    def public(self) -> dict:
        return {
            "records": [entry.public() for entry in self.records],
            "after": self.after,
            "more": self.more,
        }


def validate_page(after: int, limit: int) -> None:
    if type(after) is not int or not 0 <= after <= 2**63 - 1:
        raise JournalError("after must be a nonnegative journal sequence")
    if type(limit) is not int or not 1 <= limit <= 200:
        raise JournalError("journal page size must be between 1 and 200")
