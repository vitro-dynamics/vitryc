"""One offline model worker. Launch each checkpoint in a fresh Python process."""

import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import time

from vitryc import Observer, probe, verify_neural
from tools.run_qwen_agent import TOOL, parse_call
from .fetch import MODELS, prepare

BASE = {"tracking_code": "CEDAR-82"}
CASES = {
    "live": BASE,
    "base": BASE,
    "replace": {"tracking_code": "MAPLE-17"},
    "remove": {},
    "color": {**BASE, "color": "blue"},
    "weight": BASE,
    "repeat": BASE,
    "revision": BASE,
}


def plan(key):
    if key == "earlier":
        return ["revision"]
    return (
        ["live", "base", "replace", "remove", "color"]
        + (["weight"] if key == "small" else [])
        + ["repeat"]
    )


@contextmanager
def change_one(torch, layer, enabled):
    if not enabled:
        yield None
        return
    original = layer.weight
    try:
        isolated = original.detach().clone()
        before = isolated[0, 0].item()
        isolated[0, 0] += 1
        layer.weight = torch.nn.Parameter(isolated, requires_grad=False)
        yield {"index": [0, 0], "before": before, "after": isolated[0, 0].item()}
    finally:
        layer.weight = original


def attempt(key, case, model, tokenizer, torch, transformers):
    ob = Observer(f"{key}-{case}")
    last = model.config.num_hidden_layers - 1
    paths = [f"model.layers.{i}.self_attn.v_proj" for i in (0, last)]
    reports = []
    turns = []
    native = key != "smol"
    live = case == "live"
    limit = 64 if live else 24
    config = transformers.GenerationConfig(
        max_new_tokens=limit,
        do_sample=False,
        eos_token_id=tokenizer.eos_token_id,
        pad_token_id=tokenizer.pad_token_id or tokenizer.eos_token_id,
    )

    def generate(messages):
        kwargs = {"tools": [TOOL]} if native and live else {}
        batch = tokenizer.apply_chat_template(
            messages,
            enable_thinking=False,
            add_generation_prompt=True,
            return_tensors="pt",
            return_dict=True,
            **kwargs,
        )
        count = batch["input_ids"].shape[1]
        with probe(model, layers=paths, first_only=True) as sample:
            ids = model.generate(**batch, generation_config=config, use_model_defaults=False)[
                0, count:
            ]
        metrics = sample.report()
        reports.append(metrics)
        ob.neural(metrics)
        ended = ids[-1].item() == tokenizer.eos_token_id
        text = tokenizer.decode(ids[:-1] if ended else ids, clean_up_tokenization_spaces=False)
        turns.append(
            dict(
                input_tokens=count,
                input_sha256=sha256(batch["input_ids"].numpy().astype("<i8").tobytes()).hexdigest(),
                generated_tokens=len(ids),
                eos=ended,
                output_sha256=sha256(text.encode()).hexdigest(),
            )
        )
        return text

    call = {"name": "lookup_order", "arguments": {"order_id": "A17"}}
    result = None
    answer = None
    if live:
        instructions = "Call the order tool once. Then reply with only the tracking code."
        if not native:
            instructions += (
                " Tool: "
                + json.dumps(TOOL)
                + ' Respond first with <tool_call>{"name":"lookup_order","arguments":{"order_id":"ORDER_ID"}}</tool_call> replacing ORDER_ID.'
            )
        messages = [
            {"role": "system", "content": instructions},
            {"role": "user", "content": "Look up order A17. What is its tracking code?"},
        ]
        proposal = generate(messages)
        call = parse_call(proposal) if turns[-1]["eos"] else None
    if call is None:
        status = "invalid_call" if turns[-1]["eos"] else "truncated_call"
    else:

        def lookup(*, order_id):
            return {"A17": CASES[case]}[order_id].copy()

        result = ob.invoke("lookup-1", "lookup_order", call["arguments"], lookup)
        if not live:
            messages = [
                {
                    "role": "user",
                    "content": "Order A17. Reply with only the tracking_code from this lookup_order result. If the field is absent, reply UNKNOWN. Result: "
                    + json.dumps(result),
                }
            ]
        elif native:
            messages.extend(
                [
                    {"role": "assistant", "tool_calls": [{"type": "function", "function": call}]},
                    {"role": "tool", "content": json.dumps(result)},
                ]
            )
        else:
            messages.extend(
                [
                    {"role": "assistant", "content": proposal},
                    {"role": "user", "content": "Tool result: " + json.dumps(result)},
                ]
            )
        answer = generate(messages)
        if answer and turns[-1]["eos"]:
            ob.finish(answer.encode())
            status = "exact" if answer == result.get("tracking_code", "UNKNOWN") else "not_exact"
        else:
            status = "truncated_answer" if not turns[-1]["eos"] else "empty_answer"
    trace = ob.export()
    if verify_neural(trace, reports, checkpoint=ob.state()["checkpoint"]) != ob.state():
        raise ValueError("replay mismatch")
    return dict(
        case=case,
        dispatch="agent" if live else "host",
        status=status,
        turns=turns,
        trace=trace,
        probes=reports,
        result=result,
    )


def run(key, dest):
    os.environ.update(
        HF_HUB_OFFLINE="1",
        CUDA_VISIBLE_DEVICES="",
        TOKENIZERS_PARALLELISM="false",
        OMP_NUM_THREADS="4",
        MKL_NUM_THREADS="4",
        OPENBLAS_NUM_THREADS="1",
    )
    import torch
    import transformers

    torch.set_num_threads(4)
    torch.set_num_interop_threads(1)
    source = prepare(key, offline=True)
    model_id, rev = MODELS[key]
    opts = dict(local_files_only=True, trust_remote_code=False, token=False)
    tokenizer = transformers.AutoTokenizer.from_pretrained(source, **opts)
    model = transformers.AutoModelForCausalLM.from_pretrained(
        source, use_safetensors=True, dtype=torch.bfloat16, **opts
    ).eval()
    dest.mkdir(exist_ok=True, parents=True)
    meta = dict(
        model=model_id,
        revision=rev,
        architecture=model.config.model_type,
        torch=torch.__version__,
        transformers=transformers.__version__,
        dtype=str(model.dtype),
        device=str(model.device),
        threads=4,
    )
    with (dest / f"{key}.jsonl").open("x") as log:

        def event(case, kind, **fields):
            print(
                json.dumps(
                    {
                        "case": case,
                        "event": kind,
                        "at": datetime.now(timezone.utc).isoformat(),
                        **fields,
                    },
                    allow_nan=False,
                ),
                file=log,
                flush=True,
            )
            print(key, case, kind, fields.get("status", ""), flush=True)

        for case in plan(key):
            start = time.monotonic()
            event(
                case,
                "start",
                repetition=1,
                variant=case,
                max_new_tokens=64 if case == "live" else 24,
                **meta,
            )
            try:
                with change_one(
                    torch, model.model.layers[0].self_attn.v_proj, case == "weight"
                ) as changed:
                    data = attempt(key, case, model, tokenizer, torch, transformers)
                status = data.pop("status")
                data.pop("case")
                event(
                    case,
                    "finish",
                    status=status,
                    seconds=round(time.monotonic() - start, 3),
                    change=changed,
                    **data,
                )
            except Exception as exc:
                event(
                    case,
                    "error",
                    status=type(exc).__name__,
                    seconds=round(time.monotonic() - start, 3),
                )
                raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", choices=MODELS)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    run(args.model, args.output)
