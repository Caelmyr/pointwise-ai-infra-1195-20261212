from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from dedup_scope.__main__ import main
from tests.fixtures import EXPORT, raw_export


class TestCliTests(TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        self.db = self.directory / "dedup.db"

    def call(self, *args, expected=0, use_db=True):
        out, err = StringIO(), StringIO()
        argv = ["--db", str(self.db), *args] if use_db else list(args)
        with redirect_stdout(out), redirect_stderr(err):
            code = main(argv)
        self.assertEqual(code, expected, err.getvalue())
        if expected == 0:
            return json.loads(out.getvalue())
        return json.loads(err.getvalue())

    def test_complete_normal_launch_and_readback(self):
        first = self.call("import", str(EXPORT))
        self.assertTrue(first["created"])
        self.assertEqual(first["positive_count"], 100)
        worksheet = self.call("diagnose", "dupe-q", "500", "700")
        self.assertEqual([p["gain"] for p in worksheet["points"]], ["11/20", "2/5"])
        declaration = self.call("issue", "dupe-q")
        setup = self.call("configure", "dupe-q", "east", "500", "1/3", "--expected", "0")
        self.assertEqual(setup["revision"], 1)
        approved = self.call("deploy", "dupe-q", "east", "turn-01")
        self.assertEqual(approved["certificate"], declaration["number"])
        self.assertEqual(approved["applied_threshold"], 500)
        self.assertEqual(self.call("receipt", "dupe-q", "east", "turn-01"), approved)
        self.assertEqual(self.call("certificate", "dupe-q")["certificate"]["number"], declaration["number"])

    def test_portable_receipt_history_reads_after_site_changes(self):
        self.call("import", str(EXPORT))
        self.call("issue", "dupe-q")
        self.call("configure", "dupe-q", "east", "500", "0", "--expected", "0")
        first = self.call("deploy", "dupe-q", "east", "eligible")
        self.call("configure", "dupe-q", "east", "700", "1", "--expected", "1")
        response = self.call("deploy", "dupe-q", "east", "new-minimum")
        self.assertFalse(response["admitted"])
        self.assertEqual(response["minimum_gain"], "1")
        self.assertEqual(response["profile_revision"], 2)
        self.assertEqual(self.call("receipt", "dupe-q", "east", "eligible"), first)
        history = self.call("history", "dupe-q", "east")
        self.assertEqual([p["threshold"] for p in history["changes"]], [500, 700])

    def test_empty_positive_evaluation_leaves_signing_slot_unused(self):
        raw = raw_export()
        for name in ("reference", "challenger"):
            for fragment in raw[name]["fragments"]:
                for bucket in fragment["bins"]:
                    bucket[2] = 0
        filename = self.directory / "empty.json"
        filename.write_text(json.dumps(raw), encoding="utf-8")
        self.call("import", str(filename))
        reading = self.call("diagnose", "dupe-q", "500")
        self.assertEqual(reading["points"][0]["status"], "empty_population")
        error = self.call("issue", "dupe-q", expected=2)
        self.assertIn("empty_population", error["error"])
        self.assertEqual(self.call("stats")["journal_activity"], {"evidence": 1})

    def test_journal_resumes_between_pages(self):
        self.call("import", str(EXPORT))
        self.call("issue", "dupe-q")
        self.call("configure", "dupe-q", "east", "500", "0", "--expected", "0")
        page = self.call("journal", "--limit", "1")
        self.assertTrue(page["more"])
        self.assertEqual(page["records"][0]["stream"], "evidence")
        remainder = self.call("journal", "--after", str(page["after"]))
        self.assertFalse(remainder["more"])
        self.assertEqual([r["stream"] for r in remainder["records"]], ["certificate", "site"])

    def test_rehearsals_run_without_creating_a_project_database(self):
        demo = self.call("demo", use_db=False)
        self.assertEqual(demo["priority"]["model"], "ranker-18")
        stats = self.call("bench", "--rounds", "2", "--fragments", "3", use_db=False)
        self.assertEqual(stats["operations"], 12)
        self.assertTrue(self.call("fuzz", "--seed", "2", "--cases", "3", use_db=False)["ok"])
        self.assertFalse(self.db.exists())
