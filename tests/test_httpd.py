from dedup_scope.httpd import HTTPInputError, dispatch
from tests.fixtures import JournalTestCase, raw_export


class TestRouteTests(JournalTestCase):
    def test_health_and_route_directory(self):
        self.assertEqual(dispatch(self.journal, "GET", "/healthz"), (200, {"status": "ok"}))
        code, catalog = dispatch(self.journal, "GET", "/routes")
        self.assertEqual(code, 200)
        self.assertIn("/issue", catalog["POST"])

    def test_business_routes_share_the_release_ledger(self):
        journal = self.journal
        self.assertEqual(dispatch(journal, "POST", "/evidence", raw_export())[0], 201)
        _, diagnostic = dispatch(journal, "GET", "/diagnosis?campaign=dupe-q&thresholds=500,501")
        self.assertEqual([p["status"] for p in diagnostic["points"]], ["exact", "unresolved"])
        self.assertEqual(dispatch(journal, "POST", "/issue", {"campaign": "dupe-q"})[0], 201)
        code, config = dispatch(journal, "POST", "/site", {
            "campaign": "dupe-q", "site": "web", "threshold": 500, "minimum_gain": "0", "expected_revision": 0,
        })
        self.assertEqual((code, config["revision"]), (200, 1))
        _, decision = dispatch(journal, "POST", "/deploy", {"campaign": "dupe-q", "site": "web", "request": "first"})
        self.assertEqual(decision["applied_threshold"], 500)
        code, stored = dispatch(journal, "GET", "/receipt?campaign=dupe-q&site=web&request=first")
        self.assertEqual((code, stored), (200, decision))

    def test_unknown_route_and_duplicate_query(self):
        self.assertEqual(dispatch(self.journal, "GET", "/elsewhere")[0], 404)
        with self.assertRaises(HTTPInputError):
            dispatch(self.journal, "GET", "/inspection?campaign=one&campaign=two")


    def test_issue_after_existing_publication_returns_same_serial(self):
        journal = self.journal
        dispatch(journal, "POST", "/evidence", raw_export())
        initial_code, initial = dispatch(journal, "POST", "/issue", {"campaign": "dupe-q"})
        retry_code, retry = dispatch(journal, "POST", "/issue", {"campaign": "dupe-q"})
        self.assertEqual((initial_code, retry_code), (201, 200))
        self.assertEqual(initial["number"], retry["number"])
        self.assertFalse(retry["created"])

    def test_journal_http_cursor_scans_one_page(self):
        journal = self.journal
        dispatch(journal, "POST", "/evidence", raw_export())
        dispatch(journal, "POST", "/issue", {"campaign": "dupe-q"})
        code, first = dispatch(journal, "GET", "/journal?limit=1")
        self.assertEqual(code, 200)
        self.assertEqual(first["records"][0]["stream"], "evidence")
        self.assertTrue(first["more"])
        code, next_page = dispatch(journal, "GET", f'/journal?after={first["after"]}&stream=certificate')
        self.assertEqual(code, 200)
        self.assertEqual(next_page["records"][0]["stream"], "certificate")
        self.assertFalse(next_page["more"])
