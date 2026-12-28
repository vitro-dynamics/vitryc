"""One offline CPU tool-use smoke test. See docs/Qwen-agent.md for cache setup."""

import json
import os
from pathlib import Path
import re

from vitryc import Observer, probe, replay

MODEL = "Qwen/Qwen3-0.6B"
REVISION = "c1899de289a04d12100db370d81485cdf75e47ca"
CACHE = Path.home() / ".cache" / "argus" / MODEL.split("/")[1] / REVISION
FILES = {
    "config.json": "660db3b73d788119c04535e48cf9be5f55bc3100841a718637ae695b442f27dd",
    "generation_config.json": "2325da0f15bb848e018c5ae071b7943332e9f871d6b60e2ed22ca97d4cb993d2",
    "model.safetensors": "f47f71177f32bcd101b7573ec9171e6a57f4f4d31148d38e382306f42996874b",
    "tokenizer.json": "aeb13307a71acd8fe81861d94ad54ab689df773318809eed3cbe794b4492dae4",
    "tokenizer_config.json": "d5d09f07b48c3086c508b30d1c9114bd1189145b74e982a265350c923acd8101",
}
LIMIT = 96
TOOL = {
    "type": "function",
    "function": {
        "name": "lookup_order",
        "description": "Look up the tracking code for an order.",
        "parameters": {
            "type": "object",
            "properties": {"order_id": {"type": "string"}},
            "required": ["order_id"],
            "additionalProperties": False,
        },
    },
}


def lookup_order(*, order_id):
    return {"tracking_code": {"A17": "CEDAR-82"}[order_id]}


def unique_keys(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("Duplicate JSON key")
    return obj


def parse_call(text):
    match = re.fullmatch(r"<tool_call>(.*?)</tool_call>", text.strip(), re.DOTALL)
    if not match:
        return None
    try:
        call = json.loads(match[1], object_pairs_hook=unique_keys)
    except (ValueError, RecursionError):
        return None
    # Equality against the entire string-only fixture rejects extra keys, types and tools.
    if call == {"name": "lookup_order", "arguments": {"order_id": "A17"}}:
        return call
    return None


def run():
    from hashlib import file_digest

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
    for name, digest in FILES.items():
        with (CACHE / name).open("rb") as stream:
            if file_digest(stream, "sha256").hexdigest() != digest:
                raise ValueError(f"Unexpected bytes in {name}")

    local = dict(local_files_only=True, trust_remote_code=False, token=False)
    tokenizer = transformers.AutoTokenizer.from_pretrained(CACHE, **local)
    model = transformers.AutoModelForCausalLM.from_pretrained(
        CACHE, use_safetensors=True, dtype=torch.float32, **local
    ).eval()
    config = transformers.GenerationConfig(
        max_new_tokens=LIMIT,
        do_sample=False,
        eos_token_id=tokenizer.eos_token_id,
        pad_token_id=tokenizer.pad_token_id,
    )
    messages = [
        {
            "role": "system",
            "content": "Call the order tool once. Then reply with only the tracking code.",
        },
        {"role": "user", "content": "Look up order A17. What is its tracking code?"},
    ]
    observer = Observer("qwen-agent")
    turns = []

    def inputs():
        return tokenizer.apply_chat_template(
            messages,
            tools=[TOOL],
            enable_thinking=False,
            add_generation_prompt=True,
            return_tensors="pt",
            return_dict=True,
        )

    def generate(batch):
        n = batch["input_ids"].shape[1]
        with probe(model, layers=layers, first_only=True) as diagnostics:
            # The checkpoint's generation defaults would otherwise turn sampling back on.
            ids = model.generate(**batch, generation_config=config, use_model_defaults=False)[0, n:]
        metrics = diagnostics.report()
        observer.neural(metrics)
        reports.append(metrics)
        stopped = ids[-1].item() == tokenizer.eos_token_id
        turns.append({"input_tokens": n, "generated_tokens": len(ids), "eos": stopped})
        # Remove only the terminal message delimiter, not embedded special tokens or spaces.
        return tokenizer.decode(ids[:-1] if stopped else ids, clean_up_tokenization_spaces=False)

    first = inputs()
    layers = ["model.layers.0.self_attn.q_proj", "model.layers.27.self_attn.o_proj"]
    reports = []

    contains_code = None
    proposal = generate(first)
    call = parse_call(proposal) if turns[-1]["eos"] else None
    if call is None:
        outcome = "invalid_call" if turns[-1]["eos"] else "truncated_call"
    else:
        result = observer.invoke("lookup-1", "lookup_order", call["arguments"], lookup_order)
        messages.extend(
            [
                {"role": "assistant", "tool_calls": [{"type": "function", "function": call}]},
                {"role": "tool", "content": json.dumps(result)},
            ]
        )
        answer = generate(inputs())
        if not turns[-1]["eos"]:
            outcome = "truncated_answer"
        elif not answer:
            outcome = "empty_answer"
        else:
            observer.finish(answer.encode("utf-8"))
            contains_code = result["tracking_code"] in answer
            outcome = "exact_match" if answer == result["tracking_code"] else "not_exact"

    live = observer.state()
    trace = json.loads(json.dumps(observer.export()))
    matched = replay(trace, checkpoint=live["checkpoint"]) == live
    return {
        "model": MODEL,
        "revision": REVISION,
        "weights_sha256": FILES["model.safetensors"],
        "torch": torch.__version__,
        "transformers": transformers.__version__,
        "device": str(model.device),
        "dtype": str(model.dtype),
        "threads": torch.get_num_threads(),
        "decoding": "greedy",
        "max_new_tokens": LIMIT,
        "turns": turns,
        "outcome": outcome,
        "contains_tracking_code": contains_code,
        "replay_matches_live": matched,
        "trace": trace,
        "probes": reports,
    }


if __name__ == "__main__":
    report = run()
    print(json.dumps(report, indent=2, allow_nan=False))
    raise SystemExit(
        0 if report["outcome"] == "exact_match" and report["replay_matches_live"] else 1
    )
