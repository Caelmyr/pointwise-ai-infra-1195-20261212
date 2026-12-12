"""HTTP control surface for the duplicate-queue release team."""

from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from urllib.parse import parse_qs, urlsplit

from .cohort.service import parse_document
from .diagnostic.service import read_points
from .interval.service import interval_report
from .journal.contracts import JournalConflict
from .journal.service import Journal, browse
from .observatory.service import inspection
from .publication.contracts import CampaignConflict, CannotIssue, MissingCampaign
from .publication.service import current_evidence, issue, issue_range, put_evidence
from .rollout.contracts import MissingReceipt, MissingSite
from .rollout.service import configure, deploy, receipt


_ROUTE_LIST = {
    "GET": [
        "/healthz", "/routes", "/inspection", "/diagnosis", "/interval",
        "/journal", "/receipt",
    ],
    "POST": ["/evidence", "/issue", "/issue-range", "/site", "/deploy"],
}
MAX_BODY = 8 * 1024 * 1024


class HTTPInputError(ValueError):
    pass


def named(mapping: dict, key: str) -> str:
    text = mapping.get(key)
    if not isinstance(text, str) or not text:
        raise HTTPInputError(f"{key} must be a nonempty string")
    return text


def singular(query: str) -> dict[str, str]:
    fields = parse_qs(query, keep_blank_values=True, max_num_fields=32)
    if any(len(values) != 1 for values in fields.values()):
        raise HTTPInputError("a scalar query parameter was supplied more than once")
    return {key: values[0] for key, values in fields.items()}


def dispatch(journal: Journal, method: str, target: str, data: dict | None = None) -> tuple[int, dict]:
    path = urlsplit(target)
    body = data or {}
    query = singular(path.query)
    if path.path not in _ROUTE_LIST.get(method, ()):
        return HTTPStatus.NOT_FOUND, {"error": "route_not_found"}
    if method == "GET":
        if path.path == "/healthz":
            return HTTPStatus.OK, {"status": "ok"}
        if path.path == "/routes":
            return HTTPStatus.OK, _ROUTE_LIST
        if path.path == "/journal":
            page = browse(journal, query.get("stream"), int(query.get("after", "0")), int(query.get("limit", "50")))
            return HTTPStatus.OK, page.public()
        campaign = named(query, "campaign")
        if path.path == "/inspection":
            return HTTPStatus.OK, inspection(journal, campaign, query.get("site"))
        if path.path == "/diagnosis":
            points = [int(chunk) for chunk in named(query, "thresholds").split(",")]
            return HTTPStatus.OK, read_points(current_evidence(journal, campaign), points)
        if path.path == "/interval":
            points = [int(chunk) for chunk in named(query, "thresholds").split(",")]
            return HTTPStatus.OK, interval_report(current_evidence(journal, campaign), points)
        return HTTPStatus.OK, receipt(journal, campaign, named(query, "site"), named(query, "request"))
    if path.path == "/evidence":
        result = put_evidence(journal, body)
        return HTTPStatus.CREATED if result["created"] else HTTPStatus.OK, result
    campaign = named(body, "campaign")
    if path.path == "/issue":
        result = issue(journal, campaign)
        return HTTPStatus.CREATED if result["created"] else HTTPStatus.OK, result
    if path.path == "/issue-range":
        result = issue_range(journal, campaign, int(named(body, "low")), int(named(body, "high")))
        return HTTPStatus.CREATED, result
    site = named(body, "site")
    if path.path == "/site":
        result = configure(journal, campaign, site, body.get("threshold"), named(body, "minimum_gain"),
                           body.get("expected_revision"))
        return HTTPStatus.OK, result
    return HTTPStatus.OK, deploy(journal, campaign, site, named(body, "request"))


class Handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        self.respond("GET")

    def do_POST(self) -> None:
        self.respond("POST")

    def read_document(self) -> dict:
        raw_length = self.headers.get("Content-Length", "0")
        length = int(raw_length)
        if not 1 <= length <= MAX_BODY:
            raise HTTPInputError("request body must be between 1 byte and 8 MiB")
        raw = self.rfile.read(length)
        if len(raw) != length:
            raise HTTPInputError("truncated request body")
        return parse_document(raw)

    def respond(self, method: str) -> None:
        try:
            document = self.read_document() if method == "POST" else None
            code, payload = dispatch(self.server.journal, method, self.path, document)
        except (MissingCampaign, MissingSite, MissingReceipt) as exc:
            code, payload = HTTPStatus.NOT_FOUND, {"error": str(exc)}
        except (CampaignConflict, CannotIssue, JournalConflict) as exc:
            code, payload = HTTPStatus.CONFLICT, {"error": str(exc)}
        except (ValueError, TypeError) as exc:
            code, payload = HTTPStatus.BAD_REQUEST, {"error": str(exc)}
        output = json.dumps(payload, ensure_ascii=False, allow_nan=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(output)))
        self.end_headers()
        self.wfile.write(output)


class ReleaseServer(ThreadingHTTPServer):
    def __init__(self, address: tuple[str, int], journal: Journal):
        self.journal = journal
        super().__init__(address, Handler)


def serve(journal: Journal, host: str, port: int) -> None:
    with ReleaseServer((host, port), journal) as server:
        server.serve_forever()
