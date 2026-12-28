"""Studies 115–116: compare eligible content with and without the original routing prompt."""

from argparse import ArgumentParser
from contextlib import ExitStack
from datetime import datetime, timezone
import json
from pathlib import Path
from time import perf_counter

from neural_lab.capture import load
from neural_lab.protocol import digest, read
from neural_lab.review import render
from . import domains as d, route
from .check_domains import require
from .check_scope import apply_contract

ROOT = d.ROOT.parent / "review-115"
ORDERS = ("report", "claim")
VARIANTS = ("old", "direct", "reverse")


def panel():
    cases = []
    routes = {}
    for split, start, count in [("dev", 6300, 2), ("test", 7800, 4)]:
        rows = [r for r in route.roster(start, count, include_fields=True) if r["fmt"] == "report"]
        pin = apply_contract(rows)
        require(pin == read(route.s.ROOT / "summary.json")["four"]["contract"])
        for r in rows:
            case = split + "/" + r["id"]
            routes[case] = r["status"]
            require((r["status"] == "clear") == (r["gold"] != "C"))
            if r["status"] == "clear":
                cases.append(dict(r, case=case, split=split))
    return cases, dict(contract=pin, routes=routes)


def plan():
    cases, meta = panel()
    arms = [("dev", "report", "direct")] + [("test", o, v) for o in ORDERS for v in VARIANTS]
    return schedule(cases, meta, arms, 624)


def schedule(cases, meta, arms, expected, batch_size=d.BATCH):
    batches = []
    for split, order, variant in arms:
        prompts = []
        for r in cases:
            if r["split"] != split:
                continue
            if variant == "old":
                text = route.baseline(
                    order, r["axis"], r["wanted"], r["actual"], r["facts"], r["claim"]
                )
            else:
                text = render(
                    r["facts"],
                    r["claim"],
                    claim_first=order == "claim",
                    reverse=variant == "reverse",
                )
            name = order + "-" + variant
            spec = dict(
                d.spec("four", dict(id=r["case"] + "/" + name, text=text)),
                case=r["case"],
                variant=name,
            )
            prompts.append((spec, text, r["fold"]))
        batches.extend(prompts[i : i + batch_size] for i in range(0, len(prompts), batch_size))
    specs = [s for batch in batches for s, _, _ in batch]
    require(len(specs) == len({s["prompt_sha256"] for s in specs}) == expected)
    return cases, batches, dict(meta, ids=[s["id"] for s in specs], spec_sha256=digest(specs))


def forward(core, tokens, weight, batch, heads, emit):
    import torch
    from .domain_fit import features

    stages = []

    def probe(module, args):
        z = core.norm(args[0][:, -1]).float() @ weight[:2].T
        stages.append((z[:, 0] - z[:, 1]).tolist())
        if len(stages) == 3:
            for (spec, _, _), values in zip(batch, zip(*stages), strict=True):
                emit("early", id=spec["id"], margins=values)

    with torch.inference_mode(), ExitStack() as stack:
        if batch[0][0]["variant"] == "report-direct":
            for k in (1, 2, 3):
                stack.enter_context(
                    core.layers[k * len(core.layers) // 4].register_forward_pre_hook(probe)
                )
        last = core(**tokens, use_cache=False).last_hidden_state[:, -1].float()
        z = last @ weight.T
        extra = [{} for _ in batch]
        if batch[0][0]["variant"].endswith("-old"):
            for i, (_, _, fold) in enumerate(batch):
                plain, bias, _, _ = heads[fold]
                extra[i] = dict(
                    plain=(z[i] + features(last[i : i + 1])[0] @ plain).tolist(),
                    bias=(z[i] + bias[0]).tolist(),
                )
        return z.tolist(), extra


def run(folder, output, build=plan):
    _, batches, meta = build()
    output.mkdir(mode=0o700)
    with (output / "plan.json").open("x") as f:
        json.dump(meta, f)
    heads = route.load_heads(folder) if folder else None
    tok, core, weight = load(d.checkpoint("four", None), 4, "cpu")
    seen = set()
    with (output / "run.jsonl").open("x") as f:

        def emit(kind, **kw):
            print(
                json.dumps(
                    dict(kind=kind, time=datetime.now(timezone.utc).isoformat(), **kw),
                    allow_nan=False,
                ),
                file=f,
                flush=True,
            )

        for j, batch in enumerate(batches):
            tokens = tok.apply_chat_template(
                [[dict(role="user", content=text)] for _, text, _ in batch],
                enable_thinking=False,
                add_generation_prompt=True,
                padding=True,
                return_tensors="pt",
                return_dict=True,
            )
            d.unique(tokens, seen)
            for spec, _, _ in batch:
                emit("start", **spec)
            t0 = perf_counter()
            try:
                z, extra = forward(core, tokens, weight, batch, heads, emit)
            except Exception as e:
                for spec, _, _ in batch:
                    emit("error", id=spec["id"], reason=type(e).__name__)
                raise
            elapsed = perf_counter() - t0
            for i, (spec, _, _) in enumerate(batch):
                emit(
                    "finish",
                    id=spec["id"],
                    logits=z[i],
                    input_tokens=int(tokens["attention_mask"][i].sum()),
                    batch_seconds=elapsed,
                    **extra[i],
                )
            print(j + 1, batch[0][0]["variant"], flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    run(args.folder, args.output)
