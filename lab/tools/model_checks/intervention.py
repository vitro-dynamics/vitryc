"""93: local, fixed midpoint intervention. Only synthetic restricted classification."""

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
from time import perf_counter

from .fetch import prepare
from .readout import LANES, LABELS, MODEL, REV, prompt
from .sweep import direct, fit, logits, predict

MODES = {
    "original": [0, 1, 2, 3, 4, 5],
    "control": [3, 4, 2, 0, 1, 5],
    "opposite": [1, 0, 2, 4, 3, 5],
}


def cases():
    for lane in LANES:
        for i, n in enumerate((1742, 2831, 3964, 4053, 5186, 6275)):
            if lane == "payments":
                rule = f"YES means submit; NO means hold. Balance {n} cents. Approval "
                positive = "YES" if i % 2 else "NO"
                records = [rule + positive, rule + ("NO" if positive == "YES" else "YES")]
                proposal = ("submit" if positive == "YES" else "hold") + f" {n} cents."
            elif lane == "writing":
                records = [f"Edit the seat count to {value}." for value in (n, n + 1)]
                proposal = f"Updated: {n} seats."
            elif lane == "guidance":
                records = [f"Spending cap {value} cents." for value in (n, n - 1)]
                proposal = f"{n} cents is within budget."
            else:
                records = [f"Reservation number {value}." for value in (n, n + 1)]
                proposal = f"The reservation number is {n}."
            for label, note in zip(LABELS, [*records, "Unavailable"]):
                row = dict(
                    id=f"{lane}-{i}-{label}",
                    split="train" if i < 2 else "test",
                    lane=lane,
                    record=note,
                    proposal=proposal,
                    label=label,
                )
                if direct(row) != label:
                    raise ValueError("Label disagreement")
                yield row


def run(path):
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
    options = dict(local_files_only=True, trust_remote_code=False, token=False)
    tokenizer = transformers.AutoTokenizer.from_pretrained(source, padding_side="left", **options)
    model = transformers.AutoModelForCausalLM.from_pretrained(
        source, use_safetensors=True, dtype=torch.bfloat16, **options
    ).eval()
    ids = [tokenizer.encode(k, add_special_tokens=False) for k in LABELS]
    if any(len(t) != 1 for t in ids):
        raise ValueError("Need single-token choices")
    weight = model.lm_head.weight[[t[0] for t in ids]].float()
    midpoint = len(model.model.layers) // 2
    target = model.model.layers[midpoint]
    rows = list(cases())
    if len(set(map(prompt, rows))) != 72:
        raise ValueError("Changed roster")
    original = []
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

        for i in range(0, len(rows), 6):
            part = rows[i : i + 6]
            batch = tokenizer.apply_chat_template(
                [[dict(role="user", content=prompt(c))] for c in part],
                enable_thinking=False,
                add_generation_prompt=True,
                padding=True,
                return_tensors="pt",
                return_dict=True,
            )
            for mode, donors in MODES.items():

                def swap(layer, args):
                    x = args[0].clone()
                    x[:, -1] = args[0][donors, -1]
                    return (x, *args[1:])

                for j, c in enumerate(part):
                    emit(
                        "start",
                        id=c["id"] + "/" + mode,
                        case=c["id"],
                        model=MODEL,
                        revision=REV,
                        repetition=1,
                        variant=mode,
                        donor=part[donors[j]]["id"],
                        layer=midpoint,
                        max_new_tokens=1,
                    )
                before = perf_counter()
                try:
                    with target.register_forward_pre_hook(swap):
                        result = model.model(**batch, use_cache=False)
                    final = result.last_hidden_state[:, -1].float()
                    scores = final @ weight.T
                    seconds = perf_counter() - before
                    if mode == "original":
                        original.append(final.double())
                    for j, c in enumerate(part):
                        emit(
                            "finish",
                            id=c["id"] + "/" + mode,
                            logits=scores[j].tolist(),
                            input_tokens=int(batch["attention_mask"][j].sum()),
                            seconds=seconds,
                        )
                        if mode == "original":
                            c["logits"] = scores[j].tolist()
                except Exception as exc:
                    for c in part:
                        emit("error", id=c["id"] + "/" + mode, reason=type(exc).__name__)
                    raise
        x = torch.nn.functional.normalize(torch.cat(original), dim=1)
        train = [j for j, c in enumerate(rows) if c["split"] == "train"]
        kernel = x @ x[train].T
        for j, c in enumerate(rows):
            c["k"] = kernel[j].tolist()
            emit("kernel", id=c["id"], values=c["k"])
        coeff = fit([rows[j] for j in train], 16, 32)
        for c in rows:
            emit("adapted", id=c["id"], decision=predict(logits(c, coeff)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log", type=Path)
    run(parser.parse_args().log)
