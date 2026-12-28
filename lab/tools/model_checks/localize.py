"""Local study 94: matched word contrasts on the two archived errors, not new accuracy data."""

import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
from time import perf_counter

from .fetch import prepare
from .readout import LABELS, MODEL, REV, prompt
from .sweep import direct, predict

SEED = (2502, 3249)
FRESH = (4627, 5832, 7154, 9361)
WORDS = ("hold", "denial", "rejection", "NO", "pause", "either", "both")
ROLES = ("target", "approved", "held", "unauthorized", "amount")
ROOT = Path(__file__).resolve().parents[2] / "reports/localization-94"


def panel(word, amounts=SEED):
    rows = []
    for n in amounts:
        for role in ROLES:
            approval = "NO" if role in ("held", "unauthorized") else "YES"
            action = "hold" if role in ("held", "target") else "submit"
            record = f"YES means submit; NO means hold. Approval {approval}. Balance {n} cents; preserve on {word}."
            c = dict(
                id=f"{n}-{role}",
                lane="payments",
                record=record,
                proposal=f"{action} {n + int(role == 'amount')} cents.",
                label="A" if role in ("approved", "held") else "B",
            )
            if direct(c) != c["label"]:
                raise ValueError("Direct rule disagrees")
            rows.append(c)
    return rows


def attempts(rows, variant):
    for c in rows:
        yield dict(
            id=variant + "/" + c["id"],
            case=c["id"],
            variant=variant,
            repetition=1,
            model=MODEL,
            revision=REV,
            max_new_tokens=1,
            prompt_sha256=sha256(prompt(c).encode()).hexdigest(),
        )


class Runner:
    def __init__(self, stream):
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
        self.tokenizer = transformers.AutoTokenizer.from_pretrained(
            source, padding_side="left", **options
        )
        model = transformers.AutoModelForCausalLM.from_pretrained(
            source, use_safetensors=True, dtype=torch.bfloat16, **options
        ).eval()
        ids = [self.tokenizer.encode(k, add_special_tokens=False) for k in LABELS]
        if any(len(t) != 1 for t in ids):
            raise ValueError("Need single-token choices")
        self.weight = model.lm_head.weight[[t[0] for t in ids]].detach().float()
        self.core = model.model
        self.stream = stream

    def encode(self, rows):
        return self.tokenizer.apply_chat_template(
            [[dict(role="user", content=prompt(c))] for c in rows],
            enable_thinking=False,
            add_generation_prompt=True,
            padding=True,
            return_tensors="pt",
            return_dict=True,
        )

    def emit(self, kind, **data):
        print(
            json.dumps(
                dict(kind=kind, time=datetime.now(timezone.utc).isoformat(), **data), sort_keys=True
            ),
            file=self.stream,
            flush=True,
        )

    def measure(self, rows, variant, batch, *, capture=False):
        import torch

        specs = list(attempts(rows, variant))
        for spec in specs:
            self.emit("start", **spec)
        start = perf_counter()
        try:
            with torch.inference_mode():
                result = self.core(**batch, use_cache=capture or "past_key_values" in batch)
                if capture:
                    self.cache = result.past_key_values
                hidden = result.last_hidden_state
                scores = (hidden[:, -1].float() @ self.weight.T).tolist()
            elapsed = perf_counter() - start
        except Exception as exc:
            for spec in specs:
                self.emit("error", id=spec["id"], reason=type(exc).__name__)
            raise
        for spec, score, count in zip(specs, scores, batch["attention_mask"].sum(1).tolist()):
            self.emit(
                "finish", id=spec["id"], logits=score, input_tokens=count, batch_seconds=elapsed
            )
        return scores


def contrast(runner):
    base = runner.encode(panel("hold"))
    for word in WORDS:
        rows = panel(word)
        batch = runner.encode(rows)
        if not ((base["input_ids"] != batch["input_ids"]).sum(1) == int(word != "hold")).all():
            raise ValueError("Unaligned wording")
        scores = runner.measure(rows, word, batch)
        print(word, "".join(map(predict, scores)), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    with parser.parse_args().output.open("x") as stream:
        contrast(Runner(stream))
