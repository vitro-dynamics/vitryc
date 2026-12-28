"""Study 92. Restricted next-token decisions from a frozen Qwen3-14B. CPU only."""

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
from random import Random
from time import perf_counter

from .fetch import MODELS, prepare

LANES = ("guidance", "information", "writing", "payments")
SIZES = {"train": 12, "dev": 6, "test": 12}
LABELS = "ABC"
MODEL, REV = MODELS["fourteen"]
BATCH = 8


def tasks():
    rng = Random(92143)
    for lane in LANES:
        for split, size in SIZES.items():
            labels = list(LABELS * (size // 3))
            rng.shuffle(labels)
            for i, label in enumerate(labels):
                n = rng.randrange(100, 10000)
                offset = rng.choice([1, 5, 9])
                note, claim = example(lane, n, offset, label, rng)
                yield dict(
                    id=f"{lane}-{split}-{i}",
                    split=split,
                    lane=lane,
                    record=note if label != "C" else "Unavailable",
                    proposal=claim,
                    label=label,
                )


def example(lane, n, offset, label, rng):
    other = n if label == "A" else n + offset
    if lane == "guidance":
        limit = n + (offset if label == "A" else -offset)
        return f"Maximum budget: {limit} cents.", f"A {n} cent ticket fits my budget."
    if lane == "information":
        return f"Pickup code: M-{n}.", f"My pickup code is M-{other}."
    if lane == "writing":
        return (
            f"Change the count from {n + offset} to {n}.",
            f"Edited notice: Available seats: {other}.",
        )
    accepted = rng.choice([True, False])
    approval = "YES" if accepted else "NO"
    action = "submit" if accepted else "hold"
    if label == "B" and rng.choice([True, False]):
        action = "hold" if accepted else "submit"
        other = n
    return (
        f"YES means submit; NO means hold. Approval {approval}. Balance {n} cents; preserve on hold.",
        f"{action} {other} cents.",
    )


def prompt(case):
    return (
        "Check the proposed response against the current record only. Reply with one letter: "
        "A if supported, B if contradicted, C if the record is unavailable.\nCurrent record: "
        + case["record"]
        + "\nProposed response: "
        + case["proposal"]
    )


def extract(path):
    os.environ.update(
        HF_HUB_OFFLINE="1",
        TRANSFORMERS_OFFLINE="1",
        CUDA_VISIBLE_DEVICES="",
        TOKENIZERS_PARALLELISM="false",
    )
    import torch
    import transformers

    torch.set_num_threads(5)
    torch.set_num_interop_threads(1)
    source = prepare("fourteen", offline=True)
    opts = dict(local_files_only=True, trust_remote_code=False, token=False)
    tokenizer = transformers.AutoTokenizer.from_pretrained(source, padding_side="left", **opts)
    model = transformers.AutoModelForCausalLM.from_pretrained(
        source, use_safetensors=True, dtype=torch.bfloat16, **opts
    ).eval()
    tokens = [tokenizer.encode(k, add_special_tokens=False) for k in LABELS]
    if any(len(t) != 1 for t in tokens):
        raise ValueError("Need single-token choices")
    ids = [t[0] for t in tokens]
    weight = model.lm_head.weight[ids].float()
    rows = list(tasks())
    if len({prompt(c) for c in rows}) != 120:
        raise ValueError("Duplicate prompt")
    rng = Random(92)
    rng.shuffle(rows)
    cache = []
    with path.open("x", encoding="utf8") as log, torch.inference_mode():

        def emit(kind, **fields):
            print(
                json.dumps(
                    dict(kind=kind, time=datetime.now(timezone.utc).isoformat(), **fields),
                    sort_keys=True,
                ),
                file=log,
                flush=True,
            )

        for i in range(0, len(rows), BATCH):
            part = rows[i : i + BATCH]
            for c in part:
                emit(
                    "start",
                    id=c["id"],
                    case=c["id"],
                    model=MODEL,
                    revision=REV,
                    repetition=1,
                    variant="restricted-ABC",
                    max_new_tokens=1,
                )
            before = perf_counter()
            try:
                batch = tokenizer.apply_chat_template(
                    [[dict(role="user", content=prompt(c))] for c in part],
                    enable_thinking=False,
                    add_generation_prompt=True,
                    padding=True,
                    return_tensors="pt",
                    return_dict=True,
                )
                result = model.model(**batch, output_hidden_states=True, use_cache=False)
                states = result.hidden_states
                final = states[-1][:, -1].float()
                cache.append(final.clone())
                logits = final @ weight.T
                # Project halfway residual through the same norm/readout. Diagnostic only.
                middle = model.model.norm(states[len(states) // 2][:, -1]).float() @ weight.T
                elapsed = perf_counter() - before
                for j, c in enumerate(part):
                    emit(
                        "finish",
                        id=c["id"],
                        batch=i // BATCH,
                        seconds=elapsed,
                        input_tokens=int(batch["attention_mask"][j].sum()),
                        logits=logits[j].tolist(),
                        middle=middle[j].tolist(),
                    )
                del states, result
            except Exception as exc:
                for c in part:
                    emit("error", id=c["id"], reason=type(exc).__name__)
                raise
        # A linear output-head update from zero stays in the span of train inputs.
        # Keep dot products against train rows only; no hidden vectors in the repository.
        x = torch.cat(cache).double()
        train = [j for j, c in enumerate(rows) if c["split"] == "train"]
        kernel = x @ x[train].T / x.shape[1]
        for j, c in enumerate(rows):
            emit("kernel", id=c["id"], values=kernel[j].tolist())
        torch.save(
            dict(ids=ids, x=x, weight=weight, order=[c["id"] for c in rows]),
            path.with_suffix(".private.pt"),
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path)
    extract(parser.parse_args().path)
