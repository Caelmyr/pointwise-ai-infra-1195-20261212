"""Shared sanitized evaluation exports and temporary ledgers for regression tests."""

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from dedup_scope.cohort.service import load_document, read_evidence
from dedup_scope.journal.service import Journal


EXPORT = Path(__file__).resolve().parents[1] / "data" / "dupe-q.json"


def raw_export():
    return load_document(EXPORT)


def evidence():
    return read_evidence(raw_export())


class JournalTestCase(TestCase):
    def setUp(self):
        workspace = TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.path = Path(workspace.name) / "release.db"
        self.journal = Journal(self.path)
