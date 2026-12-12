"""Transactions and durable event browsing for rollout operators."""

from contextlib import contextmanager
from pathlib import Path
import sqlite3

from .contracts import JournalConflict, Page, Record, validate_page
from .sql import FIELDS, connection_at, encode, initialize, record_from


class Cursor:
    def __init__(self, db: sqlite3.Connection):
        self._db = db

    def latest(self, stream: str, identity: str) -> Record | None:
        row = self._db.execute(
            f"SELECT {FIELDS} FROM record WHERE stream=? AND identity=? ORDER BY revision DESC LIMIT 1",
            (stream, identity),
        ).fetchone()
        return record_from(row)

    def read(self, stream: str, identity: str, revision: int) -> Record | None:
        row = self._db.execute(
            f"SELECT {FIELDS} FROM record WHERE stream=? AND identity=? AND revision=?",
            (stream, identity, revision),
        ).fetchone()
        return record_from(row)

    def append(self, stream: str, identity: str, payload: dict, expected: int) -> Record:
        last = self.latest(stream, identity)
        revision = last.revision if last else 0
        if revision != expected:
            raise JournalConflict(f"{stream}/{identity}: expected revision {expected}, found {revision}")
        try:
            inserted = self._db.execute(
                "INSERT INTO record(stream, identity, revision, payload) VALUES (?, ?, ?, ?)",
                (stream, identity, revision + 1, encode(payload)),
            )
        except sqlite3.IntegrityError as exc:
            raise JournalConflict(f"conflict appending {stream}/{identity}") from exc
        return Record(inserted.lastrowid, stream, identity, revision + 1, payload)

    def sizes(self) -> dict[str, int]:
        rows = self._db.execute("SELECT stream, COUNT(*) FROM record GROUP BY stream ORDER BY stream")
        return dict(rows)

    def page(self, stream: str | None = None, after: int = 0, limit: int = 50) -> Page:
        validate_page(after, limit)
        if stream is None:
            rows = self._db.execute(
                f"SELECT {FIELDS} FROM record WHERE sequence > ? ORDER BY sequence LIMIT ?", (after, limit + 1),
            )
        else:
            rows = self._db.execute(
                f"SELECT {FIELDS} FROM record WHERE stream=? AND sequence > ? ORDER BY sequence LIMIT ?",
                (stream, after, limit + 1),
            )
        found = tuple(record_from(row) for row in rows)
        entries = found[:limit]
        return Page(entries, entries[-1].sequence if entries else after, len(found) > limit)


class Journal:
    def __init__(self, path: str | Path):
        self.path = str(path)
        initialize(self.path)

    @contextmanager
    def transaction(self, *, write: bool = False):
        db = connection_at(self.path)
        try:
            if not write:
                db.execute("PRAGMA query_only=ON")
            db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            yield Cursor(db)
            db.execute("COMMIT")
        except BaseException:
            if db.in_transaction:
                db.execute("ROLLBACK")
            raise
        finally:
            db.close()


def browse(journal: Journal, stream: str | None, after: int, limit: int) -> Page:
    with journal.transaction() as cursor:
        return cursor.page(stream, after, limit)


def stream_sizes(journal: Journal) -> dict[str, int]:
    """Count committed journal entries by activity stream."""
    with journal.transaction() as cursor:
        return cursor.sizes()
