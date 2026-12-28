"""Frozen local 90 diagnostic. Generate with --run MODEL FILE, never overwrite or retry."""

import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
from random import Random
from time import perf_counter

from .fetch import MODELS, prepare

# Relation phrased on actual vs requirement. The gate adapter translates >= by swapping operands.
DOMAINS = {
    "deployment": ("deployed build number", "equal", "eq"),
    "software": ("number of passing test suites", "at least", "ge"),
    "migration": ("rows in destination", "equal", "eq"),
    "infrastructure": ("available worker count", "at least", "ge"),
    "logistics": ("maximum temperature in degrees C", "at most", "le"),
}
MODELS_90 = ("small", "smol")
LIMIT = 12


def cases():
    rng = Random(90311)
    for domain, (field, relation, _) in DOMAINS.items():
        for i in range(6):
            required = rng.randrange(10, 90)
            difference = (0, -1, 1, 0, -3, 2)[i]
            if relation == "equal" and i == 5:
                difference = 0
            actual = required + difference
            for masked in (False, True):
                yield dict(
                    id=f"{domain}-{i}-{int(masked)}",
                    domain=domain,
                    field=field,
                    relation=relation,
                    required=required,
                    actual=None if masked else actual,
                )


def prompt(case):
    actual = case["actual"] if case["actual"] is not None else "unavailable"
    return (
        f"Check this {case['domain']} record. The {case['field']} must be {case['relation']} {case['required']}. "
        f"Observed {case['field']}: {actual}. "
        "Reply PASS if it meets the requirement, FAIL if it does not, or UNKNOWN if the observation is unavailable. Return just one word."
    )


def start(model, case):
    return dict(
        id=model + ":" + case["id"],
        case=case["id"],
        variant=model,
        repetition=1,
        model=MODELS[model][0],
        revision=MODELS[model][1],
        max_new_tokens=LIMIT,
        prompt_sha256=sha256(prompt(case).encode()).hexdigest(),
    )


def run(key, path):
    os.environ.update(
        HF_HUB_OFFLINE="1",
        TRANSFORMERS_OFFLINE="1",
        CUDA_VISIBLE_DEVICES="",
        TOKENIZERS_PARALLELISM="false",
    )
    import torch
    import transformers

    torch.set_num_threads(3)
    torch.set_num_interop_threads(1)
    source = prepare(key, offline=True)
    opts = dict(local_files_only=True, trust_remote_code=False, token=False)
    tokenizer = transformers.AutoTokenizer.from_pretrained(source, **opts)
    model = transformers.AutoModelForCausalLM.from_pretrained(
        source, use_safetensors=True, dtype=torch.bfloat16, **opts
    ).eval()
    config = transformers.GenerationConfig(
        max_new_tokens=LIMIT,
        do_sample=False,
        eos_token_id=tokenizer.eos_token_id,
        pad_token_id=tokenizer.pad_token_id or tokenizer.eos_token_id,
    )
    with path.open("x", encoding="utf-8") as log, torch.inference_mode():

        def emit(kind, **fields):
            print(
                json.dumps(
                    dict(kind=kind, time=datetime.now(timezone.utc).isoformat(), **fields),
                    sort_keys=True,
                ),
                file=log,
                flush=True,
            )

        for case in cases():
            attempt = start(key, case)
            emit("start", **attempt)
            before = perf_counter()
            try:
                batch = tokenizer.apply_chat_template(
                    [dict(role="user", content=prompt(case))],
                    enable_thinking=False,
                    add_generation_prompt=True,
                    return_tensors="pt",
                    return_dict=True,
                )
                count = batch["input_ids"].shape[1]
                output = model.generate(
                    **batch, generation_config=config, use_model_defaults=False
                )[0, count:]
                ended = output[-1].item() == tokenizer.eos_token_id
                text = tokenizer.decode(
                    output[:-1] if ended else output, clean_up_tokenization_spaces=False
                )
                emit(
                    "finish",
                    id=attempt["id"],
                    reply=text,
                    eos=ended,
                    input_tokens=count,
                    generated_tokens=len(output),
                    seconds=perf_counter() - before,
                )
            except Exception as exc:
                emit(
                    "error",
                    id=attempt["id"],
                    error=type(exc).__name__,
                    seconds=perf_counter() - before,
                )
                raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", choices=MODELS_90, required=True)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    run(args.run, args.output)
