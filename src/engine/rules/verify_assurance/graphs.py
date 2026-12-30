"""Four-node gate check. The reference only reads plain fixture values, never SDK results."""

from collections import Counter, defaultdict
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from vitryc import Vitryc

NODES = "ABCD"
ROOT = "D"
CONTRACT = "review-v1"


def graphs():
    # Choose each node's nonempty set of consumers. This guarantees connectivity to D.
    for masks in product(range(1, 8), range(1, 4), range(1, 2)):
        edges = {key: [] for key in NODES}
        for i, mask in enumerate(masks):
            for bit, consumer in enumerate(NODES[i + 1 :]):
                if mask & (1 << bit):
                    edges[consumer].append(NODES[i])
        yield edges


def definition(edges):
    return {
        "description": "Each linked review must pass",
        "target": ROOT,
        "policies": {
            "review": {"known": {"limit": 8}, "rules": [["In range", "le", "value", "limit"]]}
        },
        "requirements": {
            key: dict(agent="issuer-" + key, policy="review", requires=parents)
            for key, parents in edges.items()
        },
    }


def row(edges, key, value, when=None, seen=None):
    tick = when if when is not None else NODES.index(key) + 1
    return dict(
        id=key,
        agent="issuer-" + key,
        policy="review",
        requires=edges[key],
        at=tick,
        seen=tick if seen is None else seen,
        facts={} if value is None else {"value": value},
    )


def cases(edges):
    # Put calibration points first so a broken implementation fails quickly.
    for values in product((8, None, "absent", 9), repeat=4):
        events = [row(edges, key, v) for key, v in zip(NODES, values) if v != "absent"]
        yield "states", events, 4, 4
        for i, event in enumerate(events):

            def change(**updates):
                return [*events[:i], dict(event, **updates), *events[i + 1 :]]

            yield "wrong_source", change(agent="other"), 4, 4
            for parent in event["requires"]:
                rest = [p for p in event["requires"] if p != parent]
                yield "missing_edge", change(requires=rest), 4, 4
                yield "context_only", change(requires=rest, links=[parent]), 4, 4
    for key, values in product(NODES, ((8, 9), (9, 8), (None, 8))):
        rows = [row(edges, node, 8) for node in NODES if node != key]
        rows.extend(row(edges, key, v, seen=tick) for v, tick in zip(values, (5, 7)))
        for at, known in product((3, 4), (4, 5, 6, 7)):
            yield "correction", rows, at, known
            yield "reverse", rows[::-1], at, known
    for key in "ABC":
        rows = [row(edges, node, 8, when=6 if node == key else None) for node in NODES]
        for at, known in product((4, 6), (5, 6)):
            yield "late_parent", rows, at, known


def reference(edges, events, at, known):
    # Every vertex belongs to the declared root closure by construction. Time filtering
    # precedes identity and edge checks. Use a relational max for each required ID.
    visible = {}
    for key in NODES:
        versions = [e for e in events if e["id"] == key and e["at"] <= at and e["seen"] <= known]
        if versions:
            visible[key] = max(versions, key=lambda e: e["seen"])
    complete = len(visible) == 4
    for key, event in visible.items():
        wanted = set(edges[key])
        observed = set(event["requires"])
        if (
            event["agent"] != "issuer-" + key
            or observed - wanted
            or wanted.intersection(event.get("links", ()))
        ):
            return "unknown"
        complete &= observed == wanted and "value" in event["facts"]
    # Topological fold: a failed prerequisite matters only along a path of actual
    # links. No propagation through a missing intermediate node or mere context.
    blocked = set()
    for key in NODES:
        if key not in visible:
            continue
        e = visible[key]
        if e["facts"].get("value") == 9:
            blocked.add(key)
        for parent in e["requires"]:
            if parent in blocked or (parent in visible and visible[parent]["at"] > e["at"]):
                blocked.add(key)
    if ROOT in blocked:
        return "violation"
    return "clear" if complete else "unknown"


def check():
    families = defaultdict(Counter)
    shapes = defaultdict(Counter)
    saved = 0
    for number, edges in enumerate(graphs()):
        spec = definition(edges)
        encoded = json.dumps(["contract-v1", CONTRACT, spec], separators=(",", ":"), sort_keys=True)
        pin = sha256(encoded.encode()).hexdigest()
        shape = "shared" if sum(map(len, edges.values())) > 3 else "tree"
        with TemporaryDirectory() as folder:
            Path(folder, "contracts.json").write_text(
                json.dumps({CONTRACT: spec}), encoding="utf-8"
            )
            client = Vitryc(folder)
            replayed = set()
            for family, events, at, known in cases(edges):
                name = f"g{number}-{family}-{at}-{known}"
                trace = dict(run=name, model="fixture", events=events)
                want = reference(edges, events, at, known)
                got = client.gate(trace, contract=CONTRACT, pin=pin, run=name, at=at, known=known)
                if got["status"] != want or got["passed"] is not (want == "clear"):
                    return dict(
                        mismatch=dict(
                            edges=edges,
                            trace=trace,
                            at=at,
                            known=known,
                            expected=want,
                            actual=got["status"],
                            passed=got["passed"],
                        )
                    )
                families[family][want] += 1
                shapes[shape][want] += 1
                # Persist one actual two-version example for each outcome per graph.
                if family == "correction" and want not in replayed:
                    client.ingest(trace, contract=CONTRACT, expected_version=0)
                    view = Vitryc(folder).replay(name, version=1, at=at, known=known)
                    if view["status"] != want:
                        raise AssertionError((trace, want, view))
                    replayed.add(want)
                    saved += 1
    total = sum(families.values(), Counter())
    if len(list(graphs())) != 21 or saved != 63 or set(total) != {"clear", "unknown", "violation"}:
        raise AssertionError("Incomplete graph suite")
    return dict(
        graphs=21,
        cases=sum(total.values()),
        outcomes=total,
        by_family=dict(families),
        by_shape=dict(shapes),
        stored_replays=saved,
        disagreements=0,
    )
