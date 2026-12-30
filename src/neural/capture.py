"""Local Hugging Face safetensors capture. Imports ML dependencies only on demand."""

from datetime import datetime, timezone
import json
import os
from time import perf_counter

from .cache import exchange_cache, full_pass_cache, prefix_cache, split_prefix
from .protocol import LABELS, SPLITS, attempts, digest, inputs, paired, variants


def load(path, threads, device):
    if not path.is_dir() or not (path / "config.json").is_file():
        raise ValueError("Supply an existing local checkpoint directory")
    os.environ.update(
        HF_HUB_OFFLINE="1",
        TRANSFORMERS_OFFLINE="1",
        HF_HUB_DISABLE_TELEMETRY="1",
        TOKENIZERS_PARALLELISM="false",
    )
    import torch
    import transformers

    torch.set_num_threads(threads)
    torch.set_num_interop_threads(1)
    opts = dict(local_files_only=True, token=False, trust_remote_code=False)
    cfg = transformers.AutoConfig.from_pretrained(path, **opts)
    if cfg.model_type not in ("qwen3", "qwen2", "llama") or getattr(cfg, "sliding_window", None):
        raise ValueError("Require dense Qwen2, Qwen3 or Llama with full causal attention")
    tokenizer = transformers.AutoTokenizer.from_pretrained(path, padding_side="left", **opts)
    if tokenizer.pad_token_id is None:
        tokenizer.pad_token = tokenizer.eos_token
    ids = [tokenizer.encode(k, add_special_tokens=False) for k in LABELS]
    if any(len(t) != 1 for t in ids) or len({t[0] for t in ids}) != 3:
        raise ValueError("Need three distinct one-token choices")
    model = (
        transformers.AutoModelForCausalLM.from_pretrained(
            path, use_safetensors=True, dtype=torch.bfloat16, **opts
        )
        .eval()
        .to(device)
    )
    if model.lm_head.bias is not None:
        raise ValueError("Require unbiased language-model head")
    weight = model.lm_head.weight[[t[0] for t in ids]].detach().float()
    return tokenizer, model.model, weight


def encode(tokenizer, rows, device, seen):
    batch = tokenizer.apply_chat_template(
        [[dict(role="user", content=text)] for _, text in inputs(rows)],
        enable_thinking=False,
        add_generation_prompt=True,
        padding=True,
        return_tensors="pt",
        return_dict=True,
    )
    if batch["input_ids"].shape[1] > 512:
        raise ValueError("Maximum 512 tokens per conversation")
    for tokens, mask in zip(batch["input_ids"], batch["attention_mask"]):
        pin = digest(tokens[mask.bool()].tolist())
        if pin in seen:
            raise ValueError("Tokenized prompt repeated")
        seen.add(pin)
    return batch.to(device), split_prefix(batch)


def measure(model, weight, batch, stop, prefix, indices, full_pass):
    import torch

    with torch.inference_mode():
        if indices is None:
            result = model(**batch, use_cache=True)
            prefix = prefix_cache(result.past_key_values, stop, len(model.layers))
        elif full_pass:
            result = model(
                **batch, past_key_values=full_pass_cache(prefix, indices), use_cache=True
            )
        else:
            cache = exchange_cache(prefix, indices, indices)
            result = model(
                input_ids=batch["input_ids"][:, stop:],
                attention_mask=batch["attention_mask"],
                past_key_values=cache,
                use_cache=True,
            )
        logits = result.last_hidden_state[:, -1].float() @ weight.T
        if not torch.isfinite(logits).all():
            raise ValueError("Nonfinite model outputs")
        return logits.tolist(), prefix


def capture(
    path,
    panel,
    output,
    model_id,
    revision,
    threads=5,
    device="cpu",
    full_pass=False,
    pin=None,
    window=None,
):
    if len(model_id) > 256 or len(revision) > 256:
        raise ValueError("Short model and revision labels required")
    output.mkdir(mode=0o700)
    tokenizer, model, weight = load(path, threads, device)
    import torch
    import transformers

    seen = set()
    batches = {s: encode(tokenizer, panel[s], device, seen) for s in SPLITS}
    meta = dict(
        format="vitryc-open-weights-v1",
        model=model_id,
        revision=revision,
        depth=len(model.layers),
        architecture=model.config.model_type,
        device=device,
        dtype="bfloat16",
        execution="full" if full_pass else "cached",
        torch=torch.__version__,
        transformers=transformers.__version__,
        panel_sha256=digest(panel),
        contrast=panel["contrast"],
        positions={s: t - 1 for s, (_, t) in batches.items()},
    )
    conditions = variants(meta["depth"], window)
    if window is not None:
        meta["window"] = window
    if pin is not None:
        meta["pin"] = pin
    with (output / "run.json").open("x", encoding="utf8") as f:
        print(json.dumps(meta, sort_keys=True, indent=2), file=f)
    with (output / "attempts.jsonl").open("x", encoding="utf8") as f:

        def emit(kind, **fields):
            print(
                json.dumps(
                    dict(kind=kind, time=datetime.now(timezone.utc).isoformat(), **fields),
                    sort_keys=True,
                ),
                file=f,
                flush=True,
            )

        for split, (batch, stop) in batches.items():
            prefix = None
            scores = {}
            counts = batch["attention_mask"].sum(1).tolist()
            for variant, indices in conditions.items():
                specs = list(attempts(meta, panel[split], split, variant))
                for spec in specs:
                    emit("start", **spec)
                start = perf_counter()
                try:
                    scores[variant], prefix = measure(
                        model, weight, batch, stop, prefix, indices, full_pass
                    )
                    elapsed = perf_counter() - start
                except Exception as exc:
                    for spec in specs:
                        emit("error", id=spec["id"], reason=type(exc).__name__)
                    raise
                for spec, z, n in zip(specs, scores[variant], counts, strict=True):
                    emit("finish", id=spec["id"], logits=z, input_tokens=n, batch_seconds=elapsed)
                print(split, variant, len(specs), round(elapsed, 2), "seconds", flush=True)
            paired(panel[split], scores, full_pass=full_pass)
