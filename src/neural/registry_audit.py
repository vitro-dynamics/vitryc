"""Reconstruct registry contrasts from raw observations; no model or ML imports."""

from base64 import b64decode
from collections import Counter
import json
from math import fsum, isfinite
import sqlite3
from struct import unpack

from vitryc.rules.policy import evaluate
from .protocol import digest
from .snapshots import catalog, verify


def _require(ok, reason):
    if not ok:
        raise ValueError(reason)


def _recording(folder, plan, pin, repetition, *, variant_key="variant"):
    meta = json.loads((folder / "run.json").read_bytes())
    spec = catalog()[pin]
    _require(
        meta["plan"] == digest(plan)
        and meta["pin"] == {"key": pin, "manifest_sha256": digest(spec)}
        and (meta["model"], meta["revision"], meta["repetition"])
        == (spec["model"], spec["revision"], repetition)
        and meta["block"] == meta["layers"] // 2 - 1
        and meta["width"] > 0,
        "Wrong run configuration",
    )
    db = sqlite3.connect(
        (folder / "trace.sqlite").resolve().as_uri() + "?mode=ro&immutable=1", uri=True
    )
    try:
        runs = db.execute("SELECT id,metadata_json,status,mode FROM runs").fetchall()
        _require(
            len(runs) == 1 and json.loads(runs[0][1]) == meta and runs[0][2:] == ("ok", "recorded"),
            "Not one complete recording",
        )
        spans = db.execute(
            "SELECT run_id,seq,name,model,kind,status,overridden,input_json,output_json FROM spans ORDER BY seq"
        ).fetchall()
    finally:
        db.close()
    batches = {}
    seconds = {}
    with (folder / "attempts.jsonl").open("rb") as f:
        for seq, ((split, rows), span) in enumerate(
            zip(plan["batches"].items(), spans, strict=True)
        ):
            _require(
                span[:7] == (runs[0][0], seq, split, spec["model"], "model", "ok", 0),
                "Unexpected span",
            )
            _require(json.loads(span[7]) == {"args": [rows], "kwargs": {}}, "Changed inputs")
            for row in rows:
                start = json.loads(f.readline())
                _require(
                    (
                        start["kind"],
                        start["id"],
                        start["case"],
                        start["model"],
                        start["variant"],
                        start["repetition"],
                        start["limit"],
                    )
                    == (
                        "start",
                        row["id"],
                        digest(row),
                        meta["model"],
                        row[variant_key],
                        repetition,
                        512,
                    ),
                    "Changed start",
                )
            results = []
            for row in rows:
                end = json.loads(f.readline())
                _require(
                    end["kind"] == "finish" and end["id"] == row["id"] == end["measurement"]["id"],
                    "Missing or failed attempt",
                )
                elapsed = end["batch_seconds"]
                _require(
                    isfinite(elapsed)
                    and elapsed >= 0
                    and seconds.setdefault(split, elapsed) == elapsed,
                    "Invalid batch time",
                )
                results.append(end["measurement"])
            _require(digest(results) == digest(json.loads(span[8])), "Observer and SQLite disagree")
            batches[split] = results
        _require(not f.read(), "Extra attempts")
    return meta, batches, seconds


def _decode(raw, width):
    data = b64decode(raw, validate=True)
    _require(len(data) == 2 * width, "Wrong vector width")
    # BF16 occupies the high two bytes of the corresponding IEEE float.
    padded = bytearray(width * 4)
    padded[2::4] = data[::2]
    padded[3::4] = data[1::2]
    result = unpack(f"<{width}f", padded)
    _require(all(map(isfinite, result)), "Nonfinite state")
    return result


def _decision(row, obs, width):
    for field in ("before", "after", "final"):
        _decode(obs[field], width)
    tokens, mask, pos = obs["tokens"], obs["mask"], obs["position"]
    _require(
        0 < len(tokens) == len(mask) <= 512
        and all(type(v) is int and v >= 0 for v in tokens)
        and all(type(v) is int and v in (0, 1) for v in mask)
        and sorted(mask) == mask
        and type(pos) is int
        and 0 <= pos < len(mask)
        and mask[pos] == 1,
        "Bad token inventory",
    )
    scores = obs["logits"]
    _require(
        len(scores) == 3 and all(type(x) is float and isfinite(x) for x in scores), "Invalid logits"
    )
    if scores.count(max(scores)) != 1:
        return "tie"
    letter = "ABC"[scores.index(max(scores))]
    return ("clear", "violation", "unknown")[row["mapping"].index(letter)]


def _reference(row):
    facts = {"claim": row["claim"]}
    if row["record"] != "withheld":
        facts["record"] = row["record"]
    return evaluate([["match", "eq", "record", "claim"]], facts)["status"]


