"""Independent finite truth table for the cold-chain release contract and its two clocks."""

from collections import Counter
from itertools import product
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from vitryc import Vitryc

ID = "cold-chain-v1"
RUN = "shipment-17"
PIN = "93390a403b269d5692e6730dc7808d49ee08c6c3a137840eb44421868fb2524b"
READINGS = ("absent", None, 7, 8, 9)


def expected(first, correction, when, release, edge, identity, at, known):
    # Closed form for this fixture only. No graph, history selection or SDK policy calls.
    if at < 20 or known < 20 or release == "absent" or not identity:
        return "unknown"
    if edge in ("context", "extra"):
        return "unknown"
    if release == "held":
        return "violation"
    if edge != "requires" or when > at or known < 25:
        return "unknown"
    temperature = correction if known >= 30 and correction != "absent" else first
    if temperature == "absent":
        return "unknown"
    if when > 20 or temperature == 9:
        return "violation"
    if temperature is None or release is None:
        return "unknown"
    return "clear"


def fixture(first, correction, when, release, edge, identity):
    events = []
    if release != "absent":
        events.append(
            dict(
                id="release",
                agent="Warehouse" if identity else "Other",
                policy="disposition",
                at=20,
                seen=20,
                facts={} if release is None else {"state": release},
                requires={"requires": ["inspection"], "extra": ["inspection", "other"]}.get(
                    edge, []
                ),
                links=["inspection"] if edge == "context" else [],
            )
        )
    for seen, value in ((25, first), (30, correction)):
        if value != "absent":
            events.append(
                dict(
                    id="inspection",
                    agent="Logger",
                    policy="temperature",
                    at=when,
                    seen=seen,
                    facts={} if value is None else {"peak_c": value},
                )
            )
    return dict(run=RUN, model="synthetic-warehouse", events=events)


def check():
    counts = Counter()
    release_cases = [
        ("absent", None, True),
        *product(
            (None, "released", "held"), ("requires", "missing", "context", "extra"), (True, False)
        ),
    ]
    with TemporaryDirectory() as tmp:
        client = Vitryc.init(Path(tmp) / "project", use_case="cold-chain")
        for first, correction, when, decision in product(
            READINGS, READINGS, (10, 21), release_cases
        ):
            params = (first, correction, when, *decision)
            trace = fixture(*params)
            for at, known in product((19, 20, 21), (19, 20, 25, 30)):
                want = expected(*params, at, known)
                for events in (trace["events"], trace["events"][::-1]):
                    result = client.gate(
                        dict(trace, events=events),
                        contract=ID,
                        pin=PIN,
                        run=RUN,
                        at=at,
                        known=known,
                    )
                    if result["status"] != want or result["passed"] != (want == "clear"):
                        raise AssertionError((params, at, known, want, result))
                counts[want] += 1
    return dict(
        cases=sum(counts.values()),
        sdk_checks=2 * sum(counts.values()),
        outcomes=dict(counts),
        disagreements=0,
    )


if __name__ == "__main__":
    print(json.dumps(check(), indent=2))
