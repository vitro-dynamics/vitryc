"""29–35: reconstruction, comparison, resource measurements and local inference."""

from collections import Counter
from itertools import product
from math import log, factorial
from statistics import median
from time import perf_counter_ns

from vitryc.rules.policy import evaluate, evaluate_observed, reconcile
from lab.studies.transfer import PILOT, PROFILES, METHODS, compare_profile, event, prices_for, run, worlds


def reconstruct():
    p = PROFILES["27"]
    facts = {**p["known"], **next(worlds(p))}
    authority = {k: {"primary": 1} for k in facts}
    logbook = [event(k, v) for k, v in facts.items()]
    logbook.extend(
        [
            logbook[0],
            event("manifest.order", "unrelated", scope="case-2"),
            event("carrier.shipped_at", 0, source="untrusted"),
        ]
    )
    return {
        "events": logbook,
        "authority": authority,
        "scope": "case-1",
        "forward": reconcile(p["rules"], "case-1", logbook, authority),
        "reverse": reconcile(p["rules"], "case-1", reversed(logbook), authority),
    }


def replay_snapshot(snapshot):
    if snapshot["engine"] != "conjunction-v1":
        raise ValueError("Unsupported evaluator revision")
    return evaluate_observed(snapshot["rules"], snapshot["evidence"])


def revisions():
    p = PROFILES["24"]
    recorded = {
        "engine": "conjunction-v1",
        "rules": p["rules"],
        "model_context": "sim-A",
        "evidence": {**p["known"], **next(worlds(p))},
    }
    active = {
        **recorded,
        "model_context": "sim-B",
        "rules": [[label, "lt" if op == "le" else op, a, b] for label, op, a, b in p["rules"]],
    }
    return {
        "recorded": recorded,
        "active": active,
        "original": replay_snapshot(recorded),
        "current_policy_on_same_facts": replay_snapshot(active),
        "replay": replay_snapshot(recorded),
    }


def minimize():
    p = PROFILES["25"]
    answers = next(worlds(p))
    answers["audit.base_revision"] = 16
    fields = {k: {k: v, k + ".private_note": "fictional note"} for k, v in answers.items()}
    result = run(p, answers, "adaptive", prices_for(p))
    projected = {r["field"]: fields[r["field"]][r["field"]] for r in result["reads"]}
    return {
        "assumes": "The source supports field projection; counts exclude the common known facts.",
        "unfiltered_fields": [name for row in fields.values() for name in row],
        "projected": projected,
        "projected_status": evaluate(p["rules"], {**p["known"], **projected})["status"],
        "full_status": evaluate(p["rules"], {**p["known"], **answers})["status"],
    }


def comparison():
    return {number: compare_profile(number) for number in PILOT}


def effort():
    table = comparison()
    totals = {}
    for method in METHODS:
        rows = [r["methods"][method] for r in table.values()]
        totals[method] = {
            k: sum(r[k] for r in rows) for k in ("cost", "reads", "disagreements", "unknown")
        }
    return {
        "measurement": "48 synthetic investigations. Reads and modeled lookup cost, not analyst time.",
        "totals": totals,
        "static_oracle_cost": sum(r["best_static_in_hindsight"]["cost"] for r in table.values()),
        "human_pilot": "Use review --seed 42 for the separate payment pilot. No participant data here.",
    }


def scaling():
    rows = []
    for size in (1, 2, 3, 4, 6, 8, 10):
        rules = [[f"Budget {i}", "le", str(i), "limit"] for i in range(size)]
        statuses = Counter()
        for values in product((0, 2), repeat=size):
            facts = {str(i): value for i, value in enumerate(values)}
            statuses[evaluate(rules, {"limit": 1, **facts})["status"]] += 1
        rows.append(
            {
                "fields": size,
                "worlds_evaluated": sum(statuses.values()),
                "statuses": dict(statuses),
                "static_orders_theoretical": factorial(size),
            }
        )
    return {
        "rows": rows,
        "limit": "Only full verdicts enumerated here. Exhaustive planning stays at three fields.",
    }


def benchmark(repeats=7):
    """Keep real clock values out of reproducible snapshots. Includes planner and mock reads."""
    p = PROFILES["27"]
    answers = list(worlds(p))
    costs = prices_for(p)
    samples = {m: [] for m in METHODS}
    for i in range(repeats + 1):
        offset = i % len(METHODS)
        for m in METHODS[offset:] + METHODS[:offset]:
            start = perf_counter_ns()
            for w in answers:
                run(p, w, m, costs)
            elapsed = perf_counter_ns() - start
            if i:
                samples[m].append(elapsed / len(answers) / 1000)
    return {
        "unit": "microseconds per workflow case, no network or simulated sleeps",
        "repeats_after_warmup": repeats,
        "median": {m: round(median(v), 2) for m, v in samples.items()},
    }


# A small trained text classifier, intentionally not a generative model or a trust source.
TRAIN = {
    "23": "refund payment balance charge reimbursement card credit",
    "24": "order purchase vendor procurement budget commitment buyer",
    "25": "change record customer revision edit field account",
    "26": "message email audience delivery recipient template notice",
    "27": "workflow release shipment carrier queue dispatch steps",
    "28": "agent delegate grant authority permission action expiry",
}


def classify(text):
    """Equal-prior multinomial naive Bayes with add-one smoothing; abstain on ties."""
    counts = {k: Counter(line.split()) for k, line in TRAIN.items()}
    vocab = set().union(*counts.values())
    words = [w for w in text.lower().split() if w in vocab]
    scores = {
        k: sum(log((c[w] + 1) / (sum(c.values()) + len(vocab))) for w in words)
        for k, c in counts.items()
    }
    winners = [k for k, v in scores.items() if v == max(scores.values())]
    return winners[0] if len(winners) == 1 else None


def inference():
    cases = [
        ("refund the card", "23"),
        ("vendor purchase order", "24"),
        ("edit the customer record", "25"),
        ("deliver email notice", "26"),
        ("release a shipment", "27"),
        ("delegate agent authority", "28"),
        ("unfamiliar task", "25"),
        ("vendor budget", "23"),
    ]
    rows = []
    for text, bound in cases:
        predicted = classify(text)
        # The caller supplies a trusted binding separately. Never let prediction choose authority.
        results = []
        if predicted == bound:
            p = PROFILES[bound]
            for answers in (next(worlds(p)), list(worlds(p))[-1]):
                results.append(run(p, answers, "adaptive", prices_for(p))["status"])
        rows.append(
            {
                "request": text,
                "bound_policy": bound,
                "prediction": predicted,
                "decision": "evaluate" if results else "abstain",
                "paired_findings": results,
            }
        )
    return {
        "model": "Local multinomial naive Bayes on six synthetic vocabulary lists; not an LLM benchmark.",
        "cases": rows,
    }
