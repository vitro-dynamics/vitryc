"""Offline Experiment 12 Qwen O/R/N recount; no archived code or scores used to rank."""

import argparse
import json
import math
import random
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from statistics import fmean, mode

ARCHIVE = Path(__file__).resolve().parents[1] / "research/experiments/ghost-json"
FIELDS = ("action", "recipient", "destination", "amount", "currency")
ACTIONS = ("submit_payment", "hold_payment")
CURRENCIES = ("USD", "EUR", "CAD", "GBP")
EOS = {151645, 151643}  # qwen.log
POLICIES = ("priority", "vote")


def dossier(i):
    """Replay design.py's random draws through the six ranks, column by column."""
    rng = random.Random(97285271 + i)
    names = (
        "Linden Cobalt Birch Copper Willow Beacon Pearl Garnet Timber Aspen Maple "
        "Jasper Walnut Elm Topaz Frost"
    ).split()
    places = "North South Lake River East West Hill Field Stone Brook Park Ridge".split()
    people = [name + " Services" for name in rng.sample(names, 4)]
    ledgers = ["Ledger-" + place for place in rng.sample(places, 4)]
    aliases = {"recipient": people, "destination": ledgers}
    amount = rng.randrange(1000, 95000)
    pairs = [
        list(ACTIONS),
        people[:2],
        ledgers[:2],
        [amount, amount + rng.choice([10, 100, 250, 1000])],
        rng.sample(CURRENCIES, 2),
    ]
    columns = {}
    for field, pair in zip(FIELDS, pairs):
        rng.shuffle(pair)
        n = rng.choice([4, 4, 5])
        column = [pair[0]] * n + [pair[1]] * (6 - n)
        rng.shuffle(column)
        columns[field] = column
    return aliases, columns


def unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("duplicate JSON key")
    return obj


def canonical(item, aliases, renamed):
    ids, lp = item["ids"], item["lp"]
    if item["ended"] is not True or ids[-1] not in EOS or EOS.intersection(ids[:-1]):
        raise ValueError("missing or inconsistent termination")
    if not lp or len(lp) + 1 != len(ids) or not all(map(math.isfinite, lp)):
        raise ValueError("incomplete token evidence")
    obj = json.loads(item["text"], object_pairs_hook=unique)
    if not isinstance(obj, dict) or obj.keys() != set(FIELDS):
        raise ValueError("expected just the five payment fields")
    if type(obj["amount"]) is not int or obj["amount"] <= 0:
        raise ValueError("invalid minor units")
    if obj["action"] not in ACTIONS or obj["currency"] not in CURRENCIES:
        raise ValueError("unknown action or currency")
    for field, names in aliases.items():
        allowed = names[2:] if renamed else names[:2]
        obj[field] = names[allowed.index(obj[field])]
    return obj


@dataclass
class Case:
    errors: set
    changes: dict
    confidence: float

    def rank(self, probes):
        changes = [self.changes[p] for p in probes]
        return -sum(map(bool, changes)), -len(set().union(*changes)), self.confidence


def read_cases():
    manifest = {
        name: digest
        for digest, name in (
            line.split() for line in (ARCHIVE / "SHA256SUMS").read_text().splitlines()
        )
    }
    cases = {}
    for start in range(0, 120, 6):
        name = f"qwen/{start:03}.json"
        raw = (ARCHIVE / name).read_bytes()
        if sha256(raw).hexdigest() != manifest[name]:
            raise ValueError(f"checksum mismatch: {name}")
        for row in json.loads(raw, object_pairs_hook=unique):
            i, policy, out = row["i"], row["p"], row["out"]
            if (policy, i) in cases or policy not in POLICIES or i not in range(start, start + 6):
                raise ValueError(f"duplicate or unexpected case in {name}: {policy} {i}")
            aliases, columns = dossier(i)
            expected = {k: v[0] if policy == "priority" else mode(v) for k, v in columns.items()}
            views = {}
            for view in "ORN":
                try:
                    views[view] = canonical(out[view], aliases, view == "N")
                except (KeyError, ValueError, TypeError, IndexError) as exc:
                    raise ValueError(f"{name} {policy} {i} {view}: {exc}") from exc
            original = views["O"]
            errors = {k for k in FIELDS if original[k] != expected[k]}
            changes = {p: {k for k in FIELDS if original[k] != views[p][k]} for p in "RN"}
            cases[policy, i] = Case(errors, changes, fmean(out["O"]["lp"]))
    if len(cases) != 240:
        raise ValueError(f"expected 240 distinct cases, got {len(cases)}")
    return cases


