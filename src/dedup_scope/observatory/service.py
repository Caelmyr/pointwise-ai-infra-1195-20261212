"""Read independent release summaries and time producer inputs."""

from math import ceil
import random
from time import perf_counter
import tracemalloc

from ..cohort.service import read_evidence, summarize
from ..diagnostic.service import readiness, shared_edges
from ..journal.service import Journal
from ..publication.service import find_certificate, require_evidence
from ..rollout.service import require_site
from .contracts import Benchmark, Comparison, positive_option
from .rehearsal import rehearsal_inputs, synthesize


def inspection(journal: Journal, campaign: str, site: str | None = None) -> dict:
    with journal.transaction() as cursor:
        evidence = require_evidence(cursor, campaign)
        certificate = find_certificate(cursor, evidence)
        result = {
            "evidence": summarize(evidence),
            "diagnostic": readiness(evidence),
            "certificate": certificate.wire() if certificate is not None else None,
        }
        if site is not None:
            profile = require_site(cursor, campaign, site)
            result["site"] = profile.wire()
            if certificate is not None and certificate.is_range:
                result["at_published_threshold"] = certificate.covers(profile.threshold)
            else:
                result["at_published_threshold"] = (
                    certificate is not None and profile.threshold == certificate.threshold
                )
        return result


def benchmark(rounds: int, fragments: int) -> Benchmark:
    rounds = positive_option(rounds, "rounds", 1000)
    fragments = positive_option(fragments, "fragments", 1024)
    raw = synthesize(fragments)
    samples = []
    exact = 0
    tracing = tracemalloc.is_tracing()
    if not tracing:
        tracemalloc.start()
    try:
        start = perf_counter()
        for _ in range(rounds):
            tick = perf_counter()
            evidence = read_evidence(raw)
            report = shared_edges(evidence)
            samples.append(perf_counter() - tick)
            exact = sum(row["status"] == "exact" for row in report["readings"])
        elapsed = perf_counter() - start
        _, peak = tracemalloc.get_traced_memory()
    finally:
        if not tracing:
            tracemalloc.stop()
    samples.sort()
    operation_count = 2 * rounds * fragments
    percentile = samples[ceil(rounds * .95) - 1]
    return Benchmark(rounds, fragments, operation_count, operation_count / max(elapsed, 1e-9),
                     percentile * 1000, peak, exact)


def exercise(seed: int, cases: int) -> Comparison:
    cases = positive_option(cases, "cases", 10000)
    rng = random.Random(seed)
    mismatches = []
    for index, (raw, repacked) in enumerate(rehearsal_inputs(rng, cases)):
        reference = shared_edges(read_evidence(raw))
        variant = shared_edges(read_evidence(repacked))
        if reference != variant:
            mismatches.append({"case": index, "original": reference, "repacked": variant})
            if len(mismatches) == 3:
                break
    return Comparison(seed, cases, tuple(mismatches))


def run_demo(journal: Journal, raw: dict) -> dict:
    from ..publication.service import issue, put_evidence
    from ..rollout.service import configure, deploy, site_status

    summary = put_evidence(journal, raw)
    campaign, anchor = summary["campaign"], summary["anchor"]
    certificate = issue(journal, campaign)
    for site, requirement in (("standard", "0"), ("priority", "1/3")):
        if summary["created"]:
            configure(journal, campaign, site, anchor, requirement, 0)
        else:
            try:
                site_status(journal, campaign, site)
            except ValueError:
                configure(journal, campaign, site, anchor, requirement, 0)
    standard = deploy(journal, campaign, "standard", "demo-launch")
    priority = deploy(journal, campaign, "priority", "demo-launch")
    return {"certificate": certificate, "standard": standard, "priority": priority,
            "release": inspection(journal, campaign)}


def run_range_demo(journal: Journal, raw: dict) -> dict:
    """Wide strategy: one uniform [anchor, high] certificate at gain 0."""
    from ..publication.service import issue_range, put_evidence
    from ..rollout.service import configure, deploy

    summary = put_evidence(journal, raw)
    campaign = summary["campaign"]
    low, high = summary["threshold_limits"]
    certificate = issue_range(journal, campaign, low, high)
    configure(journal, campaign, "standard", low, "0", 0)
    configure(journal, campaign, "priority", low, "1/3", 0)
    standard_500 = deploy(journal, campaign, "standard", "range-standard-500")
    priority_500 = deploy(journal, campaign, "priority", "range-priority-500")
    # Standard site is allowed to retune anywhere inside the signed span.
    retune = min(700, high)
    configure(journal, campaign, "standard", retune, "0", 1)
    standard_retuned = deploy(journal, campaign, "standard", "range-standard-retuned")
    # The priority site's 1/3 requirement cannot be met by the uniform 0 promise.
    return {
        "strategy": "wide_range",
        "certificate": certificate,
        "standard_at_anchor": standard_500,
        "priority_at_anchor": priority_500,
        "standard_retuned": standard_retuned,
        "release": inspection(journal, campaign),
    }


def run_scope_demo(journal: Journal, raw: dict) -> dict:
    """Narrow strategy: strong anchor certificate, then a retune past its scope."""
    from ..publication.service import issue, put_evidence
    from ..rollout.service import configure, deploy, receipt

    summary = put_evidence(journal, raw)
    campaign, anchor = summary["campaign"], summary["anchor"]
    certificate = issue(journal, campaign)
    configure(journal, campaign, "standard", anchor, "0", 0)
    first = deploy(journal, campaign, "standard", "scope-launch-500")
    # Move the same site past the point certificate's single-threshold scope.
    configure(journal, campaign, "standard", 700, "0", 1)
    second = deploy(journal, campaign, "standard", "scope-launch-700")
    reopened = Journal(journal.path)
    historical = receipt(reopened, campaign, "standard", "scope-launch-500")
    return {
        "strategy": "narrow_anchor",
        "certificate": certificate,
        "launch_at_500": first,
        "request_at_700": second,
        "historical_500_receipt": historical,
        "release": inspection(reopened, campaign),
    }
