"""Typed, acyclic experiment plans. Only the operator supplies model and storage paths."""

import json
import re
from pathlib import Path
import subprocess
import sys

from vitryc.adapters import _fields, _id
from .protocol import SPLITS, analyze, digest, read, site, validate, variants
from .replay import replay

INPUTS = {
    "model": set(),
    "prompts": set(),
    "controls": set(),
    "intervention": {"model", "prompts", "controls"},
    "evaluation": {"intervention"},
}
CHECKPOINT_TIMEOUT = 1800


def _unit(value):
    if type(value) not in (float, int) or not 0 <= value <= 1:
        raise ValueError("Weights and sensitivity must be numbers from 0 to 1")


def _config(kind, cfg, pins):
    if kind == "model":
        _fields(cfg, "pin", "weights", "cue")
        if _id(cfg["pin"]) != "synthetic" and cfg["pin"] not in pins:
            raise ValueError("Model is not registered on this runner")
        if (
            not isinstance(cfg["weights"], list)
            or len(cfg["weights"]) != 8
            or len(_id(cfg["cue"])) > 80
        ):
            raise ValueError("Supply eight channel weights and a short cue")
        for w in cfg["weights"]:
            _unit(w)
    elif kind in ("prompts", "controls"):
        _fields(cfg, *SPLITS, "gain" if kind == "controls" else "contrast")
        if kind == "controls":
            _unit(cfg["gain"])
        for split in SPLITS:
            if not isinstance(cfg[split], list) or not cfg[split]:
                raise ValueError("Each input needs discovery and replication pairs")
            for row in cfg[split]:
                if not isinstance(row, dict) or row.get("role") != (
                    "control" if kind == "controls" else "target"
                ):
                    raise ValueError("Pair role does not match input node")
    elif kind == "intervention":
        _fields(cfg, "window", "fullPass")
        if type(cfg["fullPass"]) is not bool:
            raise ValueError("Choose cached or full pass")
    else:
        _fields(cfg, "rule")
        if cfg["rule"] not in ("selective", "baseline"):
            raise ValueError("Choose a supported evaluation")


def plan(graph, pins):
    _fields(graph, "nodes", "edges")
    nodes, edges = graph["nodes"], graph["edges"]
    if (
        not isinstance(nodes, list)
        or not 5 <= len(nodes) <= 24
        or not isinstance(edges, list)
        or len(edges) > 40
    ):
        raise ValueError("Connect 5–24 nodes with up to 40 links")
    by_id = {}
    for node in nodes:
        _fields(node, "kind", "id", "config", "x", "y")
        key, kind = _id(node["id"]), _id(node["kind"])
        if key in by_id or not re.fullmatch(r"[a-z][a-z0-9-]{0,39}", key) or kind not in INPUTS:
            raise ValueError("Invalid node type or duplicate identifier")
        if any(type(v) not in (int, float) or not 0 <= v <= 10000 for v in (node["x"], node["y"])):
            raise ValueError("Invalid canvas position")
        _config(kind, node["config"], pins)
        by_id[key] = node
    sources = {k: {} for k in by_id}
    used = set()
    for edge in edges:
        if (
            not isinstance(edge, list)
            or len(edge) != 2
            or any(not isinstance(k, str) or k not in by_id for k in edge)
        ):
            raise ValueError("A wire points to a missing node")
        a, b = edge
        kind = by_id[a]["kind"]
        if kind not in INPUTS[by_id[b]["kind"]] or kind in sources[b]:
            raise ValueError("Invalid or duplicate connection")
        sources[b][kind] = a
        used.add(a)
    jobs = []
    for key, node in by_id.items():
        kind = node["kind"]
        if sources[key].keys() != INPUTS[kind] or (kind != "evaluation" and key not in used):
            raise ValueError(f"Connect all ports on {key}")
        if kind != "intervention":
            continue
        src = {k: by_id[v]["config"] for k, v in sources[key].items()}
        prompts, controls, model = src["prompts"], src["controls"], src["model"]
        panel = validate(
            dict(contrast=prompts["contrast"], **{s: prompts[s] + controls[s] for s in SPLITS})
        )
        cfg = node["config"]
        site(8 if model["pin"] == "synthetic" else 512, cfg["window"])
        sinks = {
            k: by_id[k]["config"]["rule"] for k in sources if sources[k].get("intervention") == key
        }
        jobs.append((key, model, controls["gain"], panel, cfg, sinks))
    if not 1 <= len(jobs) <= 4:
        raise ValueError("Use one to four interventions per run")
    return jobs


