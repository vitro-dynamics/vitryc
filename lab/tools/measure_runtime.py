"""Host microbenchmark, not inference latency. Run python -B -m tools.measure_runtime."""

import json
from statistics import median
from time import perf_counter_ns

from vitryc import Observer, replay


def lookup(*, order):
    return {"order": order, "status": "ok"}


def bench(calls=32, iterations=101):
    attempts = [(str(i), {"order": f"order-{i}"}) for i in range(calls)]
    costs = {"direct": [], "observer": [], "export": [], "replay": []}
    for i in range(iterations + 5):
        for observed in (True, False) if i % 2 else (False, True):
            start = perf_counter_ns()
            if observed:
                ob = Observer("measure")
                results = [ob.invoke(k, "lookup", args, lookup) for k, args in attempts]
                state = ob.finish(b"final")
            else:
                baseline = [lookup(**args) for _, args in attempts]
            elapsed = perf_counter_ns() - start
            if i >= 5:
                costs["observer" if observed else "direct"].append(elapsed)
        start = perf_counter_ns()
        trace = ob.export()
        encoded = json.dumps(trace, separators=(",", ":")).encode()
        mid = perf_counter_ns()
        reconstructed = replay(json.loads(encoded), checkpoint=state["checkpoint"])
        end = perf_counter_ns()
        if reconstructed != state or results != baseline:
            raise AssertionError("Inconsistent observation")
        if i >= 5:
            costs["export"].append(mid - start)
            costs["replay"].append(end - mid)
    return dict(
        calls_per_run=calls,
        runs=iterations,
        trace_bytes=len(encoded),
        median_run_us={k: round(median(v) / 1000, 2) for k, v in costs.items()},
        median_added_us_per_call=round(
            median(a - b for a, b in zip(costs["observer"], costs["direct"])) / calls / 1000, 2
        ),
    )


if __name__ == "__main__":
    print(json.dumps(bench(), indent=2))
