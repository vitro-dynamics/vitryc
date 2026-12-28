"""Aggregate paired Experiment 64 sessions. Never infer a human identity from a file."""

from math import isfinite
from statistics import median

from lab.studies import pilot


def _time(value):
    if type(value) not in (float, int) or not isfinite(value) or value < 0:
        raise ValueError("Expected nonnegative measured time")


def _rescore(session):
    expected = pilot.assignments(session["seed"])
    rows = session["trials"]
    if session["experiment"] != 64 or not isinstance(rows, list) or len(rows) != len(expected):
        raise ValueError("Expected all assigned Experiment 64 rows")
    setup = session["setup_minutes"]
    if setup is not None:
        for method in pilot.METHODS:
            _time(setup[method])
    for i, (row, (method, variant, family, _, truth)) in enumerate(zip(rows, expected), 1):
        if (row["position"], row["method"], row["variant"], row["family"], row["truth"]) != (
            i,
            method,
            variant,
            family,
            truth,
        ):
            raise ValueError("Case order or labels do not match the assigned seed")
        outcome, answer = row["outcome"], row["answer"]
        if outcome not in ("answered", "abandoned", "not_reached") or (
            answer not in pilot.FINDINGS if outcome == "answered" else answer is not None
        ):
            raise ValueError("Invalid first answer")
        missed = outcome == "answered" and answer != truth
        if (
            row["rework"] not in ("resolved", "unresolved", "abandoned", "not_reached")
            if missed
            else row["rework"] != "none"
        ):
            raise ValueError("Invalid rework record")
        for k, needed in (
            ("seconds", outcome != "not_reached"),
            ("rework_seconds", row["rework"] not in ("none", "not_reached")),
        ):
            if needed:
                _time(row[k])
            elif row[k] is not None:
                raise ValueError("Unexpected timing for an unobserved answer")
    return pilot.score(rows, setup)


def summarize(sessions, first_seed=4, count=4):
    if first_seed < 0 or first_seed % 4 or not 4 <= count <= 10000 or count % 4:
        raise ValueError("Use balanced blocks of four, starting at a multiple of four")
    planned = set(range(first_seed, first_seed + count))
    scores = {}
    try:
        for session in sessions:
            seed = session["seed"]
            if seed not in planned or seed in scores:
                raise ValueError("Unexpected or duplicate participant seed")
            scores[seed] = _rescore(session)
    except (KeyError, TypeError, OverflowError) as error:
        raise ValueError(
            "Malformed session: keep all assigned trials and measured fields"
        ) from error
    diffs = [s["assisted_minus_plain"] for s in scores.values()]
    seconds = [d["seconds"] for d in diffs if d["seconds"] is not None]
    setup = [
        d["seconds_including_setup"] for d in diffs if d["seconds_including_setup"] is not None
    ]
    totals = {
        m: {
            k: sum(s[m][k] for s in scores.values())
            for k in (
                "assigned",
                "answered",
                "abandoned",
                "not_reached",
                "correct_first",
                "wrong_clear",
                "wrong_violation",
                "wrong_unknown",
                "returned",
                "resolved",
            )
        }
        for m in pilot.METHODS
    }
    return {
        "source": "Unattested session files. Keep human and scripted cohorts separate.",
        "planned": count,
        "received": len(scores),
        "missing_seeds": sorted(planned - scores.keys()),
        "completed": len(seconds),
        "unresolved_or_unfinished": len(scores) - len(seconds),
        "totals_received": totals,
        "guardrail_failures": sum(d["guardrail_held"] is False for d in diffs),
        "all_guardrails_held": len(diffs) == count and all(d["guardrail_held"] for d in diffs),
        "median_assisted_minus_plain_seconds": median(seconds) if len(seconds) == count else None,
        "median_including_setup_seconds": median(setup) if len(setup) == count else None,
        "paired_results": {
            str(seed): s["assisted_minus_plain"] for seed, s in sorted(scores.items())
        },
    }
