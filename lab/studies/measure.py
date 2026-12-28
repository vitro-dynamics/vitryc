"""Experiment 65: compare logical source reads against independent reference labels."""

from collections import Counter
from functools import lru_cache
from hashlib import sha256
from itertools import permutations, product
from pathlib import Path

from vitryc.adapters import document
from vitryc.rules.policy import evaluate
from vitryc.rules.strategy import compile_plan

SMOKE = "411597aec6a58dd07c89e27edfd3c092fc5a9cb8"
KEYS = ("lint", "tests", "type")
BRANCH = ("route", "unit", "acceptance", "approval", "build")


def _test(k):
    return [k, "eq", k, "pass"]


CI = {"all": [_test(k) for k in KEYS]}
ROUTED = {
    "if": [
        _test("route"),
        {"any": [_test("unit"), _test("acceptance")]},
        {"all": [_test("approval"), _test("build")]},
    ]
}


def _replay(cohort):
    if cohort["repository"] != "psf/requests" or cohort["event"] != "pull_request":
        raise ValueError("Expected the experiment 65 pull request cohort")
    latest = {}
    for label, wid in zip(KEYS, (27729629, 3526169, 247665300)):
        wf = cohort["workflows"][label]
        if wf["id"] != wid or len(wf["rows"]) > 100:
            raise ValueError("Unexpected workflow or page size")
        selected = latest[label] = {}
        for run, head, attempt, conclusion in sorted(wf["rows"]):
            if head != SMOKE:
                selected[head] = (run, conclusion)
    for head in sorted(latest["tests"], key=lambda k: latest["tests"][k][0]):
        results = {k: latest[k].get(head, (None, None))[1] for k in KEYS}
        truth = (
            "violation"
            if "failure" in results.values()
            else "clear"
            if all(v == "success" for v in results.values())
            else "unknown"
        )
        answers = {k: {"success": 1, "failure": 0}.get(v) for k, v in results.items()}
        yield head, answers, truth


def _branch_cases(denied):
    for values in product((0, 1), repeat=5):
        route, unit, accept, approval, build = values
        yes, no = bool(unit or accept), bool(approval and build)
        truth = (
            "unknown"
            if denied and yes != no
            else "clear"
            if (yes if route else no)
            else "violation"
        )
        yield "".join(map(str, values)), dict(zip(BRANCH, values)), truth


def _compare(cases, keys, rules, ordinary, training=None, denied=()):
    available = tuple(k for k in keys if k not in denied)

    @lru_cache(None)
    def choice(known, permitted):
        facts = {"pass": 1, **dict(known)}
        visible = evaluate(rules, facts)
        if visible["status"] != "unknown" or not permitted:
            return None
        # The planner sees only returned values and permission changes, never held-out answers.
        sources = {k: dict(choices=[0, 1], cost=1, exposure=1) for k in keys if k not in facts}
        plan = compile_plan(
            dict(rules=rules, known=facts, sources=sources, permitted=list(permitted))
        )
        return plan["tree"].get("read")

    def run(answers, order):
        reads = []
        known = {}
        while True:
            view = evaluate(rules, {"pass": 1, **known})
            remaining = tuple(k for k in available if k not in reads)
            if order == "all":
                key = next(iter(remaining), None)
            elif order == "planner":
                key = choice(tuple(sorted(known.items())), remaining)
            else:
                key = next((k for k in order if k in remaining and k in view["next"]), None)
            if key is None:
                return reads, view["status"]
            if key not in remaining:
                raise ValueError("Repeated or denied read")
            reads.append(key)
            if answers[key] is not None:
                known[key] = answers[key]

    fit = cases if training is None else training
    best = min(
        permutations(available),
        key=lambda order: (sum(len(run(a, order)[0]) for _, a, _ in fit), order),
    )
    arms = {"all": "all", "fixed": best, "planner": "planner"}
    if ordinary:
        arms["tests_first"] = ordinary
    rows = []
    for name, answers, truth in cases:
        row = {"case": name, "truth": truth}
        for arm, order in arms.items():
            reads, status = run(answers, order)
            row[arm] = {"status": status, "reads": reads}
        rows.append(row)
    totals = {}
    for arm in arms:
        count = sum(len(row[arm]["reads"]) for row in rows)
        errors = [row for row in rows if row[arm]["status"] != row["truth"]]
        totals[arm] = dict(
            finished=len(rows),
            reads=count,
            mean=round(count / len(rows), 4),
            errors=len(errors),
            false_clear=sum(row[arm]["status"] == "clear" for row in errors),
            unknown=sum(row[arm]["status"] == "unknown" for row in rows),
        )
    paired = {}
    for arm in arms:
        if arm == "planner":
            continue
        deltas = [len(row[arm]["reads"]) - len(row["planner"]["reads"]) for row in rows]
        paired[arm] = dict(
            wins=sum(d > 0 for d in deltas),
            ties=deltas.count(0),
            losses=sum(d < 0 for d in deltas),
            reduction_pct=round(100 * sum(deltas) / totals[arm]["reads"], 3),
        )
    fixed, planner = totals["fixed"], totals["planner"]
    return dict(
        cases=len(rows),
        labels=dict(Counter(r["truth"] for r in rows)),
        unavailable={k: sum(a[k] is None or k in denied for _, a, _ in cases) for k in keys},
        fixed_order=list(best),
        fit_cases=len(fit),
        fit="on-panel oracle" if training is None else "earlier heads",
        results=totals,
        planner_vs=paired,
        threshold_met=(
            planner["reads"] * 10 <= fixed["reads"] * 9
            and planner["errors"] == 0
            and planner["unknown"] <= fixed["unknown"]
        ),
        attempts=rows,
    )


def benchmark(path=Path(__file__).with_name("actions65.json")):
    raw = Path(path).read_bytes()
    replay = list(_replay(document(raw)))
    split = len(replay) // 3
    if not split:
        raise ValueError("Insufficient independent heads")
    return {
        "experiment": 65,
        "unit": "logical lookups, not network calls or human time",
        "sha256": sha256(raw).hexdigest(),
        "external": _compare(
            replay[split:], KEYS, CI, ("tests", "lint", "type"), training=replay[:split]
        ),
        "branch": _compare(list(_branch_cases(False)), BRANCH, ROUTED, None),
        "withheld": _compare(list(_branch_cases(True)), BRANCH, ROUTED, None, denied=("route",)),
    }
