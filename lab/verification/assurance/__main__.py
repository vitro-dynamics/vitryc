"""Run the independent graph and integer checks, then score isolated negative controls."""

import argparse
import json
from pathlib import Path
from shutil import copytree, ignore_patterns
import subprocess
import sys
from tempfile import TemporaryDirectory

from . import graphs, orders

ROOT = Path(__file__).resolve().parents[3]
HISTORY = "journal/history.py"
POLICY = "rules/policy.py"
# Exactly one source substitution per test. Never patch an imported production module.
MUTATIONS = [
    ("missing_node", HISTORY, 'if missing or pending else "clear"', 'if pending else "clear"'),
    ("missing_fact", HISTORY, 'if missing or pending else "clear"', 'if missing else "clear"'),
    ("missing_link", "rules/contracts.py", "missing.append(link)", "pass"),
    (
        "wrong_issuer",
        "rules/contracts.py",
        'for field in ("agent", "policy"):',
        'for field in ("policy",):',
    ),
    (
        "oldest_correction",
        HISTORY,
        'selected[key]["seen"] < row["seen"]',
        'selected[key]["seen"] > row["seen"]',
    ),
    (
        "ignore_occurrence",
        HISTORY,
        'row["at"] <= at and row["seen"] <= seen',
        'row["seen"] <= seen',
    ),
    ("ignore_knowledge", HISTORY, 'row["at"] <= at and row["seen"] <= seen', 'row["at"] <= at'),
    ("late_parent", HISTORY, 'parent in selected and selected[parent]["at"] > row["at"]', "False"),
    ("orphan_failure", HISTORY, "not linked.intersection(failed)", "not failed"),
    ("comparison_boundary", POLICY, "operator.le),", "operator.lt),"),
    (
        "order_complement",
        POLICY,
        'return ("lt", right, left), True',
        'return ("lt", right, left), False',
    ),
]


def controls():
    witnesses = {}
    with TemporaryDirectory() as temp:
        package = copytree(
            ROOT / "src" / "engine",
            Path(temp) / "vitryc",
            ignore=ignore_patterns("__pycache__", "*.pyc"),
        )
        copytree(
            ROOT / "lab" / "verification" / "assurance",
            Path(temp) / "verification" / "assurance",
            ignore=ignore_patterns("__pycache__"),
        )
        (Path(temp) / "verification" / "__init__.py").write_text("", encoding="utf-8")
        (Path(temp) / "verification" / "check_policy_numeric.py").write_bytes(
            (ROOT / "lab" / "verification" / "check_policy_numeric.py").read_bytes()
        )
        for name, relative, old, new in MUTATIONS:
            path = package / relative
            original = path.read_text(encoding="utf-8")
            if original.count(old) != 1 or old == new:
                raise ValueError("Update control: " + name)
            suite = "orders" if relative == POLICY else "graphs"
            try:
                path.write_text(original.replace(old, new), encoding="utf-8")
                child = subprocess.run(
                    [
                        sys.executable,
                        "-I",
                        "-B",
                        "-c",
                        "import sys,json;sys.path.insert(0,sys.argv[1]);from verification.assurance import "
                        + suite
                        + ";print(json.dumps("
                        + suite
                        + ".check()))",
                        temp,
                    ],
                    cwd=temp,
                    capture_output=True,
                    timeout=90,
                )
            finally:
                path.write_text(original, encoding="utf-8")
            if child.returncode:
                raise RuntimeError(f"{name} worker error: {child.stderr.decode()}")
            result = json.loads(child.stdout)
            if "mismatch" not in result:
                raise AssertionError(f"Undetected change: {name}")
            witnesses[name] = result["mismatch"]
    return witnesses


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--report", type=Path, help="Write deterministic counts and counterexamples"
    )
    args = parser.parse_args()
    results = {}
    for suite in (graphs, orders):
        name = suite.__name__.split(".")[-1]
        results[name] = suite.check()
        if "mismatch" in results[name]:
            raise AssertionError(results[name])
        print(name, json.dumps(results[name], sort_keys=True), flush=True)
    results["controls"] = controls()
    print(
        f"Detected {len(results['controls'])}/{len(MUTATIONS)} isolated changes by verdict or request disagreement."
    )
    if args.report:
        args.report.write_text(
            json.dumps(results, sort_keys=True, indent=2) + "\n", encoding="utf-8"
        )


if __name__ == "__main__":
    main()
