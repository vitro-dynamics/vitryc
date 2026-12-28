"""Offline reconstruction of studies 98–99; no transformers dependency."""

from argparse import ArgumentParser
from hashlib import sha256
import json
import re

from neural_lab.protocol import predict
from neural_lab.replay import _batch, replay
from vitryc.adapters import document
from lab.studies.localization import localize
from .check_exchange import paired_rows
from .contrasts import batches
from . import groups as g, label_check as followup
from .localize import MODEL, REV
from .robustness import NEW, SNAPSHOTS, ROOT, kit
from neural_lab.sensitivity import CELLS, cases, specs, summarize, score as native


def rule(text):
    if "Current record: Unavailable\n" in text:
        return "C"
    approval, amount, action, requested = re.search(
        r"Approval (YES|NO)\. Balance (\d+) cents\..*\nProposed response: (hold|submit) (\d+) cents\.$",
        text,
    ).groups()
    expected = {"YES": "submit", "NO": "hold"}[approval]
    return "A" if action == expected and amount == requested else "B"


def factorial():
    oracle = {c: {k: rule(text) for k, _, text in cases(*c)} for c in CELLS}
    constant = {c: dict.fromkeys(rows, "B") for c, rows in oracle.items()}
    null = {c: dict.fromkeys(rows, "C") for c, rows in oracle.items()}
    baselines = {
        k: summarize(v)["correct"]
        for k, v in [
            ("rule", oracle),
            ("always_contradicted", constant),
            ("always_unavailable", null),
        ]
    }
    if list(baselines.values()) != [160, 96, 0]:
        raise ValueError("Grader calibration drift")
    results = {k: native(ROOT / (k + ".jsonl"), k) for k in SNAPSHOTS}
    adapters = {}
    for key, row in NEW.items():
        study, report = replay(ROOT / key, kit(key))
        if (study["model"], study["revision"]) != (row["model"], row["revision"]):
            raise ValueError("Unpinned model")
        adapters[key] = report
    return dict(baselines=baselines, native=results, adapters=adapters)


def label_scores(gold, before, after):
    return dict(
        total=len(gold),
        original=sum(before[k] == v for k, v in gold.items()),
        reversed=sum(after[k] == v for k, v in gold.items()),
        gains=[k for k, v in gold.items() if before[k] != v == after[k]],
        losses=[k for k, v in gold.items() if before[k] == v != after[k]],
        original_false_support=[k for k, v in gold.items() if v != "A" and before[k] == "A"],
        reversed_false_support=[k for k, v in gold.items() if v != "A" and after[k] == "A"],
    )


LABEL_DIR = ROOT.parent / "label-check-98c"


def label_recheck():
    raw = (LABEL_DIR / "labels.jsonl").read_bytes()
    events = map(document, raw.splitlines())
    costs = {}
    predictions = {"AB": {}, "BA": {}}
    gold = {}
    for c in followup.CELLS:
        z, costs["/".join(c)] = _batch(events, list(specs("fourteen", c, followup.roster)))
        for (key, expected, text), scores in zip(followup.roster(*c), z, strict=True):
            if rule(text) != expected or key in predictions[c[1]]:
                raise ValueError("Bad reference or duplicate")
            gold[key] = expected
            predictions[c[1]][key] = (c[1] + "C")["ABC".index(predict(scores))]
    if any(True for _ in events) or len(gold) != 72:
        raise ValueError("Unexpected roster")

    def grade(labels):
        return label_scores(labels, predictions["AB"], predictions["BA"])

    original = grade(
        {
            k: v
            for k, v in gold.items()
            if k.split("-", 1)[1] in ("target", "held", "approved", "amount", "unauthorized")
        }
    )
    by_role = {
        role: grade({k: v for k, v in gold.items() if k.split("-", 1)[1] == role})
        for role in sorted({k.split("-", 1)[1] for k in gold})
    }
    overall = grade(gold)
    perfect = original["reversed"] == 40
    qualifies = (
        perfect
        and overall["reversed"] > overall["original"]
        and not overall["losses"]
        and not overall["reversed_false_support"]
        and all(predictions["BA"][k] == v for k, v in gold.items() if v != "B")
    )
    return dict(
        original_roles=original,
        overall=overall,
        by_role=by_role,
        perfect_cell_confirmed=perfect,
        qualifies=qualifies,
        accounting=costs,
        sha256=sha256(raw).hexdigest(),
    )


def attention():
    raw = (g.ROOT / "groups.jsonl").read_bytes()
    lines = iter(raw.splitlines())
    costs = {}

    def block(split, amounts, names):
        rows = g.paired(amounts)
        plan = [(split + "/" + k, rows) for k in names]
        data, accounting = batches(
            b"\n".join(next(lines, b"") for _ in range(len(plan) * len(rows) * 2)), plan
        )
        costs.update(accounting)
        return {k.split("/")[1]: v for k, v in data.items()}

    orig = block("discovery", g.SEED, [*g.REFERENCE, *g.GROUPS])
    g.check_endpoints(orig, g.discovery_labels())
    selected = g.select(orig)
    orig.update(block("discovery", g.SEED, ["except-" + selected]))
    fresh = block("replication", g.FRESH, [*g.REFERENCE, selected, "except-" + selected])
    g.check_endpoints(fresh)
    if next(lines, None) is not None:
        raise ValueError("Extra group records")
    sites = ["window", selected]
    study = dict(
        format="vitryc-exchange-v1",
        model=MODEL,
        revision=REV,
        contrast="hold vs denial: window 16–23 and selected KV index across window",
        sites=sites,
        discovery=paired_rows(orig, g.SEED, sites),
        replication=paired_rows(fresh, g.FRESH, sites),
    )
    return dict(
        sha256=sha256(raw).hexdigest(),
        accounting=costs,
        selected=selected,
        discovery={k: g.stats(g.paired(g.SEED), orig, k) for k in g.GROUPS},
        study=study,
        report=localize(study),
    )


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    for folder, fn in [(ROOT, factorial), (LABEL_DIR, label_recheck), (g.ROOT, attention)]:
        result = fn()
        path = folder / "summary.json"
        if args.write and not path.exists():
            with path.open("x") as stream:
                print(json.dumps(result, indent=2, sort_keys=True), file=stream)
        if result != document(path.read_text()):
            raise ValueError("Stored findings differ")
        print(folder.name, "reproduced")
