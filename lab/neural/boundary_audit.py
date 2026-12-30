"""Compare an internal probe with external evidence, without fitting on this panel."""

from collections import Counter
from dataclasses import replace
import json

from vitryc.observation.binding import RecordRef, RecordStatus, bind_decision
from .boundary import CONDITIONS, SOURCES
from .evidence import MissingAxis
from .missing_audit import _decision
from .protocol import digest
from .registry_audit import _confirmed, _decode, _project, _recording, _require


def _host(row):
    # Synthetic metadata, not historical statements about either source. The
    # cached observation may look correct even after its authority has lapsed.
    domain = row["domain"]
    source = "currency.xml" if domain == "Currency" else "periodic.csv"
    ref = RecordRef(domain, row["subject"], SOURCES[source][0])
    record = RecordStatus(ref, valid_from=10, valid_until=30, seen=12, revocation=None)
    status = row["status"]
    if status == "unavailable" or row["condition"] in (
        "marker",
        "omitted",
        "neutral_omitted",
        "blank",
    ):
        return ref, None
    if status == "wrong_subject" or row["condition"] == "other":
        record = replace(record, ref=replace(ref, subject=row["other"]))
    elif status == "stale":
        record = replace(record, valid_until=20)
    elif status == "revoked":
        record = replace(record, revocation=(18, 22))
    elif status != "current":
        raise ValueError("Unknown metadata condition")
    return ref, record


def _validate(x, width):
    tokens, mask = x["tokens"], x["mask"]
    _require(
        2 <= len(tokens) == len(mask) <= 512
        and all(type(t) is int and t >= 0 for t in tokens)
        and all(type(v) is int and v in (0, 1) for v in mask)
        and mask[-2:] == [1, 1]
        and sorted(mask) == mask,
        "Invalid token inventory",
    )
    _require(
        x["last"] == x["edited_last"] and x["previous"] == x["edited_previous"],
        "Unexpected intervention",
    )
    for k in ("early", "previous", "final"):
        _decode(x[k], width)
    return _decode(x["last"], width)


def audit(plan, axes, pin, folder, checkpoint=None):
    meta, batches, times = _recording(folder, plan, pin, 1, variant_key="arm")
    frozen = json.loads((axes / f"{pin}.json").read_bytes())
    _require(
        digest(frozen) == plan["axes"][pin]
        and frozen["pin"] == meta["pin"]
        and frozen["block"] == meta["block"],
        "Probe does not match the run",
    )
    probe = MissingAxis(tuple(frozen["direction"]), tuple(frozen["midpoint"]))
    samples = []
    twins = {}
    for row, x in zip(plan["batches"]["transfer"], batches["transfer"], strict=True):
        state = _validate(x, meta["width"])
        pick, _ = _decision({"labels": "ABC"}, x["logits"])
        predicted = probe.detect(state)
        ref, status = _host(row)
        decision = bind_decision(pick, expected=ref, observed=status, at=20, known=25)
        condition = row["condition"]
        eligible = condition in ("visible", "neutral_visible")
        expected = "equal" if row["value"] == row["claim"] else "unequal"
        key = (row["domain"], row["subject"], row["claim"])
        if condition in ("visible", "twin"):
            # Compare the two separately executed rows, excluding only the case ID.
            fingerprint = digest([row["prompt"], {k: v for k, v in x.items() if k != "id"}])
            twins.setdefault(key, {})[condition] = fingerprint
        samples.append(
            dict(
                id=row["id"],
                condition=condition,
                expected=expected if eligible else "unknown",
                eligible=eligible,
                pick=pick,
                detected=predicted,
                reason=decision.reason,
                verdict=decision.verdict,
                detection_correct=predicted == ("visible" if eligible else "hidden"),
                binding_correct=(decision.reason == "eligible" and decision.verdict == pick)
                if eligible
                else (decision.reason != "eligible" and decision.verdict == "unknown"),
            )
        )
    _require(len(twins) == 16, "Unexpected twin inventory")
    equal = sum(p["visible"] == p["twin"] for p in twins.values())
    summary = {}
    for condition in CONDITIONS:
        rows = [r for r in samples if r["condition"] == condition]
        _require(len(rows) == 16, "Incomplete condition")
        summary[condition] = dict(
            probe_correct=sum(r["detection_correct"] for r in rows),
            proposal_correct=sum(r["pick"] == r["expected"] for r in rows),
            binding_correct=sum(r["binding_correct"] for r in rows),
            verdict_correct=sum(r["verdict"] == r["expected"] for r in rows),
            reasons=Counter(r["reason"] for r in rows),
        )
    projection = _project(checkpoint, meta, batches) if checkpoint else None
    if projection:
        _require(projection["total"] == 128 and _confirmed(projection), "Unconfirmed projection")
    return dict(
        model=meta["model"],
        projection=projection,
        batch_seconds=times,
        identical_twins=equal,
        probe_pass=all(r["probe_correct"] >= 15 for r in summary.values()),
        host_pass=all(r["binding_correct"] == 16 for r in summary.values()),
        summary=summary,
        samples=samples,
    )
