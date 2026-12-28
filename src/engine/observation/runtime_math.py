"""Experiment 84: compare the online observer to an offline language over call IDs."""

from collections import Counter
from itertools import product

from vitryc.observation.runtime import Observer, replay

SYMBOLS = "ABab12!"


def _reference(seq):
    # Per-attempt language: absent, requested, succeeded or failed. Ignore
    # interleaving across different IDs. The only final marker must be last.
    if "!" in seq[:-1]:
        return None
    pending = []
    succeeded = failed = 0
    for key, success, failure in (("A", "a", "1"), ("B", "b", "2")):
        path = "".join(s for s in seq if s in (key, success, failure))
        if not path:
            continue
        if path == key:
            pending.append(key)
        elif path == key + success:
            succeeded += 1
        elif path == key + failure:
            failed += 1
        else:
            return None
    return (len(pending) + failed + succeeded, pending, succeeded, failed, seq.endswith("!"))


def _step(observer, s):
    if s == "!":
        return observer.finish(b"final")
    if s in "AB":
        return observer.call(s, "read", {"which": s})
    return observer.result({"1": "A", "2": "B"}.get(s, s.upper()), "read", {}, ok=s in "ab")


def run():
    counts = Counter()
    for size in range(6):
        for symbols in product(SYMBOLS, repeat=size):
            seq = "".join(symbols)
            expected = _reference(seq)
            ob = Observer("model")
            try:
                for s in seq:
                    _step(ob, s)
            except ValueError:
                if expected is not None:
                    raise AssertionError(("wrong rejection", seq))
                counts["rejected"] += 1
                continue
            current = ob.state()
            actual = tuple(current[k] for k in ("calls", "pending", "succeeded", "failed")) + (
                current["response_sha256"] is not None,
            )
            if actual != expected or current != replay(ob.export()):
                raise AssertionError(("prefix mismatch", seq, actual, expected))
            if (
                current["calls"]
                != len(current["pending"]) + current["succeeded"] + current["failed"]
            ):
                raise AssertionError(("conservation failure", seq))
            counts["valid_prefixes"] += 1
            counts["pending_at_close"] += bool(actual[-1] and actual[1])
    # The incorrect baseline accepts when result count <= call count.
    weak = sum(
        _reference("".join(seq)) is None
        and "!" not in seq[:-1]
        and sum(s in "ab12" for s in seq) <= sum(s in "AB" for s in seq)
        for n in range(6)
        for seq in product(SYMBOLS, repeat=n)
    )
    return dict(
        experiment=84,
        scope="All words of length 0–5 over two attempts, success, failure and final response",
        checked=counts["valid_prefixes"] + counts["rejected"],
        **counts,
        wrong_accepts_by_count_only=weak,
        example="Ab has one call and one result, but B was never requested.",
        disagreements=0,
    )
