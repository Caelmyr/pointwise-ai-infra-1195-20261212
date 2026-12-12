from dedup_scope.httpd import dispatch
from tests.fixtures import JournalTestCase, raw_export


class TestIntervalRouteTests(JournalTestCase):
    def test_interval_route_reports_conservative_floor(self):
        dispatch(self.journal, "POST", "/evidence", raw_export())
        code, report = dispatch(self.journal, "GET", "/interval?campaign=dupe-q&thresholds=500,501,701")
        self.assertEqual(code, 200)
        points = {row["threshold"]: row for row in report["points"]}
        self.assertEqual(points[500]["gain"], "11/20")
        self.assertEqual(points[501]["gain_min"], "1/20")
        self.assertEqual(points[701]["gain_min"], "0")

    def test_issue_range_route_then_scope_gated_deploy(self):
        journal = self.journal
        dispatch(journal, "POST", "/evidence", raw_export())
        code, certificate = dispatch(
            journal, "POST", "/issue-range",
            {"campaign": "dupe-q", "low": "500", "high": "800"},
        )
        self.assertEqual(code, 201)
        self.assertEqual(certificate["scope"], [500, 800])
        dispatch(journal, "POST", "/site", {
            "campaign": "dupe-q", "site": "web", "threshold": 700,
            "minimum_gain": "0", "expected_revision": 0,
        })
        _, decision = dispatch(journal, "POST", "/deploy",
                               {"campaign": "dupe-q", "site": "web", "request": "r1"})
        self.assertTrue(decision["admitted"])
        self.assertEqual(decision["applied_threshold"], 700)
        # Priority requirement cannot be met by the uniform zero promise.
        dispatch(journal, "POST", "/site", {
            "campaign": "dupe-q", "site": "vip", "threshold": 500,
            "minimum_gain": "1/3", "expected_revision": 0,
        })
        _, blocked = dispatch(journal, "POST", "/deploy",
                              {"campaign": "dupe-q", "site": "vip", "request": "r2"})
        self.assertFalse(blocked["admitted"])
        self.assertEqual(blocked["reason"], "below_minimum_gain")

    def test_new_routes_are_listed(self):
        _, catalog = dispatch(self.journal, "GET", "/routes")
        self.assertIn("/interval", catalog["GET"])
        self.assertIn("/issue-range", catalog["POST"])
