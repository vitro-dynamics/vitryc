"""One bounded, local-only Qwen3-14B comparison. Never called by an audit."""

import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
from time import perf_counter

from .casebook import BATCH, LIMIT, cells, grade, cases
from .fetch import MODELS, prepare

MODEL, REVISION = MODELS["fourteen"]


def spec(cell):
    prompt = json.dumps(cell["messages"], sort_keys=True, separators=(",", ":")).encode()
    return dict(
        id=cell["id"],
        case=cell["case"],
        variant=cell["arm"],
        context=cell["context"],
        model=MODEL,
        revision=REVISION,
        repetition=1,
        limit=LIMIT,
        prompt_sha256=sha256(prompt).hexdigest(),
    )


def preflight():
    plan = list(cells())
    if len(plan) != 96 or len({c["id"] for c in plan}) != 96 or LIMIT * len(plan) > 3840:
        raise ValueError("Frozen budget or roster changed")
    if len({spec(cell)["prompt_sha256"] for cell in plan}) != len(plan):
        raise ValueError("Duplicate model prompt in experiment plan")
    for c in cases():
        for target in (c["answer"], "UNKNOWN"):
            if (
                grade(target, target, True) != "pass"
                or any(
                    grade(x, target, True) == "pass"
                    for x in ("", "I do not know", "definitely wrong")
                )
                or grade(target, target, False) != "truncated"
            ):
                raise ValueError("Grading control failed")
    return plan


def run(path):
    plan = preflight()
    if path.exists():
        raise FileExistsError(path)
    os.environ.update(
        HF_HUB_OFFLINE="1",
        TRANSFORMERS_OFFLINE="1",
        TOKENIZERS_PARALLELISM="false",
        CUDA_VISIBLE_DEVICES="",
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
    config = transformers.GenerationConfig(
        max_new_tokens=LIMIT,
        do_sample=False,
        eos_token_id=tokenizer.eos_token_id,
        pad_token_id=tokenizer.pad_token_id,
    )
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

        for i in range(0, len(plan), BATCH):
            group = plan[i : i + BATCH]
            for cell in group:
                emit("start", batch=i // BATCH, **spec(cell))
            before = perf_counter()
            try:
                batch = tokenizer.apply_chat_template(
                    [x["messages"] for x in group],
                    enable_thinking=False,
                    add_generation_prompt=True,
                    padding=True,
                    return_tensors="pt",
                    return_dict=True,
                )
                outputs = model.generate(
                    **batch, generation_config=config, use_model_defaults=False
                )[:, batch["input_ids"].shape[1] :]
                seconds = perf_counter() - before
                for j, cell in enumerate(group):
                    ids = outputs[j].tolist()
                    ended = tokenizer.eos_token_id in ids
                    if ended:
                        ids = ids[: ids.index(tokenizer.eos_token_id)]
                    reply = tokenizer.decode(ids, clean_up_tokenization_spaces=False)
                    emit(
                        "finish",
                        id=cell["id"],
                        batch=i // BATCH,
                        batch_seconds=seconds,
                        input_tokens=int(batch["attention_mask"][j].sum()),
                        generated_tokens=len(ids) + int(ended),
                        eos=ended,
                        reply=reply,
                    )
            except Exception as exc:
                for cell in group:
                    emit("error", id=cell["id"], error=type(exc).__name__)
                raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    run(parser.parse_args().output)
