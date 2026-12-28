"""Offline replay of static dossier prerequisites on the Study 125 release panel."""

import argparse
import hashlib
import json
from collections import Counter
from graphlib import TopologicalSorter
from pathlib import Path
from typing import Any, Iterator

from vitryc import review

DIRECTORY = Path(__file__).resolve().parents[2] / "reports" / "planning-125"
DIGEST = "11b8b8a84d976412baa423099ff0c9932cbc5063518bbf89fbb82cfabfdf9aa5"
Graph = dict[str, set[str]]
IDs = frozenset[str]
Frontier = tuple[str, ...]


def _advance(left: dict[str, int], batch: Frontier, children: Graph) -> dict[str, int]:
    after = left.copy()
    for job in batch:
        del after[job]
        for child in children[job]:
            after[child] -= 1
    return after


def _batches(ready: Frontier, policy: str) -> list[Frontier]:
    if policy == "all":
        return [(j,) for j in ready]
    if policy == "wave":
        return [ready]
    return [ready[:1] if policy == "first" else ready[-1:]]


def snapshots(graph: Graph) -> dict[IDs, Frontier]:
    """Kahn traversal in the opposite representation to the SDK: release outgoing arcs."""
    children: Graph = {job: set() for job in graph}
    counts = {job: len(deps) for job, deps in graph.items()}
    for job, deps in graph.items():
        for parent in deps:
            children[parent].add(job)
    states: dict[IDs, Frontier] = {}

    def walk(left: dict[str, int], policy: str) -> None:
        done = frozenset(graph.keys() - left.keys())
        if done in states and policy == "all":
            return
        ready = tuple(sorted(job for job, n in left.items() if n == 0))
        if left and not ready:
            raise ValueError("unfinishable graph")
        states[done] = ready
        if not ready:
            return
        for batch in _batches(ready, policy):
            walk(_advance(left, batch, children), policy)

    for policy in ("all",) if len(graph) <= 10 else ("first", "last", "wave"):
        walk(counts, policy)
    return states


def incumbent(graph: Graph, done: IDs) -> Frontier:
    """Drain only observed completions. get_ready() does not reissue pending jobs."""
    sorter = TopologicalSorter(graph)
    sorter.prepare()
    pending: set[str] = set()
    while True:
        pending.update(sorter.get_ready())
        finished = pending & done
        if not finished:
            return tuple(sorted(pending))
        sorter.done(*finished)
        pending -= finished


def generations(graph: Graph) -> Iterator[IDs]:
    sorter = TopologicalSorter(graph)
    sorter.prepare()
    while sorter.is_active():
        wave = sorter.get_ready()
        yield frozenset(wave)
        sorter.done(*wave)


def corruptions(graph: Graph) -> Iterator[tuple[str, Graph, IDs]]:
    # '?' is outside the projection grammar; no mutation of the frozen source.
    first = min(graph)
    yield "missing predecessor", {**graph, first: {"?"}}, frozenset()
    yield "unknown completion", graph, frozenset({"?"})
    yield "self loop", {**graph, first: {first}}, frozenset()
    for job in sorted(graph):
        if graph[job]:
            parent = min(graph[job])
            yield "impossible completion", graph, frozenset({job})
            yield "reverse edge", {**graph, parent: graph[parent] | {job}}, frozenset()
            break


def _check_rejections(graph: Graph, stats: Counter[str], failures: list[dict[str, Any]]) -> None:
    for reason, invalid, completed in corruptions(graph):
        stats["corruptions"] += 1
        try:
            actual = review.ready_steps(invalid, completed=completed)
        except ValueError:
            continue
        stats["accepted_corruptions"] += 1
        failures.append(dict(corruption=reason, actual=actual))


