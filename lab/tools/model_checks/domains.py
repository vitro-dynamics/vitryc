"""Study 103–107. One pinned CPU checkpoint per process; no runtime downloads."""

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
from time import perf_counter

from neural_lab.capture import load
from neural_lab.protocol import digest
from .domain_cases import roster
from neural_lab.snapshots import catalog, verify

SNAPSHOTS = catalog()
ANCHOR = ("smol", "four")

KEYS = ("mini", "q25", "small")
BATCH = 12
ROOT = Path(__file__).resolve().parents[2] / "reports/domains-103"


def spec(key, row):
    snapshot = SNAPSHOTS[key]
    return dict(
        id=row["id"],
        case=row["id"],
        variant="native",
        model=snapshot["model"],
        revision=snapshot["revision"],
        prompt_sha256=digest(row["text"]),
        repetition=1,
        max_new_tokens=1,
    )


def evaluate(weights, final, z):
    import torch
    from .domain_fit import letters

    clean, bias, _, trials = weights
    learned = z + final @ clean
    altered = []
    for _, fault, restore in trials:
        repaired = z + final @ restore
        altered.append(
            (
                letters(z + final @ fault),
                letters(repaired),
                torch.eq(learned, repaired).all(1).tolist(),
            )
        )
    return [
        dict(
            learned=v,
            bias=b,
            faults="".join(f[i] for f, _, _ in altered),
            restores="".join(r[i] for _, r, _ in altered),
            parity=[p[i] for _, _, p in altered],
        )
        for i, (v, b) in enumerate(zip(learned.tolist(), letters(z + bias), strict=True))
    ]


def unique(tokens, seen):
    for t, m in zip(tokens["input_ids"], tokens["attention_mask"]):
        pin = digest(t[m.bool()].tolist())
        if pin in seen:
            raise ValueError("Duplicate token sequence")
        seen.add(pin)


def forward(core, weight, tokens, batch, specs, models, emit, score=evaluate):
    import torch
    from .domain_fit import features

    layer = len(core.layers) // 2
    fold = batch[0]["fold"]
    test = batch[0]["split"] == "test"
    if not all((r["fold"], r["split"]) == (fold, batch[0]["split"]) for r in batch):
        raise ValueError("Mixed folds or splits")
    stage = []

    def hook(module, args):
        mid = features(args[0][:, -1])
        stage.append(mid)
        if test:
            risk = (mid @ models[fold][2]).sigmoid().flatten().tolist()
            for row, p in zip(batch, risk, strict=True):
                emit("forecast", id=row["id"], layer=layer, risk=p)

    for s in specs:
        emit("start", **s)
    h = core.layers[layer].register_forward_pre_hook(hook)
    t0 = perf_counter()
    try:
        with torch.no_grad():
            last = core(**tokens, use_cache=False).last_hidden_state[:, -1].float()
            z = last @ weight.T
            features_final = features(last)
        if len(stage) != 1:
            raise ValueError("Hook did not run once")
        extra = score(models[fold], features_final, z) if test else [{}] * BATCH
    except Exception as exc:
        for r in batch:
            emit("error", id=r["id"], reason=type(exc).__name__)
        raise
    finally:
        h.remove()
    seconds = perf_counter() - t0
    counts = tokens["attention_mask"].sum(1).tolist()
    return features_final, stage[0], z, extra, seconds, counts


def checkpoint(key, path):
    if path is None:
        from .fetch import prepare

        return prepare(key, offline=True, lock=SNAPSHOTS)
    verify(path, key)
    return path


def run(key, folder, private, *, reuse=None, path=None, study=None):
    from .domain_fit import fit, capture_row

    build, train, score = (roster, fit, evaluate) if study is None else study

    folder.mkdir(mode=0o700)
    if reuse is None:
        private.mkdir(mode=0o700)
        rows, models = build(), []
    else:
        rows, models = reuse
    plan = [spec(key, r) for r in rows]
    with (folder / "plan.json").open("x") as f:
        json.dump(dict(ids=[r["id"] for r in rows], spec_sha256=digest(plan)), f)
    tok, core, weight = load(checkpoint(key, path), 4, "cpu")
    data = []
    seen = set()
    with (folder / "run.jsonl").open("x") as f:

        def emit(kind, **kw):
            print(
                json.dumps(
                    dict(kind=kind, time=datetime.now(timezone.utc).isoformat(), **kw),
                    allow_nan=False,
                ),
                file=f,
                flush=True,
            )

        for start in range(0, len(rows), BATCH):
            batch = rows[start : start + BATCH]
            test = batch[0]["split"] == "test"
            if test and not models:
                for k in range(4):
                    info, weights = train(data, k, private, anchored=key in ANCHOR)
                    emit("fit", **info)
                    models.append(weights)
                print("fits frozen", flush=True)
            tokens = tok.apply_chat_template(
                [[dict(role="user", content=r["text"])] for r in batch],
                enable_thinking=False,
                add_generation_prompt=True,
                padding=True,
                return_tensors="pt",
                return_dict=True,
            )
            unique(tokens, seen)
            features_final, mid, z, extra, seconds, counts = forward(
                core, weight, tokens, batch, plan[start : start + BATCH], models, emit, score
            )
            for i, r in enumerate(batch):
                if not test:
                    data.append(capture_row(r, features_final[i], mid[i], z[i]))
                emit(
                    "finish",
                    id=r["id"],
                    logits=z[i].tolist(),
                    input_tokens=counts[i],
                    batch_seconds=seconds,
                    **extra[i],
                )
            if (start + BATCH) % 144 == 0:
                print(key, start + BATCH, flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("key", choices=KEYS + ANCHOR)
    p.add_argument("out", type=Path)
    args = p.parse_args()
    run(args.key, args.out / args.key, args.out / ("private-" + args.key))
