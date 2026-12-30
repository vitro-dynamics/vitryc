"""Single-site residual intervention, with paired controls in the same forward pass."""

from base64 import b64encode
from datetime import datetime, timezone
import json
from time import perf_counter

from vitryc.execution import ExecutionStore, trace
from .capture import load
from .protocol import digest
from .snapshots import catalog, verify


def _vectors(tensor):
    import torch

    return [
        b64encode(row.numpy().tobytes()).decode("ascii")
        for row in tensor.contiguous().view(torch.uint8)
    ]


def measure(tokenizer, model, head, block, rows):
    import torch

    batch = tokenizer.apply_chat_template(
        [[{"role": "user", "content": row["prompt"]}] for row in rows],
        enable_thinking=False,
        add_generation_prompt=True,
        padding=True,
        return_tensors="pt",
        return_dict=True,
    )
    ids, mask = batch.input_ids, batch.attention_mask
    if ids.shape[1] > 512 or not mask[:, -1].all():
        raise ValueError("Invalid prompt length or padding")
    positions = []
    donors = []
    for i, row in enumerate(rows):
        if row["variant"] == "withheld":
            positions.append(ids.shape[1] - 1)
            donors.append(i)
            continue
        donor = i + 1 if row["id"].endswith("/0") else i - 1
        diff = (ids[i] != ids[donor]).nonzero().flatten().tolist()
        if (
            len(diff) != 1
            or not torch.equal(mask[i], mask[donor])
            or not mask[i, diff[0]]
            or diff[0] >= ids.shape[1] - 1
        ):
            raise ValueError("Expected one aligned claim-token change: " + row["id"])
        positions.append(diff[0])
        donors.append(donor)

    observed = {}

    def patch(module, args, hidden):
        if observed:
            raise ValueError("Intervention block called twice")
        changed = hidden.clone()
        for i, row in enumerate(rows):
            j, pos = donors[i], positions[i]
            variant = row["variant"]
            if variant == "identity":
                changed[i, pos] = hidden[i, pos]
            elif variant == "site":
                changed[i, pos] = hidden[j, pos]
            elif variant in ("complement", "full"):
                changed[i] = hidden[j]
                if variant == "complement":
                    changed[i, pos] = hidden[i, pos]
        where = (torch.arange(len(rows)), torch.tensor(positions))
        observed["before"] = _vectors(hidden[where])
        observed["after"] = _vectors(changed[where])
        return changed

    with torch.inference_mode():
        hook = model.layers[block].register_forward_hook(patch)
        try:
            last = model(**batch, use_cache=False).last_hidden_state[:, -1]
        finally:
            hook.remove()
        z = last.float() @ head.T
        if not torch.isfinite(z).all() or not observed:
            raise ValueError("Invalid measurement")
        logits = z.tolist()
        final = _vectors(last)
    return [
        dict(
            id=r["id"],
            tokens=ids[i].tolist(),
            mask=mask[i].tolist(),
            position=positions[i],
            before=observed["before"][i],
            after=observed["after"][i],
            final=final[i],
            logits=logits[i],
        )
        for i, r in enumerate(rows)
    ]


def capture(plan, pin, checkpoint, repetition, output):
    import torch
    import transformers

    output.mkdir(mode=0o700)
    spec = catalog()[pin]
    verified = verify(checkpoint, pin)
    torch.manual_seed(0)
    torch.use_deterministic_algorithms(True)
    tokenizer, model, head = load(checkpoint, 6, "cpu")
    block = len(model.layers) // 2 - 1
    meta = dict(
        plan=digest(plan),
        pin=verified,
        model=spec["model"],
        revision=spec["revision"],
        repetition=repetition,
        block=block,
        layers=len(model.layers),
        width=head.shape[1],
        torch=str(torch.__version__),
        transformers=transformers.__version__,
        label_ids=[tokenizer.encode(s, add_special_tokens=False)[0] for s in "ABC"],
    )
    (output / "run.json").write_text(json.dumps(meta, indent=2) + "\n")
    store = ExecutionStore(output / "trace.sqlite")
    try:
        with (
            (output / "attempts.jsonl").open("x") as f,
            trace("registry", store=store, metadata=meta) as session,
        ):

            def emit(kind, case_id, **extra):
                event = dict(
                    kind=kind, time=datetime.now(timezone.utc).isoformat(), id=case_id, **extra
                )
                print(json.dumps(event, allow_nan=False), file=f, flush=True)

            def forward(rows):
                start = perf_counter()
                results = measure(tokenizer, model, head, block, rows)
                seconds = perf_counter() - start
                for result in results:
                    emit("finish", result["id"], measurement=result, batch_seconds=seconds)
                return results

            for split, rows in plan["batches"].items():
                for row in rows:
                    emit(
                        "start",
                        row["id"],
                        case=digest(row),
                        model=spec["model"],
                        variant=row["variant"],
                        repetition=repetition,
                        limit=512,
                    )
                try:
                    session.step(
                        split,
                        forward,
                        fn_args=(rows,),
                        kind="model",
                        effect="read",
                        model=spec["model"],
                    )
                except Exception as exc:
                    for row in rows:
                        emit("error", row["id"], reason=type(exc).__name__)
                    raise
    finally:
        store.close()
    return meta
