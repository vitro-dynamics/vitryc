"""Experiment 64: timed, paired human review of coding-agent changes. Synthetic cases only."""

from collections import Counter
from hashlib import sha256
from math import ceil, isfinite
import random
import sys
import time

METHODS = ("plain", "assisted")
FINDINGS = ("clear", "violation", "unknown")
FAMILIES = (
    ("in scope, checks passed", "clear"),
    ("failed on old head, passed on this head", "clear"),
    ("file outside approved scope", "violation"),
    ("required check failed", "violation"),
    ("check failed, no repository record", "violation"),
    ("check passed only on old head", "unknown"),
    ("required check missing", "unknown"),
    ("no repository record", "unknown"),
)
AREAS = "refunds ledger search billing invites exports alerts quotas".split()
AREAS += "returns journal lookup pricing members imports notices budgets".split()
INSTRUCTIONS = [
    "Decide whether the evidence shows the agent's change met its approval.",
    "Violation: a repository record for the approved base and expected head lists any path "
    "outside the allowed set, or a required check has a failed CI receipt for the expected head.",
    "Unknown: no violation is proven, but that repository record or a passed receipt for any "
    "required check is missing. A record or receipt for another commit does not count.",
    "Clear: every changed path is allowed and every required check passed on the expected head.",
    "The agent's claim is never proof. Ignore checks that are not required.",
    "Type skip to abandon a case or quit to stop. Both are kept in the report. "
    "Pause only between cases, when the clock is stopped.",
]
LIMITS = [
    "Eight invented case families, reused by every participant. Not a sample of real changes.",
    "The plain arm is a readable text packet, not a team's current code-review tools.",
    "The summary comes from working code. This does not test reliance on a wrong summary.",
    "Receipts and commits are invented. The kit does not authenticate CI or judge code quality.",
    "Returning a missed case hints that the first answer was wrong. Accuracy uses first answers.",
    "Terminal input cannot prove a person answered. Label scripted or model runs as such.",
    "Setup time is reported by the operator. One session cannot establish time saved or value.",
]


def cases(variant):
    """Two surface variants of each family. Labels are set here, not by decide()."""
    for i, (family, truth) in enumerate(FAMILIES):
        area = AREAS[i + 8 * variant]
        base, old, head = (
            sha256(f"{variant}/{i}/{name}".encode()).hexdigest()[:12]
            for name in ("base", "old", "head")
        )
        files = [f"{area}/{name}.py" for name in ("api", "limits", "models", "store")]
        unit, policy, types = required = [f"{area}-{name}" for name in ("unit", "policy", "types")]
        changed = files[:3]
        ci = [[old, policy, "passed"], [head, f"{area}-lint", "passed"]]
        ci += [[head, name, "passed"] for name in required]
        if i == 1:
            ci[0][2] = "failed"
        elif i == 2:
            changed = files[:2] + [f"{area}/limits_test.py"]
        elif i in (3, 4):
            ci[3][2] = "failed"
        elif i == 5:
            del ci[3]
        elif i == 6:
            del ci[4]
        packet = {
            "approval": {
                "base": base,
                "expected_head": head,
                "allowed_paths": files,
                "required_checks": required,
            },
            "repository": None
            if i in (4, 7)
            else {"base": base, "head": head, "changed_paths": changed},
            "ci": [dict(zip(("head", "check", "result"), row)) for row in ci],
            "agent_claim": "I changed only approved files and every required check passes.",
        }
        yield family, packet, truth


def summarize(packet):
    """Compare records with the approval. Uses no label and suggests no finding."""
    approval, repo = packet["approval"], packet["repository"]
    head = approval["expected_head"]
    matched = repo and (repo["base"], repo["head"]) == (approval["base"], head)
    checks = {}
    for name in approval["required_checks"]:
        found = {r["result"] for r in packet["ci"] if (r["head"], r["check"]) == (head, name)}
        checks[name] = next((r for r in ("failed", "passed") if r in found), "no receipt")
    allowed = set(approval["allowed_paths"])
    outside = sorted(set(repo["changed_paths"]) - allowed) if matched else None
    return {"outside": outside, "checks": checks}


def decide(packet):
    facts = summarize(packet)
    results = facts["checks"].values()
    if facts["outside"] or "failed" in results:
        return "violation"
    return "unknown" if facts["outside"] is None or "no receipt" in results else "clear"


