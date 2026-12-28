"""Reconstruct studies locally from the ordered attempt log, without any ML libraries."""

from datetime import datetime
from hashlib import sha256
import json
from math import isfinite

from vitryc.adapters import _fields, _id, document
from lab.studies.localization_report import html
from .protocol import SPLITS, analyze, attempts, digest, paired, read, variants


def _event(events, previous):
    event = next(events, None)
    if not isinstance(event, dict) or not isinstance(event.get("time"), str):
        raise ValueError("Missing or malformed event")
    timestamp = datetime.fromisoformat(event["time"])
    if timestamp.tzinfo is None or (previous and timestamp < previous):
        raise ValueError("Missing timezone or out-of-order event time")
    return event, timestamp


def _number(value):
    return type(value) in (float, int) and abs(value) <= 1e100 and isfinite(value)


def _batch(events, specs):
    timestamp = None
    for expected in specs:
        start, timestamp = _event(events, timestamp)
        if digest(start) != digest(dict(kind="start", time=start["time"], **expected)):
            raise ValueError("Absent or changed start record")
    scores = []
    seconds = None
    tokens = 0
    for spec in specs:
        item, timestamp = _event(events, timestamp)
        _fields(item, "kind", "id", "time", "logits", "batch_seconds", "input_tokens")
        if item["kind"] != "finish" or item["id"] != spec["id"]:
            raise ValueError("Absent, failed or mismatched outcome")
        elapsed = item["batch_seconds"]
        if not _number(elapsed) or elapsed < 0 or seconds not in (None, elapsed):
            raise ValueError("Invalid batch time")
        seconds = elapsed
        count = item["input_tokens"]
        if type(count) is not int or not 1 <= count <= 512:
            raise ValueError("Out-of-range input length")
        tokens += count
        z = item["logits"]
        if not isinstance(z, list) or len(z) != 3 or not all(map(_number, z)):
            raise ValueError("Invalid scores")
        scores.append(z)
    return scores, dict(
        planned=len(specs),
        started=len(specs),
        finished=len(scores),
        failed=0,
        retried=0,
        missing=0,
        input_tokens=tokens,
        seconds=round(seconds, 4),
        hosted_usd=0,
    )


def _validate_run(meta):
    fields = [
        "format",
        "panel_sha256",
        "contrast",
        "model",
        "revision",
        "depth",
        "architecture",
        "device",
        "dtype",
        "torch",
        "transformers",
        "positions",
    ]
    # First cached captures predate explicit execution metadata.
    if isinstance(meta, dict) and "execution" in meta:
        fields.append("execution")
    if isinstance(meta, dict) and "window" in meta:
        if meta["window"] is None:
            raise ValueError("Missing window bounds")
        fields.append("window")
    if isinstance(meta, dict) and "pin" in meta:
        from .snapshots import catalog

        fields.append("pin")
        _fields(meta["pin"], "key", "manifest_sha256")
        record = catalog()[_id(meta["pin"]["key"])]
        if (meta["model"], meta["revision"], meta["pin"]["manifest_sha256"]) != (
            record["model"],
            record["revision"],
            digest(record),
        ):
            raise ValueError("Checkpoint pin mismatch")
    _fields(meta, *fields)
    for key in ("model", "revision", "torch", "transformers"):
        _id(meta[key])
    if (
        meta.get("execution", "cached") not in ("cached", "full")
        or meta["architecture"] not in ("qwen2", "qwen3", "llama")
        or meta["device"] not in ("cpu", "cuda")
        or meta["dtype"] != "bfloat16"
        or type(meta["depth"]) is not int
    ):
        raise ValueError("Unsupported model or execution metadata")
    _fields(meta["positions"], *SPLITS)
    if any(type(v) is not int or not 0 <= v < 511 for v in meta["positions"].values()):
        raise ValueError("Invalid intervention position")


def reconstruct(folder, panel):
    meta = read(folder / "run.json")
    _validate_run(meta)
    if (
        meta["format"] != "vitryc-open-weights-v1"
        or meta["panel_sha256"] != digest(panel)
        or meta["contrast"] != panel["contrast"]
        or not 2 <= meta["depth"] <= 512
    ):
        raise ValueError("Study metadata or panel mismatch")
    with (folder / "attempts.jsonl").open("rb") as source:
        raw = source.read(8 * 1024**2 + 1)
    if len(raw) > 8 * 1024**2:
        raise ValueError("Oversized capture")
    events = map(document, raw.splitlines())
    results = {}
    accounting = {}
    for split in SPLITS:
        rows = panel[split]
        scores = {}
        for name in variants(meta["depth"], meta.get("window")):
            specs = list(attempts(meta, rows, split, name))
            scores[name], accounting[split + "/" + name] = _batch(events, specs)
        results[split] = scores
    if any(True for _ in events):
        raise ValueError("Unexpected extra attempt record")
    return (
        meta,
        results,
        dict(run_sha256=digest(meta), log_sha256=sha256(raw).hexdigest(), accounting=accounting),
    )


def replay(folder, panel):
    meta, scores, evidence = reconstruct(folder, panel)
    results = {
        split: paired(panel[split], scores[split], full_pass=meta.get("execution") == "full")
        for split in SPLITS
    }
    study, report = analyze(meta, results)
    report.update(evidence)
    return study, report


def export(folder, panel):
    study, report = replay(folder, panel)
    for name, value in [("study", study), ("summary", report)]:
        with (folder / (name + ".json")).open("x", encoding="utf8") as f:
            print(json.dumps(value, sort_keys=True, indent=2), file=f)
    with (folder / "report.html").open("x", encoding="utf8") as f:
        f.write(html(study, report["localization"], outcome=report["outcome"]))
    return report
