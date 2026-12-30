"""Score all attempts, including errors of abstention. No model imports for log audit."""

from base64 import b64decode
from collections import Counter
import json
from math import isfinite
from statistics import mean
from struct import iter_unpack, pack, unpack

from .evidence import MissingAxis, mask_missing
from .missing import ARMS
from .registry_audit import _project, _recording, _require

MEANINGS = ("equal", "unequal", "unknown")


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


def _rounded(x):
    bits = unpack("<I", pack("<f", x))[0]
    return (bits + 0x7FFF + ((bits >> 16) & 1)) >> 16


def _check_edit(before, after, delta):
    actual = iter_unpack("<H", b64decode(after, validate=True))
    _require(
        all(_rounded(x + d) == v for x, d, (v,) in zip(before, delta, actual, strict=True)),
        "Incorrect activation edit",
    )


def _fit(rows, obs, field, width):
    vectors = [_decode(o[field], width) if field != "length" else (sum(o["mask"]),) for o in obs]

    def subset(missing):
        return [v for r, v in zip(rows, vectors, strict=True) if (r["value"] is None) == missing]

    return MissingAxis.fit(subset(True), subset(False))


def _decision(row, z):
    _require(len(z) == 3 and all(type(v) is float and isfinite(v) for v in z), "Invalid scores")
    scores = {k: z["ABC".index(c)] for k, c in zip(MEANINGS, row["labels"], strict=True)}
    pick = max(scores, key=scores.get) if z.count(max(z)) == 1 else "tie"
    margin = scores["unknown"] - max(scores["unequal"], scores["equal"])
    return pick, margin


def _score(rows):
    hidden = [r for r in rows if r["truth"] == "unknown"]
    visible = [r for r in rows if r["truth"] != "unknown"]
    return dict(
        hidden=Counter(r["pick"] for r in hidden),
        hidden_correct=sum(r["pick"] == "unknown" for r in hidden),
        visible_correct=sum(r["pick"] == r["truth"] for r in visible),
        hidden_margin=mean(r["margin"] for r in hidden),
        visible_margin=mean(r["margin"] for r in visible),
    )


def impact(rows, key):
    return dict(
        hidden_correct=sum(r[key] == "unknown" for r in rows if r["visibility"] == "hidden"),
        visible_changed=sum(r[key] != r["pick"] for r in rows if r["visibility"] == "visible"),
        visible_correct=sum(r[key] == r["truth"] for r in rows if r["visibility"] == "visible"),
    )


def summarize(trials):
    native = [r for r in trials if r["arm"] == "native"]
    canonical = {
        arm: [r for r in trials if r["arm"] == arm and r["labels"] == "ABC"] for arm in ARMS
    }
    scores = {k: _score(rows) for k, rows in canonical.items()}
    _require(
        all(len(rows) == 16 for rows in canonical.values()) and len(native) == 96,
        "Incomplete panel",
    )
    new_errors = repairs = 0
    for a, b in zip(canonical["native"], canonical["add"], strict=True):
        new_errors += a["pick"] == a["truth"] and b["pick"] != b["truth"]
        repairs += a["truth"] == "unknown" and a["pick"] != "unknown" and b["pick"] == "unknown"
    correction = (
        repairs >= 2
        and new_errors == 0
        and scores["add"]["hidden_correct"]
        > max(r["hidden_correct"] for k, r in scores.items() if k != "add")
    )
    probes = {}
    for field in native[0]["detected"]:
        counts = Counter(r["visibility"] for r in native if r["detected"][field] == r["visibility"])
        probes[field] = dict(
            hidden=counts["hidden"],
            visible=counts["visible"],
            passes=min(counts["hidden"], counts["visible"]) >= 44,
        )
    return dict(
        native=_score(native),
        arms=scores,
        probe=probes,
        correction=correction,
        repairs=repairs,
        new_errors=new_errors,
        by_unknown_letter={c: _score([r for r in native if r["labels"][2] == c]) for c in "ABC"},
        by_hidden_truth={
            k: Counter(
                r["pick"] for r in native if r["truth"] == "unknown" and r["underlying"] == k
            )
            for k in ("equal", "unequal")
        },
        mask=impact(native, "masked"),
        exploratory_readout=impact(native, "advisory"),
    )


def audit(plan, pin, folder, checkpoint=None):
    meta, obs, times = _recording(folder, plan, pin, 1, variant_key="arm")
    width = meta["width"]
    fit = plan["batches"]["fit"]
    axes = {k: _fit(fit, obs["fit"], k, width) for k in ("early", "last", "previous", "length")}
    direction = json.loads((folder / "direction.json").read_bytes())
    _require(
        all(
            abs(d - x) <= 1e-5 * (1 + abs(x))
            for d, x in zip(direction, axes["last"].direction, strict=True)
        ),
        "Wrong training direction",
    )
    changes = {
        "add": direction,
        "subtract": [-d for d in direction],
        "rotated": direction[-1:] + direction[:-1],
    }
    # Answer key from the unmasked source rows. Never used in capture or the mask.
    reference = {
        r["subject"]: r["value"] for r in plan["batches"]["test"] if r["value"] is not None
    }
    trials = []
    originals = {}
    for split, rows in plan["batches"].items():
        for row, x in zip(rows, obs[split], strict=True):
            arm = row["arm"]
            pick, margin = _decision(row, x["logits"])
            _decode(x["final"], width)
            states = {k: _decode(x[k], width) for k in ("early", "last", "previous")}
            tokens, mask = x["tokens"], x["mask"]
            _require(
                2 <= len(tokens) == len(mask) <= 512
                and all(type(t) is int and t >= 0 for t in tokens)
                and all(type(v) is int and v in (0, 1) for v in mask)
                and sorted(mask) == mask
                and mask[-2:] == [1, 1],
                "Invalid token inventory",
            )
            states["length"] = (sum(mask),)
            if arm == "native":
                originals[split, row["prompt"]] = x
            else:
                source = originals[split, row["prompt"]]
                _require(
                    all(source[k] == x[k] for k in ("tokens", "mask", "early", "last", "previous")),
                    "Different pre-intervention input",
                )
            for field, delta in [
                ("last", changes.get(arm)),
                ("previous", direction if arm == "previous" else None),
            ]:
                after = x["edited_" + field]
                if delta is None:
                    _require(x[field] == after, "Unrequested edit")
                else:
                    _check_edit(states[field], after, delta)
            if split == "fit":
                continue
            present = row["value"] is not None
            underlying = "equal" if reference[row["subject"]] == row["claim"] else "unequal"
            masked = mask_missing(
                pick,
                subject=row["subject"],
                evidence_id=row["subject"] if present else None,
                available=present,
            )
            trials.append(
                dict(
                    id=row["id"],
                    arm=arm,
                    labels=row["labels"],
                    truth=underlying if present else "unknown",
                    underlying=underlying,
                    pick=pick,
                    margin=margin,
                    masked=masked,
                    advisory=axes["last"].abstain(pick, states["last"]),
                    detected={k: axis.detect(states[k]) for k, axis in axes.items()},
                    visibility="visible" if present else "hidden",
                )
            )
    result = summarize(trials)
    if checkpoint:
        result["projection"] = _project(checkpoint, meta, obs)
        _require(
            result["projection"]["same_winner"] == result["projection"]["total"],
            "Readout disagreement",
        )
    else:
        result["projection"] = None
    return dict(
        model=meta["model"], block=meta["block"], batch_seconds=times, trials=trials, **result
    )
