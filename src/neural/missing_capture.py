"""Capture the missingness contrast before looking at downstream readouts."""

from datetime import datetime, timezone
import json
from time import perf_counter

from vitryc.execution import ExecutionStore, trace
from .capture import load
from .protocol import digest
from .residual import _vectors
from .snapshots import catalog, verify


def _measure(tokenizer, model, head, block, rows, direction, *, fit):
    import torch

    batch = tokenizer.apply_chat_template(
        [[{"role": "user", "content": row["prompt"]}] for row in rows],
        enable_thinking=False,
        add_generation_prompt=True,
        padding=True,
        return_tensors="pt",
        return_dict=True,
    )
    if batch.input_ids.shape[1] > 512 or not batch.attention_mask[:, -2:].all():
        raise ValueError("Invalid prompt length or padding")
    snapshots = {}

    def early(module, args, h):
        snapshots["early"] = h[:, -1].clone()

    def edit(module, args, h):
        snapshots["last"] = h[:, -1].clone()
        snapshots["previous"] = h[:, -2].clone()
        if direction is not None:
            h = h.clone()
            edits = {
                "add": direction,
                "subtract": -direction,
                "rotated": direction.roll(1),
                "previous": direction,
            }
            for i, row in enumerate(rows):
                arm = row["arm"]
                if arm != "native":
                    pos = -2 if arm == "previous" else -1
                    h[i, pos] = h[i, pos].float() + edits[arm]
        snapshots["edited_last"] = h[:, -1].clone()
        snapshots["edited_previous"] = h[:, -2].clone()
        return h

    with torch.inference_mode():
        first = model.layers[0].register_forward_hook(early)
        mid = model.layers[block].register_forward_hook(edit)
        try:
            last = model(**batch, use_cache=False).last_hidden_state[:, -1]
        finally:
            first.remove()
            mid.remove()
        scores = last.float() @ head.T
        if not torch.isfinite(scores).all():
            raise ValueError("Nonfinite scores")
        snapshots["final"] = last
        vectors = {k: _vectors(x) for k, x in snapshots.items()}
        result = [
            dict(
                id=r["id"],
                tokens=batch.input_ids[i].tolist(),
                mask=batch.attention_mask[i].tolist(),
                logits=scores[i].tolist(),
                **{k: vs[i] for k, vs in vectors.items()},
            )
            for i, r in enumerate(rows)
        ]
        if fit:
            hidden = torch.tensor([r["value"] is None for r in rows])
            x = snapshots["last"].float()
            direction = x[hidden].mean(0) - x[~hidden].mean(0)
        return result, direction


def capture(plan, pin, output, checkpoint):
    import torch
    import transformers

    output.mkdir(mode=0o700)
    verified = verify(checkpoint, pin)
    torch.manual_seed(0)
    torch.use_deterministic_algorithms(True)
    tokenizer, model, head = load(checkpoint, 6, "cpu")
    block = len(model.layers) // 2 - 1
    spec = catalog()[pin]
    meta = dict(
        repetition=1,
        plan=digest(plan),
        pin=verified,
        model=spec["model"],
        revision=spec["revision"],
        block=block,
        layers=len(model.layers),
        width=head.shape[1],
        torch=str(torch.__version__),
        transformers=transformers.__version__,
        label_ids=[tokenizer.encode(s, add_special_tokens=False)[0] for s in "ABC"],
    )
    (output / "run.json").write_text(json.dumps(meta, indent=2) + "\n")
    direction = None
    db = ExecutionStore(output / "trace.sqlite")
    try:
        with (
            (output / "attempts.jsonl").open("x") as f,
            trace(plan["protocol"], store=db, metadata=meta) as session,
        ):

            def emit(kind, key, **fields):
                print(
                    json.dumps(
                        dict(
                            kind=kind, id=key, time=datetime.now(timezone.utc).isoformat(), **fields
                        ),
                        allow_nan=False,
                    ),
                    file=f,
                    flush=True,
                )

            def forward(rows):
                nonlocal direction
                t = perf_counter()
                try:
                    results, direction = _measure(
                        tokenizer, model, head, block, rows, direction, fit=split == "fit"
                    )
                    elapsed = perf_counter() - t
                except Exception as exc:
                    for row in rows:
                        emit("error", row["id"], reason=type(exc).__name__)
                    raise
                for obs in results:
                    emit("finish", obs["id"], measurement=obs, batch_seconds=elapsed)
                return results

            for split, rows in plan["batches"].items():
                for row in rows:
                    emit(
                        "start",
                        row["id"],
                        case=digest(row),
                        model=spec["model"],
                        variant=row["arm"],
                        repetition=1,
                        limit=512,
                    )
                session.step(
                    split,
                    forward,
                    fn_args=(rows,),
                    kind="model",
                    effect="read",
                    model=spec["model"],
                )
                if split == "fit":
                    (output / "direction.json").write_text(
                        json.dumps(direction.tolist(), allow_nan=False)
                    )
    finally:
        db.close()
    return meta
