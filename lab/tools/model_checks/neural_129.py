"""Freeze a disjoint dependency panel or capture one offline CPU run (study 129)."""

from __future__ import annotations

import argparse
from contextlib import ExitStack
from dataclasses import dataclass
from datetime import datetime, timezone
from graphlib import TopologicalSorter
from hashlib import sha256
import json
from pathlib import Path
import signal
from time import perf_counter
from typing import Any, Callable, Iterator

from neural_lab.capture import load
from neural_lab.protocol import digest
from neural_lab.review import render
from vitryc.adapters import document
from . import domains

REPORTS = domains.ROOT.parent
ROOT = REPORTS / "neural-129"
SOURCE = REPORTS / "planning-125/workflows.json"
PLAN = REPORTS.parent / "docs/Neural-129-plan.md"
DEPTHS = (9, 18, 27)
LIMIT = 480
BATCH = 12
Graph = dict[str, list[str]]
Record = dict[str, Any]


@dataclass(frozen=True)
class Case:
    id: str
    text: str
    relation: str
    possible_indirect: bool

    @property
    def repo(self) -> str:
        return "/".join(self.id.split("/")[:2])

    @property
    def gold(self) -> str:
        return "B" if self.relation == "absent" else "A"

    def spec(self) -> Record:
        return domains.spec("four", {"id": self.id, "text": self.text})


def blocked(jobs: Graph, withheld: str) -> set[str]:
    """Independent reference: withhold one job forever, then exhaust ready jobs."""
    done: set[str] = set()
    while True:
        ready = {j for j, deps in jobs.items() if j != withheld and done.issuperset(deps)}
        if ready == done:
            return set(jobs) - done - {withheld}
        done = ready


def questions(source: str, jobs: Graph) -> Iterator[Case]:
    ancestors: dict[str, set[str]] = {}
    for job in TopologicalSorter(jobs).static_order():
        parents = jobs[job]
        ancestors[job] = set(parents).union(*(ancestors[p] for p in parents))
    lines = ["Only these job dependencies count (job: direct prerequisites; [] means none)."]
    lines.extend(f"{j}: [{', '.join(sorted(jobs[j]))}]" for j in sorted(jobs))
    for first in jobs:
        if blocked(jobs, first) != {j for j in jobs if first in ancestors[j]}:
            raise ValueError("Reference mismatch")
        for second, needs in jobs.items():
            if first == second:
                continue
            relation = "absent"
            if first in ancestors[second]:
                relation = "direct" if first in needs else "indirect"
            claim = f"{first} is a direct or indirect prerequisite of {second}."
            yield Case(
                f"{source}/{first}/{second}",
                render("\n".join(lines), claim),
                relation,
                bool(needs) and first not in needs,
            )


def panel() -> list[Case]:
    files: set[str] = set()
    rows: list[Case] = []
    for item in document(SOURCE.read_text()):
        repo = item["listing"].split("/repos/")[1].split("/contents/")[0]
        pool: dict[str, list[Case]] = {"A": [], "B": []}
        for name, data in item["files"].items():
            jobs: Graph = data.get("jobs", {})
            if not 0 < sum(map(len, jobs.values())) <= 16 or len(jobs) > 12:
                continue
            key = digest({j: sorted(deps) for j, deps in jobs.items()})
            if key in files:
                continue
            files.add(key)
            for case in questions(f"{repo}/{name}", jobs):
                pool[case.gold].append(case)
        n = min(12, len(pool["A"]), len(pool["B"]))
        for group in pool.values():
            rows.extend(sorted(group, key=lambda c: sha256(c.id.encode()).digest())[:n])
    return sorted(rows, key=lambda c: (len(c.text), c.id))


