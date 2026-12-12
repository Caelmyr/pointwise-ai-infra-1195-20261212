"""SQLite layout for immutable records and ordered readbacks."""

import json
import sqlite3

from .contracts import JournalError, Record


SCHEMA = """
    CREATE TABLE IF NOT EXISTS record (
        sequence INTEGER PRIMARY KEY,
        stream TEXT NOT NULL,
        identity TEXT NOT NULL,
        revision INTEGER NOT NULL CHECK (revision > 0),
        payload TEXT NOT NULL,
        UNIQUE (stream, identity, revision)
    );
    CREATE INDEX IF NOT EXISTS record_stream_sequence
        ON record (stream, sequence);
"""

FIELDS = "sequence, stream, identity, revision, payload"


def record_from(row: tuple | None) -> Record | None:
    if row is None:
        return None
    sequence, stream, identity, revision, text = row
    try:
        payload = json.loads(text)
    except ValueError as exc:
        raise JournalError("stored journal entry is not valid JSON") from exc
    if not isinstance(payload, dict):
        raise JournalError("stored journal entry is not an object")
    return Record(sequence, stream, identity, revision, payload)


def encode(payload: dict) -> str:
    try:
        return json.dumps(payload, sort_keys=True, separators=(",", ":"), allow_nan=False)
    except (TypeError, ValueError) as exc:
        raise JournalError("record cannot be written as portable JSON") from exc


def connection_at(path: str) -> sqlite3.Connection:
    return sqlite3.connect(path, timeout=5.0, isolation_level=None)


def initialize(path: str) -> None:
    db = connection_at(path)
    try:
        journal = db.execute("PRAGMA journal_mode=WAL").fetchone()[0]
        if journal.lower() != "wal":
            raise JournalError("release journal requires WAL mode")
        db.executescript(SCHEMA)
    finally:
        db.close()
