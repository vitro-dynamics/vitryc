"""Compile a small finite read strategy before seeing a case or any reference labels."""

from functools import lru_cache
from itertools import product
import json

from vitryc.adapters import _fields, _id, _int
from vitryc.rules.policy import evaluate_observed as evaluate  # keep observed and modeled results distinct


def _validate(model):
    _fields(model, "rules", "known", "sources", "permitted")
    known, sources, permitted = model["known"], model["sources"], model["permitted"]
    if not isinstance(sources, dict) or not 1 <= len(sources) <= 5:
        raise ValueError("Supply one to five two-response sources")
    if not isinstance(permitted, list) or any(_id(k) not in sources for k in permitted):
        raise ValueError("List the permitted source names")
    if not isinstance(known, dict) or set(known) & set(sources):
        raise ValueError("Known evidence and sources must be disjoint")
    for key, source in sources.items():
        _id(key)
        _fields(source, "choices", "cost", "exposure")
        _int(source["cost"])
        _int(source["exposure"])
        choices = source["choices"]
        if not isinstance(choices, list) or len(choices) != 2 or choices[0] == choices[1]:
            raise ValueError("Each source needs two distinct choices")
    # Inactive checks stay in the audit trail, but need no invented values. Require
    # every live input *before* considering any hypothetical response.
    if set(evaluate(model["rules"], known)["next"]) - sources.keys():
        raise ValueError("Supply choices or a known value for every active policy field")
    # Validate all responses, including denied sources. Keep the at most 32 root
    # outcomes indexed by choice (values themselves may be unhashable lists).
    outcomes = {}
    for indices in product((0, 1), repeat=len(sources)):
        values = {k: sources[k]["choices"][i] for k, i in zip(sources, indices)}
        outcomes[indices] = evaluate(model["rules"], {**known, **values})["status"]
    return outcomes


def _finding(observed, exact, status=None):
    if type(exact) is not bool:
        raise ValueError("Use a boolean for exact")
    if not exact:
        return {"status": observed}
    if observed != "unknown":
        basis = "observed"
    elif status in ("clear", "violation"):
        basis = "model"
    else:
        basis = "unknown"
    return {"status": status or observed, "observed_status": observed, "basis": basis}


def compile_plan(model, objective="cost", exact=False):
    """Minimize unknowns, then the selected additive fee, then the other fee and reads.

    exact=True treats the binary product as closed. A unanimous root finding
    across all compatible completions is sufficient, not a new observation.
    """
    outcomes = _validate(model)
    if objective not in ("cost", "exposure"):
        raise ValueError("Choose cost or exposure")
    sources = model["sources"]
    keys = tuple(sources)
    fees = ("cost", "exposure") if objective == "cost" else ("exposure", "cost")

    @lru_cache(None)
    def solve(state):
        observed = {k: sources[k]["choices"][i] for k, i in zip(keys, state) if i >= 0}
        result = evaluate(model["rules"], {**model["known"], **observed})
        count = 2 ** state.count(-1)
        status = result["status"]
        if exact and status == "unknown":
            # Repeated references share a single choice. Permissions restrict
            # reads, never the set of compatible completions.
            compatible = product(*((0, 1) if i < 0 else (i,) for i in state))
            possible = {outcomes[indices] for indices in compatible}
            if len(possible) == 1:
                status = possible.pop()
        leaf = _finding(result["status"], exact, status)
        if status != "unknown":
            return (0, 0, 0, 0), leaf
        best = ((count, 0, 0, 0), leaf)
        for j, key in enumerate(keys):
            if key not in result["next"] or key not in model["permitted"]:
                continue
            children = [solve(state[:j] + (i,) + state[j + 1 :]) for i in (0, 1)]
            extra = (0, *(count * sources[key][fee] for fee in fees), count)
            score = tuple(a + b + c for a, b, c in zip(extra, children[0][0], children[1][0]))
            if score < best[0]:
                best = score, {"read": key, "branches": [v[1] for v in children]}
        return best

    scores, tree = solve((-1,) * len(keys))
    count = 2 ** len(keys)
    return {
        **({"exact": True} if exact else {}),
        "objective": objective,
        "histories": count,
        "unresolved": scores[0],
        "expected": {k: v / count for k, v in zip((*fees, "reads"), scores[1:])},
        "choices": {k: sources[k]["choices"] for k in keys if k in model["permitted"]},
        "tree": tree,
    }


def follow(plan, answers):
    node, reads = plan["tree"], []
    while "read" in node:
        key = node["read"]
        choices = [json.dumps(v) for v in plan["choices"][key]]
        if key not in answers or json.dumps(answers[key]) not in choices:
            raise ValueError(f"Missing or unsupported response: {key}")
        reads.append(key)
        node = node["branches"][choices.index(json.dumps(answers[key]))]
    return node["status"], reads


def challenge(document):
    """Compare against separately supplied labels; no label input to compilation."""
    _fields(document, "model", "trials")
    model = document["model"]
    plan = compile_plan(model)
    trials = document["trials"]
    if not isinstance(trials, list) or not trials:
        raise ValueError("Supply a nonempty list of labeled trials")
    rows = []
    for trial in trials:
        _fields(trial, "answers", "expected")
        answers, label = trial["answers"], trial["expected"]
        _fields(answers, *model["sources"])
        if label not in ("clear", "violation"):
            raise ValueError("Reference labels must be clear or violation")
        for k, value in answers.items():
            if value not in model["sources"][k]["choices"]:
                raise ValueError(f"Outside modeled choices for {k}")
        # Also enforce strict input types (e.g. JSON true is not integer 1).
        evaluate(model["rules"], {**model["known"], **answers})
        status, reads = follow(plan, answers)
        rows.append({"expected": label, "status": status, "reads": reads})
    return {
        "trials": rows,
        "unknown": sum(r["status"] == "unknown" for r in rows),
        "wrong_clear": sum(r["status"] == "clear" and r["expected"] == "violation" for r in rows),
        "wrong_violation": sum(
            r["status"] == "violation" and r["expected"] == "clear" for r in rows
        ),
    }
