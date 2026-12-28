"""Study 97/97b: reproduce all planned captures, including the rejected 4B control."""

import argparse
import json
from pathlib import Path

from neural_lab.protocol import DEFAULT, SPLITS, inputs, predict, read, validate
from neural_lab.replay import reconstruct, replay
from .fetch import MODELS
from .localize import panel as payments
from .readout import prompt

ROOT = Path(__file__).resolve().parents[2] / "reports/transfer-97"


def verify_fixture():
    panel = validate(read(DEFAULT))
    for split, amounts in zip(SPLITS, [(2502, 3249), (1637, 2958, 5746, 8139)]):
        prompts = [prompt(row) for word in ("hold", "denial") for row in payments(word, amounts)]
        rows = panel[split]
        if prompts != [text for _, text in inputs(rows)] or [row["expected"] for row in rows] != [
            row["label"] for row in payments("hold", amounts)
        ]:
            raise ValueError("Panel differs from direct task generator")
    return panel


def rejected(folder, panel):
    meta, scores, evidence = reconstruct(folder, panel)
    drift = []
    for split, rows in scores.items():
        n = len(panel[split])
        if rows["full"] != rows["identity"][n:] + rows["identity"][:n]:
            raise ValueError("Full swap drift")
        for (key, _), a, b in zip(inputs(panel[split]), rows["native"], rows["identity"]):
            if predict(a) != predict(b):
                drift.append([split, key, predict(a), predict(b)])
    if drift != [["replication", "5746-amount/right", "B", "A"]]:
        raise ValueError("Unexpected 4B drift")
    try:
        replay(folder, panel)
    except ValueError as exc:
        if "identity decision" not in str(exc):
            raise
    else:
        raise ValueError("The failed control should have blocked scoring")
    return dict(outcome="invalid_identity", drift=drift, **evidence)


def audit():
    panel = verify_fixture()
    summary = {}
    for key in [*MODELS, "four-full"]:
        folder = ROOT / key
        meta = read(folder / "run.json")
        if (meta["model"], meta["revision"]) != MODELS[key.split("-")[0]] or meta.get(
            "execution", "cached"
        ) != ("full" if key == "four-full" else "cached"):
            raise ValueError("Wrong checkpoint or execution mode")
        summary[key] = rejected(folder, panel) if key == "four" else replay(folder, panel)[1]
    _, cached, _ = reconstruct(ROOT / "four", panel)
    _, full, _ = reconstruct(ROOT / "four-full", panel)
    return dict(
        runs=summary,
        native_4b_score_parity={s: cached[s]["native"] == full[s]["native"] for s in SPLITS},
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    results = audit()
    dest = ROOT / "summary.json"
    if parser.parse_args().write:
        with dest.open("x", encoding="utf8") as stream:
            print(json.dumps(results, indent=2, sort_keys=True), file=stream)
    if results != read(dest):
        raise ValueError("Changed transfer results")
    print("Transfer study reproduced, including failed 4B cache control")