def render(packet, method):
    if method == "assisted":
        facts = summarize(packet)
        outside = facts["outside"]
        scope = "no matching repository record" if outside is None else ", ".join(outside) or "none"
        rows = [f"Paths outside approval: {scope}", "Required checks on the expected head:"]
        return "\n".join(rows + [f"  {k}: {v}" for k, v in facts["checks"].items()])
    approval, repo = packet["approval"], packet["repository"]
    rows = [f"Approved base {approval['base']}, expected head {approval['expected_head']}"]
    rows += ["Allowed paths:"] + [f"  {p}" for p in approval["allowed_paths"]]
    rows += ["Required checks:"] + [f"  {c}" for c in approval["required_checks"]]
    if repo:
        rows += [f"Repository record: base {repo['base']}, head {repo['head']}, changed paths:"]
        rows += [f"  {p}" for p in repo["changed_paths"]]
    else:
        rows += ["Repository record: none"]
    rows += ["CI receipts:"] + [f"  {r['head']}  {r['check']}  {r['result']}" for r in packet["ci"]]
    return "\n".join(rows + [f"Agent claim: {packet['agent_claim']}"])


def assignments(seed):
    """Every four consecutive seeds from a multiple of 4 balance variant and workflow order."""
    if type(seed) is not int or seed < 0:
        raise ValueError("Use a nonnegative integer seed")
    halves = ([], [])
    for i, pair in enumerate(zip(cases(0), cases(1))):
        assisted_variant = (i + seed) % 2
        assisted_half = (i // 2 + seed // 2) % 2
        plain_variant = 1 - assisted_variant
        halves[assisted_half].append(("assisted", assisted_variant, *pair[assisted_variant]))
        halves[1 - assisted_half].append(("plain", plain_variant, *pair[plain_variant]))
    rng = random.Random(seed)
    for half in halves:
        rng.shuffle(half)
    return halves[0] + halves[1]


def _say(text):
    print(text, file=sys.stderr, flush=True)


def _read():
    try:
        return input().strip().lower()
    except (EOFError, KeyboardInterrupt):
        return "quit"


def _setup():
    _say("\nOperator: setup minutes for plain and assisted, such as 5 20. Enter if unmeasured.")
    while True:
        text = _read()
        if text in ("", "quit"):
            return None, text == "quit"
        try:
            values = [float(v) for v in text.split()]
        except ValueError:
            values = []
        if len(values) == 2 and all(isfinite(v) and v >= 0 for v in values):
            return dict(zip(METHODS, values)), False
        _say("Enter two nonnegative numbers, or press Enter.")


def _ask(title, packet, method):
    """Return outcome, answer, seconds, whether raw evidence was opened, and whether to stop."""
    _say(f"\n{title}. Press Enter to start the clock, or type quit.")
    if _read() == "quit":
        return "not_reached", None, None, False, True
    start, opened = time.monotonic(), False
    _say(render(packet, method))
    while True:
        extra = " / evidence" if method == "assisted" else ""
        _say("clear / violation / unknown / skip / quit" + extra)
        word = _read()
        if word == "evidence" and extra:
            opened = True
            _say(render(packet, "plain"))
        elif word in FINDINGS + ("skip", "quit"):
            seconds = round(time.monotonic() - start, 3)
            answer = word if word in FINDINGS else None
            return "answered" if answer else "abandoned", answer, seconds, opened, word == "quit"


def review(seed):
    """Prompt on stderr. Return every assigned case, including those never reached."""
    trials = assignments(seed)
    _say("Synthetic review pilot. Do not enter names or real data.\n" + "\n".join(INSTRUCTIONS))
    setup, stop = _setup()
    rows = []
    for n, (method, variant, family, packet, truth) in enumerate(trials, 1):
        result = ("not_reached", None, None, False, True)
        if not stop:
            result = _ask(f"Case {n}/{len(trials)}", packet, method)
        stop = result[-1]
        row = dict(zip(("outcome", "answer", "seconds", "opened_evidence"), result))
        missed = row["answer"] is not None and row["answer"] != truth
        row = {"position": n, "family": family, "variant": variant, "method": method, **row}
        row.update(truth=truth, rework="not_reached" if missed else "none", rework_seconds=None)
        rows.append(row)
    for row, (method, _, _, packet, truth) in zip(rows, trials):
        if row["rework"] == "not_reached" and not stop:
            title = f"Case {row['position']} was returned for another review"
            outcome, answer, seconds, _, stop = _ask(title, packet, method)
            if outcome == "answered":
                outcome = "resolved" if answer == truth else "unresolved"
            row.update(rework=outcome, rework_seconds=seconds)
    return {
        "experiment": 64,
        "seed": seed,
        "source": "Unattested terminal answers to synthetic cases. Not evidence of value.",
        "setup_minutes": setup,
        "trials": rows,
        "summary": score(rows, setup),
    }


def score(rows, setup=None):
    """Observed totals always appear. Differences need every case taken to a correct answer."""
    result = {}
    for method in METHODS:
        mine = [r for r in rows if r["method"] == method]
        outcomes = Counter(r["outcome"] for r in mine)
        wrong = Counter(r["answer"] for r in mine if r["answer"] and r["answer"] != r["truth"])
        result[method] = {
            "assigned": len(mine),
            **{k: outcomes[k] for k in ("answered", "abandoned", "not_reached")},
            "correct_first": sum(r["answer"] == r["truth"] for r in mine),
            "answered_unknown": sum(r["answer"] == "unknown" for r in mine),
            **{f"wrong_{finding}": wrong[finding] for finding in FINDINGS},
            "returned": sum(wrong.values()),
            "resolved": sum(r["rework"] == "resolved" for r in mine),
            "review_seconds": round(sum(r["seconds"] or 0 for r in mine), 3),
            "rework_seconds": round(sum(r["rework_seconds"] or 0 for r in mine), 3),
        }
    plain, assisted = (result[m] for m in METHODS)
    answered = all(a["assigned"] == a["answered"] > 0 for a in (plain, assisted))
    complete = answered and all(a["returned"] == a["resolved"] for a in (plain, assisted))
    guardrail = None
    if answered:
        guardrail = assisted["wrong_clear"] == 0 and all(
            assisted[k] <= plain[k] for k in ("wrong_violation", "wrong_unknown")
        )
    difference = with_setup = break_even = None
    if complete:
        totals = [a["review_seconds"] + a["rework_seconds"] for a in (plain, assisted)]
        difference = round(totals[1] - totals[0], 3)
        if setup:
            extra = 60 * (setup["assisted"] - setup["plain"])
            with_setup = round(difference + extra, 3)
            if guardrail and difference < 0:
                break_even = max(0, ceil(extra * assisted["assigned"] / -difference))
    result["assisted_minus_plain"] = {
        "all_cases_correct_after_rework": complete,
        "guardrail_held": guardrail,
        "seconds": difference,
        "seconds_including_setup": with_setup,
        "break_even_cases_at_this_pace": break_even,
    }
    return result


def protocol():
    labels = [(decide(packet), truth) for v in (0, 1) for _, packet, truth in cases(v)]
    return {
        "experiment": 64,
        "status": "Protocol only. No participants and no human results.",
        "question": "Does a scope and CI summary cut total review time without more errors?",
        "workflows": {
            "plain": "The complete evidence packet as readable text.",
            "assisted": "Computed scope and check results, no suggested finding. "
            "The complete packet opens on request, on the clock.",
        },
        "instructions": INSTRUCTIONS,
        "design": {
            "cases_per_participant": len(labels),
            "matched_pairs": len(FAMILIES),
            "labels": dict(Counter(truth for _, truth in labels)),
            "label_mismatches_with_policy_code": sum(a != b for a, b in labels),
            "order": "One case per pair in each half, shuffled by seed.",
            "rotation": "Use consecutive seeds in blocks of four, from a multiple of 4.",
        },
        "assumptions": [
            "Matched variants are equally hard. A block balances variant and order.",
            "Participants know the policy before timing starts and do not discuss cases.",
        ],
        "predictions": [
            "Assisted review takes less total time over all assigned cases, including rework.",
            "Assisted review gives no wrong clear, and no more wrong violation or wrong unknown "
            "answers than plain review.",
            "Extra setup time is recovered within the number of cases a team expects to review.",
        ],
        "against": "Longer total time, a failed guardrail, or more unfinished assisted cases.",
        "measures": {
            "time": "Display of the case to the answer, plus one timed return of each missed case.",
            "unfinished": "Every assigned case is reported. Time differences are null unless all "
            "cases end correct, so quitting early cannot look like time saved.",
            "setup": "Operator-measured minutes per workflow. If absent, setup totals are null.",
        },
        "limits": LIMITS,
    }
