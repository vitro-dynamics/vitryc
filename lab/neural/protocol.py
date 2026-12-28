"""Portable input protocol. No torch, model downloads or network needed for replay."""

from hashlib import sha256
import json
from pathlib import Path

from vitryc.adapters import _fields, _id, document
from lab.studies.localization import localize

SPLITS = ("discovery", "replication")
LABELS = "ABC"
DEFAULT = Path(__file__).with_name("payments.json")


def digest(data: object) -> str:
    return sha256(
        json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    ).hexdigest()


def read(path):
    with path.open("rb") as stream:
        raw = stream.read(8 * 1024**2 + 1)
    if len(raw) > 8 * 1024**2:
        raise ValueError("Input exceeds 8 MiB")
    return document(raw.decode("utf-8"))


def _validate_row(row, ids, seen):
    _fields(row, "id", "role", "expected", "pattern", "left", "right")
    key = _id(row["id"])
    if key in ids or "/" in key or len(key) > 128:
        raise ValueError("Invalid or duplicate pair id")
    ids.add(key)
    pattern = row["pattern"]
    if (
        not isinstance(pattern, list)
        or len(pattern) != 2
        or not all(v in tuple(LABELS) for v in [*pattern, row["expected"]])
    ):
        raise ValueError("Use two A/B/C predictions and an A/B/C reference")
    if pattern.count(row["expected"]) != {"control": 2, "target": 1}.get(_id(row["role"])):
        raise ValueError("Invalid role or expected pattern")
    for side in ("left", "right"):
        text = _id(row[side])
        if len(text) > 16384:
            raise ValueError("Prompt exceeds character limit")
        if text in seen:
            raise ValueError("Duplicate prompt across study")
        seen.add(text)


def validate(panel):
    _fields(panel, "contrast", *SPLITS)
    if len(_id(panel["contrast"])) > 512:
        raise ValueError("Use a short, non-sensitive contrast description")
    ids = set()
    seen = set()
    for split in SPLITS:
        rows = panel[split]
        if not isinstance(rows, list) or not 2 <= len(rows) <= 32:
            raise ValueError("Need 2–32 pairs per split")
        for row in rows:
            _validate_row(row, ids, seen)
        if {r["role"] for r in rows} != {"target", "control"}:
            raise ValueError("Require target and control pairs")
    return panel


def site(depth, bounds=None):
    lo, hi = 2 * depth // 5, 3 * depth // 5
    if bounds is not None:
        if (
            not isinstance(bounds, list)
            or len(bounds) != 2
            or any(type(i) is not int for i in bounds)
        ):
            raise ValueError("Specify two integer block indices")
        lo, end = bounds
        if not 0 <= lo <= end < depth:
            raise ValueError("Window is outside the model")
        hi = end + 1
    if hi <= lo:
        raise ValueError("Need a nonempty middle window")
    return f"blocks-{lo}-{hi - 1}", frozenset(range(lo, hi))


def variants(depth, bounds=None):
    name, window = site(depth, bounds)
    layers = frozenset(range(depth))
    return dict(
        native=None,
        identity=frozenset(),
        full=layers,
        **{name: window, "except-" + name: layers - window},
    )


def inputs(rows):
    for side in ("left", "right"):
        for row in rows:
            yield row["id"] + "/" + side, row[side]


def attempts(meta, rows, split, variant):
    for key, text in inputs(rows):
        yield dict(
            id=f"{split}/{variant}/{key}",
            case=key,
            variant=variant,
            split=split,
            repetition=1,
            model=meta["model"],
            revision=meta["revision"],
            max_new_tokens=1,
            prompt_sha256=digest(text),
        )


def predict(logits):
    if logits.count(max(logits)) != 1:
        raise ValueError("Tied top scores; no unique decision")
    return LABELS[max(range(3), key=logits.__getitem__)]


def paired(rows, scores, *, full_pass=False):
    labels = {k: list(map(predict, v)) for k, v in scores.items()}
    n = len(rows)
    if full_pass and scores["identity"] != scores["native"]:
        raise ValueError("Full-pass identity scores differ")
    if (
        labels["native"] != labels["identity"]
        or scores["full"] != scores["identity"][n:] + scores["identity"][:n]
    ):
        raise ValueError("Cached identity decision or full swap score mismatch")
    return [
        dict(
            id=r["id"],
            role=r["role"],
            expected=r["expected"],
            pattern=r["pattern"],
            decisions={k: [v[i], v[i + n]] for k, v in labels.items()},
        )
        for i, r in enumerate(rows)
    ]


def analyze(meta, panels):
    name, _ = site(meta["depth"], meta.get("window"))
    study = dict(
        format="vitryc-exchange-v1",
        model=meta["model"],
        revision=meta["revision"],
        contrast=meta["contrast"],
        sites=[name],
        **panels,
    )
    report = localize(study)
    finding = report["sites"][name]
    baseline = {}
    for split, rows in panels.items():
        targets = [r for r in rows if r["role"] == "target"]
        controls = [r for r in rows if r["role"] == "control"]
        baseline[split] = dict(
            native_correct=sum(r["decisions"]["native"].count(r["expected"]) for r in rows),
            native_total=len(rows) * 2,
            target_matches=sum(r["pattern"] == r["decisions"]["native"] for r in targets),
            targets=len(targets),
            controls_correct=sum(r["pattern"] == r["decisions"]["native"] for r in controls),
            controls=len(controls),
        )
    if any(b["target_matches"] != b["targets"] for b in baseline.values()):
        outcome = "baseline_pattern_incomplete"
    elif any(b["controls_correct"] != b["controls"] for b in baseline.values()):
        outcome = "baseline_controls_failed"
    else:
        outcome = finding["status"]
    return study, dict(outcome=outcome, baseline=baseline, localization=report)
