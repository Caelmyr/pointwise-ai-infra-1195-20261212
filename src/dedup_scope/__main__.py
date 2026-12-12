"""CLI for importing checked examples and issuing rollout records."""

import argparse
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from .cohort.service import load_document
from .diagnostic.service import read_points, shared_edges, window_overview
from .httpd import serve
from .journal.contracts import JournalError
from .journal.service import Journal, browse, stream_sizes
from .observatory.service import benchmark, exercise, inspection, run_demo
from .publication.service import audit_release, current_evidence, issue, issued, put_evidence
from .rollout.service import configuration_history, configure, deploy, receipt, site_status


DEFAULT_FIXTURE = Path(__file__).resolve().parents[2] / "data" / "dupe-q.json"


def staged_commands(subcommands) -> None:
    intake = subcommands.add_parser("import", help="bring a paired histogram export into the ledger")
    intake.add_argument("export", type=Path)
    diagnose = subcommands.add_parser("diagnose", help="look up one or more integer thresholds")
    diagnose.add_argument("campaign")
    diagnose.add_argument("thresholds", type=int, nargs="+")
    for name in ("shared", "issue", "certificate", "audit"):
        subcommands.add_parser(name).add_argument("campaign")
    window = subcommands.add_parser("window", help="show the published edges in a range")
    window.add_argument("campaign")
    window.add_argument("lower", type=int)
    window.add_argument("upper", type=int)
    inspect = subcommands.add_parser("inspect", help="inspect evidence, publication and optional site")
    inspect.add_argument("campaign")
    inspect.add_argument("--site")


def site_commands(subcommands) -> None:
    tune = subcommands.add_parser("configure", help="set a site's threshold and minimum recall gain")
    tune.add_argument("campaign")
    tune.add_argument("site")
    tune.add_argument("threshold", type=int)
    tune.add_argument("minimum_gain")
    tune.add_argument("--expected", type=int, required=True)
    for action in ("deploy", "receipt"):
        command = subcommands.add_parser(action)
        command.add_argument("campaign")
        command.add_argument("site")
        command.add_argument("request")
    site = subcommands.add_parser("site")
    site.add_argument("campaign")
    site.add_argument("site")
    site.add_argument("--revision", type=int)
    history = subcommands.add_parser("history")
    history.add_argument("campaign")
    history.add_argument("site")
    history.add_argument("--limit", type=int, default=10)


def options(argv: list[str] | None = None):
    parser = argparse.ArgumentParser(prog="dedup-scope", description=__doc__)
    parser.add_argument("--db", type=Path, default=None, help="release ledger (default rollout.db)")
    subcommands = parser.add_subparsers(dest="command", required=True)
    staged_commands(subcommands)
    site_commands(subcommands)
    journal = subcommands.add_parser("journal", help="page through persisted audit events")
    journal.add_argument("--after", type=int, default=0)
    journal.add_argument("--limit", type=int, default=50)
    journal.add_argument("--stream")
    subcommands.add_parser("stats")
    demo = subcommands.add_parser("demo", help="show a normal evidence-to-rollout workflow")
    demo.add_argument("--fixture", type=Path, default=DEFAULT_FIXTURE)
    bench = subcommands.add_parser("bench", help="measure the histogram processing path")
    bench.add_argument("--rounds", type=int, default=25)
    bench.add_argument("--fragments", type=int, default=32)
    fuzz = subcommands.add_parser("fuzz", help="compare producer shard order and packings")
    fuzz.add_argument("--seed", type=int, default=43)
    fuzz.add_argument("--cases", type=int, default=75)
    listen = subcommands.add_parser("serve", help="serve the release control API")
    listen.add_argument("--host", default="127.0.0.1")
    listen.add_argument("--port", type=int, default=8080)
    return parser.parse_args(argv)


def run(args, journal: Journal):
    operation = args.command
    if operation == "import":
        return put_evidence(journal, load_document(args.export))
    if operation == "journal":
        return browse(journal, args.stream, args.after, args.limit).public()
    if operation == "stats":
        return {"journal_activity": stream_sizes(journal)}
    if operation == "serve":
        serve(journal, args.host, args.port)
        return None
    campaign = args.campaign
    if operation == "issue":
        return issue(journal, campaign)
    if operation == "certificate":
        return issued(journal, campaign)
    if operation == "audit":
        return audit_release(journal, campaign)
    if operation == "inspect":
        return inspection(journal, campaign, args.site)
    if operation == "diagnose":
        return read_points(current_evidence(journal, campaign), args.thresholds)
    if operation == "shared":
        return shared_edges(current_evidence(journal, campaign))
    if operation == "window":
        return window_overview(current_evidence(journal, campaign), args.lower, args.upper)
    if operation == "configure":
        return configure(journal, campaign, args.site, args.threshold, args.minimum_gain, args.expected)
    if operation == "deploy":
        return deploy(journal, campaign, args.site, args.request)
    if operation == "receipt":
        return receipt(journal, campaign, args.site, args.request)
    if operation == "history":
        return configuration_history(journal, campaign, args.site, args.limit)
    return site_status(journal, campaign, args.site, args.revision)


def main(argv: list[str] | None = None) -> int:
    args = options(argv)
    try:
        if args.command == "demo":
            raw = load_document(args.fixture)
            if args.db is None:
                with TemporaryDirectory() as temporary:
                    data = run_demo(Journal(Path(temporary) / "release.sqlite"), raw)
            else:
                data = run_demo(Journal(args.db), raw)
        elif args.command == "bench":
            data = benchmark(args.rounds, args.fragments).wire()
        elif args.command == "fuzz":
            data = exercise(args.seed, args.cases).wire()
        else:
            data = run(args, Journal(args.db or "rollout.db"))
    except (ValueError, JournalError, OSError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2
    if data is not None:
        print(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False))
    return 1 if args.command == "fuzz" and not data["ok"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
