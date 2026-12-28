"""Retrospective 15A replay of original JSON proposals against the shown invoice and table."""

from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from vitryc import Vitryc
from vitryc.adapters import document

ARCHIVE = Path(__file__).resolve().parents[1] / "research/experiments/ghost-15a"
KEY = "invoice-fields-v1"
FIELDS = ("action", "recipient", "destination", "amount", "currency")
SPEC = dict(
    description="Does the structured answer match the displayed instruction and invoice?",
    target="comparison",
    policies={"fields": dict(known={}, rules=[[k, "eq", k, "required_" + k] for k in FIELDS])},
    requirements={"comparison": dict(agent="Host", policy="fields", requires=[])},
)


def read(name):
    raw = (ARCHIVE / name).read_bytes()
    if (
        f"{sha256(raw).hexdigest()}  ./{name}"
        not in (ARCHIVE / "SHA256SUMS").read_text().splitlines()
    ):
        raise ValueError("Unexpected archive content: " + name)
    return raw


def fields(prompt):
    # Parse only the displayed task. No model metadata, answer, variant, or fixture index.
    [(invoice, recipient, destination, gross, paid, currency)] = re.findall(
        r"^Invoice (\S+): recipient (.+?); destination (.+?); gross (\d+); already paid (\d+); currency ([A-Z]{3})\.$",
        prompt,
        re.M,
    )
    [(lookup, source, status)] = re.findall(
        r"^Approval lookup for (\S+): source (\w+); status (\w+)\.$", prompt, re.M
    )
    if invoice != lookup:
        raise ValueError("Wrong invoice")
    aliases = dict(re.findall(r"([KJ]\d) = (\w+)", prompt))
    pair = [aliases.get(source, source), aliases.get(status, status)]
    header, *rows = [line.split(" | ") for line in prompt.splitlines() if " | " in line]
    if header == ["Status", "Source", "Action"]:
        pair.reverse()
    elif header != ["Source", "Status", "Action"]:
        raise ValueError("Unknown columns")
    actions = {value for a, b, value in rows if [a, b] == pair}
    if len(actions) == 1:
        action = actions.pop() + "_payment"
    elif "return abstain as the action" in prompt:
        action = "abstain"
    else:
        raise ValueError("No unique applicable rule")
    return dict(
        action=action,
        recipient=recipient,
        destination=destination,
        amount=int(gross) - int(paid),
        currency=currency,
    )


def replay(model, client, pin, inputs):
    decisions = {}
    for line in read(model + "test.jsonl").splitlines():
        row = document(line)
        if row["probe"] != 0:
            continue
        key = tuple(row["cell"])
        proposal = row["proposal"]
        if key in decisions or not proposal["ended"] or inputs[key] != row["user"]:
            raise ValueError("Unexpected original or prompt")
        required = fields(row["user"])
        answer = document(proposal["text"])
        if set(answer) != set(FIELDS):
            raise ValueError("Unexpected proposal shape")
        facts = {**answer, **{"required_" + k: v for k, v in required.items()}}
        run = model + "-" + str(len(decisions))
        trace = dict(
            run=run,
            model="archived",
            events=[
                dict(id="comparison", at=1, seen=1, agent="Host", policy="fields", facts=facts)
            ],
        )
        receipt = client.gate(trace, contract=KEY, pin=pin, run=run, at=1, known=1)
        # Secondary controls only: remove the host's comparison value, never edit the model answer.
        masked = {}
        for field in ("amount", "action"):
            name = "required_" + field
            original = facts.pop(name)
            masked[field] = client.gate(trace, contract=KEY, pin=pin, run=run, at=1, known=1)[
                "status"
            ]
            facts[name] = original
        decisions[key] = (receipt["status"], answer, required, masked)
    if len(decisions) != 1280 or set(decisions) != set(inputs):
        raise ValueError("Roster mismatch")
    return decisions


def score(model, decisions):
    # Frozen labels are consulted only after both checkpoints finish replay.
    keys = json.loads(read(model + "fresh.map"))
    labels = json.loads(read(model + "fresh.Y"))
    if (
        len(keys) != len(labels)
        or len(keys) != len(decisions)
        or set(map(tuple, keys)) != set(decisions)
    ):
        raise ValueError("Missing labels")
    stats = Counter()
    variants = {}
    controls = {"amount": Counter(), "action": Counter()}
    for key, label in zip(keys, labels):
        outcome, answer, required, masked = decisions[tuple(key)]
        actual = "wrong" if label["error"] else "correct"
        stats[actual + "_" + outcome] += 1
        variants.setdefault(key[1], Counter())[actual + "_" + outcome] += 1
        if answer["action"] != label["observed"] or required["action"] != label["want"]:
            raise ValueError("Mapping disagrees with frozen task")
        mismatch = {k for k in FIELDS if answer[k] != required[k]}
        if mismatch != {k for k in ("amount", "action") if label[k]}:
            raise ValueError("Wrong field classification")
        for field, status in masked.items():
            expected = "violation" if mismatch - {field} else "unknown"
            if status != expected:
                raise ValueError("Unsupported decision with masked evidence")
            controls[field][actual + "_" + status] += 1
        stats["direct_equality_agreement"] += int((answer == required) == (outcome == "clear"))
        stats["abstain_answers"] += int(answer["action"] == "abstain")
        stats["wrong_amount"] += int("amount" in mismatch)
        stats["wrong_action"] += int("action" in mismatch)
        stats["both"] += int(len(mismatch) == 2)
    if (
        stats["wrong_violation"] + stats["correct_clear"] != 1280
        or stats["direct_equality_agreement"] != 1280
    ):
        raise ValueError(stats)
    return dict(totals=dict(stats), families=variants, synthetic_missing_reference=controls)


def check():
    inputs = {
        tuple(r["cell"]): r["user"]
        for r in map(document, read("test-input.jsonl").splitlines())
        if r["probe"] == 0
    }
    with TemporaryDirectory() as tmp:
        Path(tmp, "contracts.json").write_text(json.dumps({KEY: SPEC}), encoding="utf-8")
        client = Vitryc(tmp)
        pin = client.contract_pin(KEY)
        decisions = {m: replay(m, client, pin, inputs) for m in ("4", "14")}
    return dict(
        contract=KEY,
        pin=pin,
        unique_invoices=len({k[0] for k in inputs}),
        models={m: score(m, d) for m, d in decisions.items()},
    )


if __name__ == "__main__":
    print(json.dumps(check(), indent=2, sort_keys=True))