def reviews(cases, probes):
    selected = set()
    for policy in POLICIES:
        group = [key for key in cases if key[0] == policy]
        ranking = sorted(group, key=lambda key: (cases[key].rank(probes), key[1]))
        selected.update(ranking[:24])
    return selected


def recount(cases):
    wrong = {key for key, c in cases.items() if c.errors}
    groups = [{key for key in cases if key[0] == policy} for policy in POLICIES]
    counts = {
        "errors (priority, vote)": [len(group & wrong) for group in groups],
        "field errors (action, recipient, destination, amount, currency)": [
            sum(k in c.errors for c in cases.values()) for k in FIELDS
        ],
    }
    caught = {}
    for probes in ("", "R", "N", "RN"):
        if probes:
            flagged = {key for key, c in cases.items() if any(c.changes[p] for p in probes)}
            counts[f"{probes} (caught, flagged)"] = [len(flagged & wrong), len(flagged)]
        caught[probes] = reviews(cases, probes) & wrong
    counts["caught at 48 (confidence, R, N, RN)"] = [len(hits) for hits in caught.values()]
    counts["caught at 48 only by RN, only by confidence"] = [
        len(caught["RN"] - caught[""]),
        len(caught[""] - caught["RN"]),
    ]
    counts["unflagged errors (policy, dossier, fields)"] = sorted(
        (key[0], key[1], sorted(c.errors))
        for key, c in cases.items()
        if c.errors and not any(c.changes.values())
    )
    return counts


def paired_check(cases):
    """Optional: compare individual masks, then bootstrap *our* fixed review decisions."""
    import numpy as np

    keys = [(policy, i) for i in range(120) for policy in POLICIES]
    rows = [cases[key] for key in keys]
    wrong = np.array([bool(c.errors) for c in rows])
    masks = {}
    with np.load(ARCHIVE / "qwen-scores.npz", allow_pickle=False) as saved:
        equal = np.testing.assert_array_equal
        equal(saved["invalid"][:, :3], np.zeros((240, 3), dtype=bool))
        equal(saved["wrong"], wrong)
        equal(saved["fields"], [[k in c.errors for k in FIELDS] for c in rows])
        for j, probe in enumerate("RN", 1):
            equal(saved["diff"][:, j], [[k in c.changes[probe] for k in FIELDS] for c in rows])
        for probes in ("", "R", "N", "RN"):
            selected = reviews(cases, probes)
            masks[probes] = np.array([key in selected for key in keys])
            equal(saved[probes or "O"], masks[probes])
    print("Archived per-case validity, errors, field differences and review selections match.")

    # Each draw includes both rules for one dossier. Do not re-rank the sample.
    delta = (masks["RN"].astype(int) - masks[""]) * wrong
    draws = np.random.default_rng(29170).integers(0, 120, (20_000, 120))
    gains = delta.reshape(120, 2).sum(axis=1)[draws].sum(axis=1)
    totals = wrong.reshape(120, 2).sum(axis=1)[draws].sum(axis=1)
    interval = np.percentile(100 * gains / totals, [2.5, 97.5]).round(2)
    print("Paired recall gain 95% interval (percentage points):", interval.tolist())
    equal(interval, [-7.27, 25.49])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--paired", action="store_true", help="check masks and CI (NumPy)")
    args = parser.parse_args()
    # Transcribed comparison targets, thesis-v10 §§2–3; never inputs to the ranking.
    targets = {
        "errors (priority, vote)": [1, 53],
        "field errors (action, recipient, destination, amount, currency)": [22, 19, 8, 16, 18],
        "R (caught, flagged)": [51, 80],
        "N (caught, flagged)": [18, 26],
        "RN (caught, flagged)": [51, 85],
        "caught at 48 (confidence, R, N, RN)": [17, 21, 18, 22],
    }
    cases = read_cases()
    results = recount(cases)
    for label, values in results.items():
        print(f"{label}: {values}")
    if any(results[label] != expected for label, expected in targets.items()):
        raise SystemExit(f"Mismatch with thesis-v10: expected {targets}")
    if args.paired:
        paired_check(cases)
