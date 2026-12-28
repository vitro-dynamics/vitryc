"""One-time private matrix cross-check; requires local readout capture, not the backbone."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import tempfile

from .readout import tasks, prompt
from .sweep import ROOT, data, fit, load_logs, logits, select


def check(path):
    import torch

    torch.set_num_threads(1)
    raw = path.read_bytes()
    rows = load_logs(raw)
    state = torch.load(path.with_suffix(".private.pt"), map_location="cpu", weights_only=True)
    if state["order"] != [r["id"] for r in rows]:
        raise ValueError("Wrong sample order")
    x = state["x"]
    weight = state["weight"]

    def save(file, payload):
        with (ROOT / file).open("x", encoding="utf8") as f:
            print(json.dumps(payload, indent=2, sort_keys=True), file=f)

    ROOT.mkdir(exist_ok=True)
    with (ROOT / "readout.jsonl").open("xb") as f:
        f.write(raw)
    save(
        "manifest.json",
        dict(
            log_sha256=sha256(raw).hexdigest(),
            fixture_sha256=sha256(
                json.dumps([(prompt(c), c["label"]) for c in tasks()]).encode()
            ).hexdigest(),
            scales=x.square().mean(1).sqrt().tolist(),
        ),
    )
    rows = data()
    _, best, coeff = select([r for r in rows if r["split"] != "test"])
    # If unchanged wins, test matrix mechanics on the smallest registered nonzero
    # checkpoint using only train/dev. Do not substitute it for the selected model.
    mechanism_only = best["steps"] == 0
    if mechanism_only:
        best = dict(rate=0.5, steps=1)
        coeff = fit([r for r in rows if r["split"] == "train"], 0.5, 1)
        keep = [i for i, r in enumerate(rows) if r["split"] != "test"]
        x = x[keep]
        rows = [rows[i] for i in keep]
    normalized = torch.nn.functional.normalize(x, dim=1)
    train = [i for i, r in enumerate(rows) if r["split"] == "train"]
    base = torch.tensor([r["logits"] for r in rows], dtype=torch.double)
    target = torch.tensor(["ABC".index(rows[i]["label"]) for i in train])
    delta = torch.zeros_like(weight, dtype=torch.double, requires_grad=True)
    for _ in range(best["steps"]):
        scores = base[train] + normalized[train] @ delta.T
        loss = torch.nn.functional.cross_entropy(scores, target)
        loss.backward()
        with torch.no_grad():
            delta -= best["rate"] * delta.grad
        delta.grad = None
    expected = torch.tensor(coeff, dtype=torch.double) @ normalized[train]
    torch.testing.assert_close(delta, expected, rtol=1e-10, atol=1e-10)
    with tempfile.TemporaryDirectory() as tmp:
        checkpoint = Path(tmp) / "head.pt"
        torch.save(delta.detach(), checkpoint)
        restored = torch.load(checkpoint, weights_only=True)
        torch.testing.assert_close(delta, restored, atol=0, rtol=0)
        measured = base + normalized @ restored.T
        comparison = torch.tensor([logits(r, coeff) for r in rows], dtype=torch.double)
        torch.testing.assert_close(measured, comparison, rtol=1e-10, atol=1e-10)
        save(
            "reload.json",
            dict(
                rows=len(rows),
                dimensions=list(delta.shape),
                mechanism_only=mechanism_only,
                checked_rate=best["rate"],
                checked_steps=best["steps"],
                exact_checkpoint=True,
                matching_decisions=int((measured.argmax(1) == comparison.argmax(1)).sum()),
                max_error=(measured - comparison).abs().max().item(),
                adapted=bool(delta.detach().abs().max().item()),
            ),
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path)
    check(parser.parse_args().capture)