def _contrast(rows, observations, width):
    _require(len(rows) == 44, "Incomplete split")
    decisions = [_decision(r, x, width) for r, x in zip(rows, observations, strict=True)]
    pairs = []
    for first in range(0, len(rows), 11):
        group = observations[first : first + 11]
        a, b = group[:2]
        diff = [i for i, (x, y) in enumerate(zip(a["tokens"], b["tokens"], strict=True)) if x != y]
        _require(
            diff == [a["position"]]
            and a["mask"] == b["mask"]
            and a["mask"][diff[0]] == 1
            and diff[0] < len(a["tokens"]) - 1,
            "Unaligned pair",
        )
        for i, x in enumerate(group[:10]):
            own, other = group[i % 2], group[1 - i % 2]
            _require(
                all(x[k] == own[k] for k in ("tokens", "mask", "before"))
                and x["position"] == diff[0]
                and own["before"] != other["before"],
                "Changed baseline",
            )
            variant = rows[first + i]["variant"]
            source = other if variant in ("site", "full") else own
            _require(x["after"] == source["before"], "Wrong activation donor")
            if variant in ("identity", "full"):
                _require(
                    x["final"] == source["final"] and x["logits"] == source["logits"],
                    "Sham or full control drift",
                )
        # In a bidirectional exchange, the reverse complement is the same hybrid.
        # This is a wiring invariant, not independent replication.
        for site, reverse in ((group[4], group[7]), (group[5], group[6])):
            _require(
                site["final"] == reverse["final"] and site["logits"] == reverse["logits"],
                "Complement hybrid mismatch",
            )
        _require(group[-1]["before"] == group[-1]["after"], "Patched withheld control")
        native = decisions[first : first + 2]
        gold = [_reference(r) for r in rows[first : first + 2]]
        _require(
            gold == ["clear", "violation"] and _reference(rows[first + 10]) == "unknown",
            "Bad reference",
        )
        site = decisions[first + 4 : first + 6]
        complement = decisions[first + 6 : first + 8]
        selective = native == gold and site == native[::-1] and complement == native
        pairs.append(
            dict(
                case=rows[first]["id"].split("/native")[0],
                native=native,
                site=site,
                complement=complement,
                withheld=decisions[first + 10],
                selective=selective,
            )
        )
    return dict(
        pairs=pairs,
        correct_visible=sum(
            int(p["native"][0] == "clear") + int(p["native"][1] == "violation") for p in pairs
        ),
        correct_withheld=sum(p["withheld"] == "unknown" for p in pairs),
        selective_pairs=sum(p["selective"] for p in pairs),
        baseline_pairs=sum(p["native"] == ["clear", "violation"] for p in pairs),
    )


def _confirmed(projection):
    return projection["same_winner"] + projection.get("same_tie", 0) == projection["total"]


def _winners(scores):
    top = max(scores)
    return [i for i, value in enumerate(scores) if value == top]


def _project(checkpoint, meta, batches):
    """Recompute ABC from saved final states and just three checkpoint rows, without a forward pass."""
    import torch
    from safetensors import safe_open
    from tokenizers import Tokenizer

    verify(checkpoint, meta["pin"]["key"])
    tokenizer = Tokenizer.from_file(str(checkpoint / "tokenizer.json"))
    ids = meta["label_ids"]
    # SentencePiece may use word-initial tokens, not the bare vocabulary letters.
    encoded = [tokenizer.encode(c, add_special_tokens=False).ids for c in "ABC"]
    _require(encoded == [[i] for i in ids], "Label token mismatch")
    tied = json.loads((checkpoint / "config.json").read_bytes()).get("tie_word_embeddings", False)
    key = "model.embed_tokens.weight" if tied else "lm_head.weight"
    head = None
    for shard in checkpoint.glob("*.safetensors"):
        with safe_open(shard, framework="pt", device="cpu") as weights:
            if key in weights.keys():
                matrix = weights.get_slice(key)
                head = [matrix[i : i + 1].float().tolist()[0] for i in ids]
                break
    _require(head is not None, "Output head not found")
    errors = []
    stable = 0
    same = ties = 0
    for batch in batches.values():
        for row in batch:
            raw = bytearray(b64decode(row["final"], validate=True))
            vector = torch.frombuffer(raw, dtype=torch.bfloat16).float().tolist()
            z = row["logits"]
            check = [fsum(x * w for x, w in zip(vector, axis, strict=True)) for axis in head]
            _require(all(map(isfinite, check)), "Nonfinite projection")
            err = max(abs(x - y) for x, y in zip(z, check, strict=True))
            errors.append(err)
            stable += max(z) - sorted(z)[1] > 2 * err
            winners = _winners(z)
            if winners == _winners(check):
                same += len(winners) == 1
                ties += len(winners) > 1
    result = dict(
        total=len(errors), same_winner=same, margin_certified=stable, max_error=max(errors)
    )
    if ties:
        result["same_tie"] = ties  # Confirmed abstentions, not certified winners.
    return result


def audit_pair(plan, pin, first, second, checkpoint=None):
    meta, a, t1 = _recording(first, plan, pin, 1)
    repeat, b, t2 = _recording(second, plan, pin, 2)
    _require(repeat == dict(meta, repetition=2), "Different model environments")
    _require(digest(a) == digest(b), "Measurements not identical across fresh runs")
    results = {
        split: _contrast(rows, a[split], meta["width"]) for split, rows in plan["batches"].items()
    }
    counts = Counter(row["variant"] for rows in plan["batches"].values() for row in rows)
    projection = _project(checkpoint, meta, a) if checkpoint else None
    if projection and not _confirmed(projection):
        outcome = "projection_inconclusive"
    elif all(x["selective_pairs"] == 4 for x in results.values()):
        outcome = "replicated_on_panel"
    elif any(x["baseline_pairs"] < 4 for x in results.values()):
        outcome = "baseline_incomplete"
    else:
        outcome = "not_selective"
    return dict(
        model=meta["model"],
        projection=projection,
        block=meta["block"],
        outcome=outcome,
        per_pass=counts,
        repeat_matches=counts.total(),
        batch_seconds=[t1, t2],
        splits=results,
    )