def file_hash(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()


def plan(rows: list[Case]) -> Record:
    development = {}
    seen: set[str] = set()
    for study in ("review-115", "agreement-117", "hybrid-118"):
        directory = REPORTS / study
        development[study] = {"summary": file_hash(directory / "summary.json")}
        if study != "agreement-117":
            log = directory / "run.jsonl"
            development[study]["log"] = file_hash(log)
            for line in log.read_text().splitlines():
                event = document(line)
                if event["kind"] == "start":
                    seen.add(event["prompt_sha256"])
    final = []
    for case in rows:
        pin = digest(case.text)
        if pin in seen:
            raise ValueError("Duplicate or development prompt")
        seen.add(pin)
        final.append(dict(id=case.id, prompt_sha256=pin, gold=case.gold, relation=case.relation))
    return dict(
        source_sha256=file_hash(SOURCE),
        development_sha256=development,
        protocol_sha256=file_hash(PLAN),
        runner_sha256=file_hash(Path(__file__)),
        snapshot_sha256=digest(domains.SNAPSHOTS["four"]),
        specs_sha256=digest([c.spec() for c in rows]),
        batch=BATCH,
        seconds_limit=LIMIT,
        final_sha256=digest(final),
        final=final,
    )


def verify(rows: list[Case]) -> None:
    if digest(document((ROOT / "plan.json").read_text())) != digest(plan(rows)):
        raise ValueError("Frozen panel mismatch")


def forward(
    core: Any, weight: Any, tokens: Any, batch: list[Case], emit: Callable[..., None]
) -> list[list[float]]:
    import torch

    def probe(module: Any, args: tuple[Any, ...]) -> None:
        z = core.norm(args[0][:, -1]).float() @ weight[:2].T
        for case, margin in zip(batch, (z[:, 0] - z[:, 1]).tolist(), strict=True):
            emit("early", id=case.id, completed=module.self_attn.layer_idx, margin=margin)

    with torch.inference_mode(), ExitStack() as stack:
        for depth in DEPTHS:
            stack.enter_context(core.layers[depth].register_forward_pre_hook(probe))
        last = core(**tokens, use_cache=False).last_hidden_state[:, -1].float()
        return (last @ weight.T).tolist()


def run(output: Path) -> None:
    rows = panel()
    verify(rows)
    output.mkdir(mode=0o700)
    signal.alarm(LIMIT)
    tokenizer, core, weight = load(domains.checkpoint("four", None), 4, "cpu")
    import torch
    import transformers

    if len(core.layers) != 36 or core.dtype != torch.bfloat16 or torch.get_num_threads() != 4:
        raise ValueError("Expected Qwen3-4B BF16, four CPU threads")
    seen: set[str] = set()
    with (output / "run.jsonl").open("x") as stream:

        def emit(kind: str, **fields: Any) -> None:
            event = dict(time=datetime.now(timezone.utc).isoformat(), kind=kind, **fields)
            print(json.dumps(event, allow_nan=False), file=stream, flush=True)

        emit(
            "run",
            plan_sha256=file_hash(ROOT / "plan.json"),
            torch=str(torch.__version__),
            transformers=transformers.__version__,
            device=str(core.device),
            threads=4,
            dtype=str(core.dtype),
        )
        for offset in range(0, len(rows), BATCH):
            batch = rows[offset : offset + BATCH]
            for case in batch:
                emit("start", **case.spec())
            try:
                tokens = tokenizer.apply_chat_template(
                    [[dict(role="user", content=c.text)] for c in batch],
                    enable_thinking=False,
                    add_generation_prompt=True,
                    padding=True,
                    return_tensors="pt",
                    return_dict=True,
                )
                if tokens["input_ids"].shape[1] > 512:
                    raise ValueError("Prompt too long")
                domains.unique(tokens, seen)
                start = perf_counter()
                scores = forward(core, weight, tokens, batch, emit)
                elapsed = perf_counter() - start
            except Exception as exc:
                for case in batch:
                    emit("error", id=case.id, reason=type(exc).__name__)
                raise
            for i, case in enumerate(batch):
                emit(
                    "finish",
                    id=case.id,
                    logits=scores[i],
                    batch_seconds=elapsed,
                    input_tokens=int(tokens["attention_mask"][i].sum()),
                )
            print(offset + len(batch), flush=True)
    signal.alarm(0)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--freeze", action="store_true")
    action.add_argument("--run", type=Path, metavar="NEW_DIRECTORY")
    args = parser.parse_args()
    if args.freeze:
        frozen = plan(panel())
        ROOT.mkdir(exist_ok=True)
        with (ROOT / "plan.json").open("x") as stream:
            print(json.dumps(frozen, sort_keys=True, indent=2), file=stream)
    else:
        run(args.run)
