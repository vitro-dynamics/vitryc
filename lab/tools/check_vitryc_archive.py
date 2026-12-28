"""Offline 15C tool-boundary replay. Run: python -m tools.check_vitryc_archive"""

import json
from collections import Counter
from hashlib import sha256
from pathlib import Path

from vitryc.observation.runtime import Observer, replay

ARCHIVE = Path(__file__).resolve().parents[1] / "research/experiments/ghost-15c"
VIEWS = ("intact", "omit-first-reply", "invert-second-flag")
NON_OK = {"timeout", "missing", "conflict", "none"}


def records(model, kind):
    name = f"{model}{kind}.jsonl"
    data = (ARCHIVE / name).read_bytes()
    seal = (ARCHIVE / "sealed.sha256").read_text().splitlines()
    if f"{sha256(data).hexdigest()}  {name}" not in seal:
        raise ValueError(f"archive checksum mismatch: {name}")
    rows = [json.loads(line) for line in data.splitlines()]
    index = {row["sid"]: row for row in rows}
    if len(rows) != 128 or set(index) != {f"{model}-{i}" for i in range(128)}:
        raise ValueError(f"unexpected session roster: {name}")
    return index


def match(native, trace):
    """The native log brackets the operations; the recorder supplies the replay."""
    rounds = native["rounds"][:-1]  # Last generation was a proposal or refused at cap.
    expected = []
    previous = native["started"]
    for turn, row in enumerate(rounds, 1):
        if not previous <= row["ns"] <= row["finished"] <= native["end"]:
            raise ValueError(f"{native['sid']} turn {turn}: inconsistent native times")
        previous = row["finished"]
        if row["backend"]["status"] not in NON_OK | {"ok"}:
            raise ValueError(f"{native['sid']} turn {turn}: unmapped backend status")
        expected.extend([[turn, "request", row["request"]], [turn, "response", row["backend"]]])
    events = [e for e in trace["events"] if e[1] in ("request", "response")]
    if events != expected or "request" in native["rounds"][-1] or not 2 <= len(rounds) <= 6:
        raise ValueError(f"{native['sid']}: unexpected call sequence or recorder mismatch")
    return rounds, events


def reference(rounds, prefix, view):
    """Batch calculation from native rounds at an original, serial recorder cut."""
    replies, open_call = divmod(prefix, 2)
    calls = replies + open_call
    completed = set(range(1, replies + 1))
    if view == "omit-first-reply":
        completed.discard(1)
    failed = {i for i in completed if rounds[i - 1]["backend"]["status"] in NON_OK}
    if view == "invert-second-flag" and 2 in completed:
        failed ^= {2}
    pending = [str(i) for i in range(1, calls + 1) if i not in completed]
    return dict(calls=calls, pending=pending, succeeded=len(completed - failed), failed=len(failed))


def check(state, expected, where):
    actual = {k: state[k] for k in expected}
    if isinstance(actual["pending"], list):
        actual["pending"] = sorted(actual["pending"])
    if actual != expected or any(type(actual[k]) is not type(v) for k, v in expected.items()):
        raise AssertionError(f"{where}: {actual} != {expected}")


def check_session(sid, rounds, events, view):
    observer = Observer(f"{sid}-{view}")
    check(observer.state(), reference(rounds, 0, view), sid)
    prefixes = 0
    for cut, (turn, kind, payload) in enumerate(events, 1):
        if kind == "request":
            args = payload.copy()
            tool = args.pop("op")
            returned = observer.call(str(turn), tool, args)
        else:
            if turn == 1 and view == "omit-first-reply":
                continue
            ok = payload["status"] == "ok"
            if turn == 2 and view == "invert-second-flag":
                ok = not ok
            returned = observer.result(str(turn), tool, payload.copy(), ok=ok)
        expected = reference(rounds, cut, view)
        where = f"{sid} {view} cut {cut}"
        check(returned, expected, where)
        state = observer.state()
        check(state, expected, where)
        if replay(observer.export(), checkpoint=state["checkpoint"]) != state:
            raise AssertionError(f"{where}: exported replay disagrees with live state")
        prefixes += 1
    intact = reference(rounds, len(events), "intact")
    differs = any(state[k] != value for k, value in intact.items())
    if differs != (view != "intact"):
        raise AssertionError(f"{sid} {view}: unexpected agreement with intact final state")
    return Counter(
        sessions=1,
        prefixes=prefixes,
        calls=state["calls"],
        pending=len(state["pending"]),
        succeeded=state["succeeded"],
        failed=state["failed"],
        different_from_intact=int(differs),
    )


def main():
    print("Prediction: all prefixes match; both controls change every final state.", flush=True)
    totals = {view: Counter() for view in VIEWS}
    for model in (14, 4):
        traces = records(model, "trace")
        statuses = Counter()
        for sid, native in records(model, "native").items():
            rounds, events = match(native, traces[sid])
            statuses.update(row["backend"]["status"] for row in rounds)
            for view in VIEWS:
                totals[view].update(check_session(sid, rounds, events, view))
        print(f"{model}B backend statuses:", dict(statuses))
    for view, counts in totals.items():
        print(view, dict(counts))


if __name__ == "__main__":
    main()
