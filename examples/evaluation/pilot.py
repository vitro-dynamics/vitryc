"""Prepare and score an offline matched investigation pilot. Store aliases, not traces."""

import argparse
import json
from pathlib import Path
from statistics import median

from vitryc.adapters import document


ARMS = ("existing", "vitryc")


def plan():
    teams = {}
    cases = []
    for team in ("A", "B", "C"):
        teams[team] = {
            "weekly_use": None,
            "reviewers": {
                team + suffix: {"setup_seconds": None, "unassisted_fork": None}
                for suffix in ("1", "2")
            },
        }
        for i in range(10):
            cases.append(
                {
                    "case": f"{team}-{i + 1:02}",
                    "missing_data": None,
                    **{
                        arm: {
                            "reviewer": team + str(1 + (i + j) % 2),
                            "seconds": None,
                            "completed": None,
                            "correct": None,
                            "false_clearance": None,
                            "missed_regression": None,
                            "live_effect": None,
                        }
                        for j, arm in enumerate(ARMS)
                    },
                }
            )
    return {"limit_seconds": None, "teams": teams, "cases": cases}


def score(data):
    def check(value, condition, field):
        if not condition:
            raise ValueError(f"Missing or invalid {field}")
        return value

    def flag(row, key):
        return check(row[key], type(row[key]) is bool, key)

    def seconds(row, key):
        return check(row[key], type(row[key]) is int and row[key] > 0, key)

    limit = seconds(data, "limit_seconds")
    expected = plan()
    teams = data["teams"]
    if teams.keys() != expected["teams"].keys() or len(data["cases"]) != len(expected["cases"]):
        raise ValueError("Keep the full three-team, 30-case assignment")
    weekly = sum(flag(team, "weekly_use") for team in teams.values())
    setup = []
    unaided = 0
    for team, spec in expected["teams"].items():
        for alias in spec["reviewers"]:
            person = teams[team]["reviewers"][alias]
            setup.append(seconds(person, "setup_seconds"))
            unaided += flag(person, "unassisted_fork")
    metrics = {}
    for arm in ARMS:
        elapsed = []
        counts = dict(completed=0, correct=0, false_clearance=0, missed_regression=0, live_effect=0)
        for case, spec in zip(data["cases"], expected["cases"]):
            row = case[arm]
            if case["case"] != spec["case"] or row["reviewer"] != spec[arm]["reviewer"]:
                raise ValueError("Case or reviewer changed from the balanced plan")
            duration = seconds(row, "seconds")
            if duration > limit or (row["correct"] and not row["completed"]):
                raise ValueError("Check time limit and completion")
            for key in counts:
                counts[key] += flag(row, key)
            if row["correct"] and (row["false_clearance"] or row["missed_regression"]):
                raise ValueError("A false clearance or missed regression is not correct")
            elapsed.append(duration if row["correct"] else limit)
        metrics[arm] = dict(counts, median_seconds=median(elapsed))
    a, b = metrics.values()
    reduction = 1 - b["median_seconds"] / a["median_seconds"]
    missing = sum(flag(case, "missing_data") for case in data["cases"])
    gates = {
        "setup": unaided >= 5,
        "weekly_use": weekly >= 2,
        "missing_data_included": missing > 0,
        "median_reduced_25_percent": b["median_seconds"] * 4 <= a["median_seconds"] * 3,
        "no_accuracy_loss": b["correct"] >= a["correct"],
        "no_false_clearance": not b["false_clearance"],
        "no_missed_regression": not b["missed_regression"],
        "no_live_effect": not (a["live_effect"] or b["live_effect"]),
    }
    return dict(
        metrics=metrics,
        median_setup_seconds=median(setup),
        unassisted=unaided,
        weekly_teams=weekly,
        missing_data_cases=missing,
        reduction_percent=round(100 * reduction, 2),
        gates=gates,
        criteria_met=all(gates.values()),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("prepare", "score"))
    parser.add_argument("path", type=Path)
    args = parser.parse_args()
    try:
        if args.action == "prepare":
            with args.path.open("x", encoding="utf-8") as out:
                print(json.dumps(plan(), indent=2), file=out)
        else:
            result = score(document(args.path.read_text(encoding="utf-8")))
            print(json.dumps(result, indent=2))
            return 0 if result["criteria_met"] else 1
    except (ValueError, KeyError, TypeError, AttributeError, OSError) as exc:
        parser.error(str(exc))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
