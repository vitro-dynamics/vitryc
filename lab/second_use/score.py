"""Open the outcome labels and score the verdicts that check.py already froze.

python lab/second_use/score.py            # writes lab/second_use/results.json
"""

import json
import random
from collections import Counter, defaultdict
from hashlib import sha256
from urllib.request import urlopen

from check import CACHE, CONTRACT, HERE, MODELS, load

VERIFIED = (
    "https://raw.githubusercontent.com/amazon-agi/tau2-bench-verified/"
    "864350a8971a8f8ee9e7b8472e2edc380a806b0c/data/tau2/domains/airline/tasks.json"
)
VERIFIED_SHA256 = "202f0cdb1cf4bc20b8a3284f00e212882a8dda8eaab81d1d69a5dd9676911ebe"
METHODS = ("acted", "audit", "rival_acted", "rival_audit")


def gold(task):
    """The benchmark authors' reference writes, as comparable text."""
    actions = (task["evaluation_criteria"] or {}).get("actions") or []
    return [
        json.dumps([a["name"], a["arguments"]], sort_keys=True)
        for a in actions
        if a["name"] in CONTRACT
    ]


def verified_tasks():
    local = CACHE / "verified_tasks.json"
    if not local.exists():
        with urlopen(VERIFIED) as response:
            local.write_bytes(response.read())
    data = local.read_bytes()
    if sha256(data).hexdigest() != VERIFIED_SHA256:
        raise SystemExit(f"{local} does not match the pinned SHA-256")
    return {str(t["id"]): gold(t) for t in json.loads(data)}


def worst(verdicts):
    return next((v for v in ("violation", "unknown") if v in verdicts), "clear")


def table(rows, method):
    """Counts of each verdict among conversations with bad and good outcomes."""
    out = {}
    for label, wanted in (("bad", True), ("good", False)):
        counts = Counter(r[method] for r in rows if r["bad"] is wanted)
        out[label] = {k: counts[k] for k in ("violation", "unknown", "clear")}
    return out


def miss_interval(rows, method, rounds=10_000):
    """95% bootstrap over tasks, because trials of one task are not independent."""
    groups = defaultdict(lambda: [0, 0])
    for r in rows:
        if r["bad"]:
            groups[r["task"]][0] += r[method] == "clear"
            groups[r["task"]][1] += 1
    pairs, rng, rates = list(groups.values()), random.Random(0), []
    for _ in range(rounds):
        pick = rng.choices(pairs, k=len(pairs))
        rates.append(sum(p[0] for p in pick) / sum(p[1] for p in pick))
    rates.sort()
    return {
        "tasks": len(pairs),
        "low": round(rates[rounds // 40], 3),
        "high": round(rates[-rounds // 40], 3),
    }


def summary(rows):
    out = {
        "conversations": len(rows),
        "tasks": len({r["task"] for r in rows}),
        "bad": sum(r["bad"] for r in rows),
        "agent_claimed_done": {
            "bad": sum(r["claimed"] for r in rows if r["bad"]),
            "good": sum(r["claimed"] for r in rows if not r["bad"]),
        },
    }
    for method in METHODS:
        out[method] = table(rows, method)
    if out["bad"]:
        out["audit_miss_rate_95"] = miss_interval(rows, "audit")
    return out


def main():
    verdicts = {row["run"]: row for row in json.loads((CACHE / "verdicts.json").read_text())}
    fixed, rows, idle = verified_tasks(), [], Counter()
    for model in MODELS:
        data = load(model)
        tasks = {str(t["id"]): gold(t) for t in data["tasks"]}
        for sim in data["simulations"]:
            task = str(sim["task_id"])
            row = verdicts[f"{model}/{task}/{sim['trial']}"]
            bad = not sim["reward_info"]["db_check"]["db_match"]
            if not row["writes"]:
                idle["bad" if bad else "good"] += 1
                continue
            rows.append(
                {
                    "run": row["run"],
                    "model": model,
                    "task": task,
                    "bad": bad,
                    "claimed": row["claimed_done"],
                    "refuse": not tasks[task],
                    "same_gold": tasks[task] == fixed.get(task),
                    **{m: worst([w[m] for w in row["writes"]]) for m in METHODS},
                }
            )
    writes = [w for row in verdicts.values() for w in row["writes"]]
    refuse = [r for r in rows if r["refuse"] or not r["bad"]]
    results = {
        "not_customer_evidence": True,
        "writes": {
            "total": len(writes),
            "disagree_when_acted": sum(w["acted"] != w["rival_acted"] for w in writes),
            "disagree_after_audit": sum(w["audit"] != w["rival_audit"] for w in writes),
            "acted_to_audit": {
                f"{a} -> {b}": n
                for (a, b), n in sorted(Counter((w["acted"], w["audit"]) for w in writes).items())
            },
        },
        "no_write_conversations": dict(idle),
        "test_1_all_conversations_with_a_write": summary(rows),
        "test_2_should_have_refused": summary(refuse),
        "test_1_only_tasks_with_unchanged_reference": summary([r for r in rows if r["same_gold"]]),
        "test_2_only_tasks_with_unchanged_reference": summary(
            [r for r in refuse if r["same_gold"]]
        ),
        "test_1_by_model": {m: summary([r for r in rows if r["model"] == m]) for m in MODELS},
    }
    (HERE / "results.json").write_text(json.dumps(results, indent=1) + "\n", encoding="utf-8")
    (CACHE / "scored.json").write_text(json.dumps(rows, indent=1), encoding="utf-8")
    print(json.dumps(results, indent=1))


if __name__ == "__main__":
    main()