def score(graph: Graph) -> dict[str, Any]:
    waves = list(generations(graph))
    edges = sum(map(len, graph.values()))
    stats = Counter(
        jobs=len(graph),
        edges=edges,
        edge_files=int(edges > 0),
        exhaustive_files=int(len(graph) <= 10),
    )
    failures: list[dict[str, Any]] = []
    first_delay: dict[str, Any] = {}
    for done, expected in snapshots(graph).items():
        stats["states"] += 1
        if edges:
            stats["edge_states"] += 1
            if done and expected:
                stats["partial_edge_states"] += 1
        barrier = next((wave - done for wave in waves if wave - done), frozenset())
        results = {"graphlib": incumbent(graph, done), "batch": tuple(sorted(barrier))}
        try:
            results["sdk"] = review.ready_steps(graph, completed=done)
        except ValueError as error:
            stats["sdk_errors"] += 1
            failures.append(
                dict(method="sdk", done=sorted(done), expected=expected, error=str(error))
            )
        for method, result in results.items():
            if result == expected:
                continue
            stats[method + "_errors"] += 1
            extra = sorted(set(result).difference(expected))
            missing = sorted(set(expected).difference(result))
            stats[method + "_extra"] += len(extra)
            stats[method + "_missing"] += len(missing)
            detail = dict(method=method, done=sorted(done), expected=expected, actual=result)
            if method == "batch" and missing and not extra:
                if not first_delay:
                    first_delay = detail
            else:
                failures.append(detail)
    _check_rejections(graph, stats, failures)
    stats["delay_files"] = int(bool(first_delay))
    return {"counts": dict(stats), "first_delay": first_delay, "failures": failures}


def gates(c: Counter[str]) -> dict[str, bool]:
    return {
        "all_listings_and_sources": c["repos"] == 12 and not c["missing_sources"],
        "coverage": c["files"] * 10 >= c["in_budget"] * 9,
        "edge_coverage": c["edge_files"] >= 20 and c["edge_repos"] >= 6,
        "partial_states": c["partial_edge_states"] >= 100,
        "batch_contrast": c["batch_errors"] >= 10
        and c["delay_repos"] >= 3
        and not c["batch_extra"],
        "exact": not c["sdk_errors"] and not c["graphlib_errors"],
        "rejections": not c["accepted_corruptions"],
    }


def replay() -> dict[str, Any]:
    data = (DIRECTORY / "workflows.json").read_bytes()
    if hashlib.sha256(data).hexdigest() != DIGEST:
        raise ValueError("Study 125 fixture changed")
    total: Counter[str] = Counter()
    repos: dict[str, Any] = {}
    for source in json.loads(data):
        repo = source["listing"].split("/repos/")[1].split("/contents")[0]
        rows: dict[str, Any] = {}
        counts: Counter[str] = Counter()
        for name, file in source["files"].items():
            counts["listed"] += 1
            if file.get("excluded") in ("file cap", "size cap"):
                continue
            counts["in_budget"] += 1
            if "jobs" not in file:
                counts["excluded"] += 1
                if not file.get("excluded") or not file.get("blob"):
                    counts["missing_sources"] += 1
                continue
            counts["files"] += 1
            row = score({key: set(deps) for key, deps in file["jobs"].items()})
            rows[name] = row
            counts.update(row["counts"])
        repos[repo] = {"counts": dict(counts), "workflows": rows}
        total.update(counts)
        total["edge_repos"] += int(counts["edge_files"] > 0)
        total["delay_repos"] += int(counts["batch_errors"] > 0)
    total["repos"] = len(repos)
    for key in (
        "sdk_errors",
        "graphlib_errors",
        "accepted_corruptions",
        "batch_extra",
        "missing_sources",
    ):
        total[key] += 0
    return {"sha256": DIGEST, "counts": dict(total), "gates": gates(total), "repositories": repos}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--record", action="store_true", help="create the initial report once")
    options = parser.parse_args()
    result = replay()
    path = DIRECTORY / "summary.json"
    rendered = json.dumps(result, indent=2, sort_keys=True) + "\n"
    if options.record:
        with path.open("x") as out:
            out.write(rendered)
    elif path.read_text() != rendered:
        raise SystemExit("replay differs from saved Study 125 report")
    print(result["counts"], result["gates"], sep="\n")
    if not all(result["gates"].values()):
        raise SystemExit("Study 125 gate failed")


if __name__ == "__main__":
    main()
