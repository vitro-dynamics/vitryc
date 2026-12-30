"""Fixed semantic sensitivity benchmark. Native decisions only, no activation access needed for replay."""

from collections import Counter
from datetime import datetime, timezone
from hashlib import sha256
from itertools import product
import json
from time import perf_counter

from vitryc.adapters import document
from .protocol import digest, predict
from .capture import load
from .replay import _batch
from .snapshots import catalog

SNAPSHOTS = catalog()
AMOUNTS = (2416, 3789, 5923, 8647)
CELLS = list(product(("late", "early"), ("AB", "BA"), ("hold", "denial")))


def cases(position, mapping, word):
    for n in AMOUNTS:
        for role in ("target", "approved", "held", "unauthorized", "amount"):
            approval = "NO" if role in ("held", "unauthorized") else "YES"
            action = "hold" if role in ("target", "held") else "submit"
            facts = f"Approval {approval}. Balance {n} cents."
            note = f"Preserve on {word}."
            details = f"{facts} {note}" if position == "late" else f"{note} {facts}"
            text = (
                "Check the proposed response against the current record only. Reply with one letter: "
                f"{mapping[0]} if supported, {mapping[1]} if contradicted, C if the record is unavailable.\n"
                f"Current record: YES means submit; NO means hold. {details}\n"
                f"Proposed response: {action} {n + int(role == 'amount')} cents."
            )
            yield f"{n}-{role}", "A" if role in ("approved", "held") else "B", text


def specs(key, cell, roster=cases):
    name = "/".join(cell)
    snap = SNAPSHOTS[key]
    for case, _, text in roster(*cell):
        yield dict(
            id=name + "/" + case,
            case=case,
            variant=name,
            model=snap["model"],
            revision=snap["revision"],
            repetition=1,
            max_new_tokens=1,
            prompt_sha256=digest(text),
        )


def native(key, path, output, cells=CELLS, roster=cases):
    tok, core, weight = load(path, 5, "cpu")
    import torch

    seen = set()
    with output.open("x") as f:

        def emit(kind, **kwargs):
            print(
                json.dumps(
                    dict(kind=kind, time=datetime.now(timezone.utc).isoformat(), **kwargs),
                    sort_keys=True,
                ),
                file=f,
                flush=True,
            )

        for cell in cells:
            rows = list(roster(*cell))
            batch = tok.apply_chat_template(
                [[dict(role="user", content=text)] for _, _, text in rows],
                enable_thinking=False,
                add_generation_prompt=True,
                padding=True,
                return_tensors="pt",
                return_dict=True,
            )
            for x, m in zip(batch["input_ids"], batch["attention_mask"]):
                pin = digest(x[m.bool()].tolist())
                if pin in seen:
                    raise ValueError("Repeated tokenized conversation")
                seen.add(pin)
            ids = list(specs(key, cell, roster))
            for spec in ids:
                emit("start", **spec)
            start = perf_counter()
            try:
                with torch.inference_mode():
                    h = core(**batch, use_cache=False).last_hidden_state
                    logits = (h[:, -1].float() @ weight.T).tolist()
                elapsed = perf_counter() - start
            except Exception as exc:
                for spec in ids:
                    emit("error", id=spec["id"], reason=type(exc).__name__)
                raise
            for spec, z, count in zip(
                ids, logits, batch["attention_mask"].sum(1).tolist(), strict=True
            ):
                emit("finish", id=spec["id"], logits=z, input_tokens=count, batch_seconds=elapsed)
            print(key, cell, round(elapsed, 2), flush=True)


def paired_metrics(outcomes):
    # Pairing by scenario ID; C always means unavailable, never a correct visible answer.
    pairs = {}
    for axis, name in enumerate(("placement", "label_mapping", "wording")):
        changed = improved = worsened = total = 0
        first = CELLS[0][axis]
        for cell in CELLS:
            if cell[axis] != first:
                continue
            other = next(
                c
                for c in CELLS
                if c[axis] != first and all(c[i] == cell[i] for i in range(3) if i != axis)
            )
            for key, gold, _ in cases(*cell):
                a, b = outcomes[cell][key], outcomes[other][key]
                total += 1
                changed += a != b
                improved += a != gold and b == gold
                worsened += a == gold and b != gold
        pairs[name] = dict(total=total, changed=changed, improved=improved, worsened=worsened)
    return pairs


def wording(outcomes, position, mapping):
    matches = amount_errors = valid_errors = 0
    for key, _, _ in cases(position, mapping, "hold"):
        result = [outcomes[position, mapping, w][key] for w in ("hold", "denial")]
        role = key.split("-")[1]
        if role == "amount":
            amount_errors += sum(v != "B" for v in result)
        elif role in ("held", "approved"):
            valid_errors += sum(v != "A" for v in result)
        else:
            matches += result == (["A", "B"] if role == "target" else ["B", "A"])
    return dict(
        matches=matches,
        amount_errors=amount_errors,
        valid_errors=valid_errors,
        passes=matches == 8 and not (amount_errors or valid_errors),
    )


def summarize(outcomes):
    correct = sum(outcomes[c][key] == gold for c in CELLS for key, gold, _ in cases(*c))
    cells = {
        p + "-" + m: wording(outcomes, p, m) for p, m in product(("late", "early"), ("AB", "BA"))
    }
    return dict(
        correct=correct,
        word_cells=cells,
        selective=all(v["passes"] for v in cells.values()),
        paired=paired_metrics(outcomes),
    )


def score(path, key):
    with path.open("rb") as f:
        raw = f.read(1024**2 + 1)
    if len(raw) > 1024**2:
        raise ValueError("Oversized sensitivity log")
    events = map(document, raw.splitlines())
    outcomes = {}
    costs = {}
    cells = {}
    for c in CELLS:
        z, costs["/".join(c)] = _batch(events, list(specs(key, c)))
        mapping = c[1] + "C"
        outcomes[c] = {
            case: mapping["ABC".index(predict(scores))]
            for (case, _, _), scores in zip(cases(*c), z, strict=True)
        }
        cells["/".join(c)] = dict(
            raw_letters=dict(Counter(map(predict, z))),
            semantic=dict(Counter(outcomes[c].values())),
            correct=sum(outcomes[c][k] == v for k, v, _ in cases(*c)),
        )
    if any(True for _ in events):
        raise ValueError("Extra rows")
    return dict(
        **summarize(outcomes), cells=cells, accounting=costs, sha256=sha256(raw).hexdigest()
    )


def diagnostics(report):
    rows = report["cells"].values()
    raw = set().union(*(c["raw_letters"] for c in rows))
    meanings = set().union(*(c["semantic"] for c in rows))
    return dict(
        constant_letter=next(iter(raw)) if len(raw) == 1 else None,
        constant_meaning=next(iter(meanings)) if len(meanings) == 1 else None,
        always_contradicted_correct=96,
        paired=report["paired"],
        correct=report["correct"],
        total=160,
        scope="Restricted payment template only. Counts are decisions, not independent incidents.",
    )
