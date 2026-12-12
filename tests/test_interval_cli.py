import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from dedup_scope.__main__ import main
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO

from tests.fixtures import EXPORT


class TestIntervalCliTests(TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        self.db = self.directory / "interval.db"

    def call(self, *args, expected=0):
        out, err = StringIO(), StringIO()
        argv = ["--db", str(self.db), *args]
        with redirect_stdout(out), redirect_stderr(err):
            code = main(argv)
        self.assertEqual(code, expected, err.getvalue())
        return json.loads(out.getvalue() if expected == 0 else err.getvalue())

    def test_interval_diagnosis_keeps_midpoint_non_guaranteed(self):
        self.call("import", str(EXPORT))
        report = self.call("interval", "dupe-q", "500", "501", "700", "701")
        by_threshold = {row["threshold"]: row for row in report["points"]}
        self.assertEqual(by_threshold[500]["gain"], "11/20")
        self.assertEqual(by_threshold[501]["gain_min"], "1/20")
        self.assertEqual(by_threshold[501]["illustrative_midpoint_gain"], "19/40")
        self.assertNotIn("gain", by_threshold[501])
        self.assertEqual(by_threshold[700]["gain"], "2/5")
        self.assertEqual(by_threshold[701]["gain_min"], "0")

    def test_promise_preview_does_not_consume_signing_slot(self):
        self.call("import", str(EXPORT))
        promise = self.call("promise", "dupe-q", "500", "800")
        self.assertEqual(promise["uniform_gain"], "0")
        stats = self.call("stats")
        self.assertNotIn("certificate", stats["journal_activity"])
        # The point workflow still works because nothing was signed.
        certificate = self.call("issue", "dupe-q")
        self.assertEqual(certificate["gain"], "11/20")

    def test_narrow_and_wide_strategy_replay_through_cli(self):
        # Narrow chain in its own ledger.
        narrow = self.directory / "narrow.db"
        def ncall(*args):
            out, err = StringIO(), StringIO()
            with redirect_stdout(out), redirect_stderr(err):
                code = main(["--db", str(narrow), *args])
            self.assertEqual(code, 0, err.getvalue())
            return json.loads(out.getvalue())

        ncall("import", str(EXPORT))
        ncall("issue", "dupe-q")
        ncall("configure", "dupe-q", "standard", "500", "0", "--expected", "0")
        first = ncall("deploy", "dupe-q", "standard", "r500")
        self.assertTrue(first["admitted"])
        ncall("configure", "dupe-q", "standard", "700", "0", "--expected", "1")
        second = ncall("deploy", "dupe-q", "standard", "r700")
        self.assertFalse(second["admitted"])
        self.assertEqual(second["reason"], "outside_certificate_scope")
        self.assertEqual(ncall("receipt", "dupe-q", "standard", "r500")["applied_threshold"], 500)

    def test_wide_range_cli_and_cold_reopen(self):
        self.call("import", str(EXPORT))
        certificate = self.call("issue-range", "dupe-q", "500", "800")
        self.assertEqual(certificate["scope"], [500, 800])
        self.call("configure", "dupe-q", "standard", "500", "0", "--expected", "0")
        self.call("configure", "dupe-q", "priority", "500", "1/3", "--expected", "0")
        standard = self.call("deploy", "dupe-q", "standard", "s-500")
        priority = self.call("deploy", "dupe-q", "priority", "p-500")
        self.assertTrue(standard["admitted"])
        self.assertFalse(priority["admitted"])
        self.call("configure", "dupe-q", "standard", "700", "0", "--expected", "1")
        retuned = self.call("deploy", "dupe-q", "standard", "s-700")
        self.assertTrue(retuned["admitted"])
        self.assertEqual(retuned["applied_threshold"], 700)
        # A second signing attempt is a business conflict.
        out, err = StringIO(), StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = main(["--db", str(self.db), "issue-range", "dupe-q", "500", "700"])
        self.assertEqual(code, 2)
        self.assertIn("already holds", json.loads(err.getvalue())["error"])
        # Cold reopen still reads the certificate and historical receipts.
        reopened = self.call("certificate", "dupe-q")
        self.assertEqual(reopened["certificate"]["scope"], [500, 800])
        self.assertEqual(self.call("receipt", "dupe-q", "standard", "s-500")["reason"], "range_release")

    def test_demo_range_and_demo_scope_run_without_a_db_file(self):
        for command in ("demo-range", "demo-scope"):
            out, err = StringIO(), StringIO()
            with redirect_stdout(out), redirect_stderr(err):
                code = main([command])
            self.assertEqual(code, 0, err.getvalue())
            data = json.loads(out.getvalue())
            self.assertIn("certificate", data)
        self.assertFalse(self.db.exists())