def _write(path, data):
    with path.open("x", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False, allow_nan=False)
        f.write("\n")


def _simulate(model, gain, panel, cfg):
    # Cue-sensitive binary threshold fixture. Never derive a prediction from a reference label.
    meta = dict(
        depth=8,
        window=cfg["window"],
        model="synthetic-cue",
        revision="1",
        contrast=panel["contrast"],
    )

    def measure(row, fresh):
        bits = [int(model["cue"] in row[k]) for k in ("left", "right")]
        scale = gain if row["role"] == "control" else 1

        def predict(i, swap):
            total = sum(w * bits[i ^ int(j in swap)] for j, w in enumerate(model["weights"]))
            return "A" if scale * total < (0.47 if fresh else 0.44) else "B"

        decisions = {
            k: [predict(i, mask or ()) for i in (0, 1)]
            for k, mask in variants(8, cfg["window"]).items()
        }
        return {
            **{k: row[k] for k in ("id", "expected", "pattern", "role")},
            "decisions": decisions,
        }

    return analyze(
        meta, {s: [measure(row, s == "replication") for row in panel[s]] for s in SPLITS}
    )


def _checkpoint(pin, path, folder, cfg, panel):
    # Separate process per intervention: Torch's inter-op thread pool can be set only once.
    args = [
        sys.executable,
        "-B",
        "-m",
        "lab.neural",
        "run",
        str(path),
        str(folder / "capture"),
        "--pin",
        pin,
        "--threads",
        "2",
        "--panel",
        str(folder / "panel.json"),
    ]
    if cfg["fullPass"]:
        args.append("--full-pass")
    if cfg["window"] is not None:
        args.extend(["--window", *map(str, cfg["window"])])
    with (folder / "runner.log").open("x") as log:
        try:
            status = subprocess.run(
                args,
                cwd=Path(__file__).resolve().parents[2],
                stdin=subprocess.DEVNULL,
                stdout=log,
                stderr=subprocess.STDOUT,
                timeout=CHECKPOINT_TIMEOUT,
            ).returncode
        except subprocess.TimeoutExpired:
            raise ValueError("Model run timed out. Check the private runner.log.") from None
    if status:
        raise ValueError(
            "Model run failed. Check the private runner.log for checkpoint, token or replay errors."
        )
    study, report = replay(folder / "capture", panel)
    if any(
        digest(read(folder / "capture" / name)) != digest(value)
        for name, value in [("study.json", study), ("summary.json", report)]
    ):
        raise ValueError("Replay disagrees with the stored experiment")
    return study, report


def execute(graph, directory, pins, progress):
    directory = directory.resolve()
    jobs = plan(graph, pins)
    _write(directory / "graph.json", graph)
    result = {"digest": digest(graph), "branches": []}
    for i, (key, model, gain, panel, cfg, sinks) in enumerate(jobs, 1):
        pin = model["pin"]
        progress(f"{i}/{len(jobs)} · {key} · {pin}")
        folder = directory / f"branch-{i}"
        folder.mkdir(mode=0o700)
        _write(folder / "panel.json", panel)
        if pin == "synthetic":
            study, report = _simulate(model, gain, panel, cfg)
            _write(folder / "study.json", study)
            _write(folder / "summary.json", report)
        else:
            study, report = _checkpoint(pin, pins[pin], folder, cfg, panel)
        baseline = report["baseline"]
        checks = {}
        for sink, rule in sinks.items():
            if rule == "baseline":
                checks[sink] = (
                    "baseline_correct"
                    if all(b["native_correct"] == b["native_total"] for b in baseline.values())
                    else "baseline_errors"
                )
            else:
                checks[sink] = report["outcome"]
        result["branches"].append(
            dict(
                id=key,
                model=study["model"],
                revision=study["revision"],
                contrast=study["contrast"],
                site=study["sites"][0],
                evaluations=checks,
                baseline=baseline,
                rows={s: study[s] for s in SPLITS},
                finding=report["localization"]["sites"][study["sites"][0]],
            )
        )
    _write(directory / "result.json", result)
    return result
