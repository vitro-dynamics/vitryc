"""Differential check against v86 and a separate Node/BigInt policy implementation."""

from collections import Counter
import json
from pathlib import Path
import subprocess
from random import Random

from tools.assurance import orders
from tools.check_policy_numeric import truth
from vitryc import evaluate_order
from vitryc.rules.policy import evaluate

NODE = Path(__file__).resolve().parents[2] / "portable" / "orders.mjs"


def extra():
    rng = Random(8817)
    for index in range(180):
        fields = "abcdef"[: 5 + index % 2]
        keys = list(fields)
        rng.shuffle(keys)
        pairs = list(zip(keys, keys[1:] + keys[:1]))
        atoms = [["test", rng.choice(("eq", "ne", "lt", "le")), a, b] for a, b in pairs]
        tree = {"if": [atoms[0], {"all": atoms[1:3]}, {"any": atoms[3:]}]}
        yield (
            tree,
            {
                k: rng.choice([0, 1, 8, 2**64, 2**255, 2**256 - 1])
                for k in keys[: index % len(keys)]
            },
        )
    yield [["adjacent", "lt", "x", "y"], ["cap", "lt", "y", "z"]], {"x": 2**63, "z": 2**63 + 1}
    yield [["positive", "lt", "x", "y"]], {"x": 2**256 - 1}


def check():
    ref = orders.check(evaluate_order)
    if "mismatch" in ref or ref["conservative_examples"]:
        raise AssertionError(ref)
    counts = Counter()
    for family, stream in [("original", orders.trials()), ("extra", extra())]:
        lines = []
        expected = []
        for rules, known in stream:
            result = evaluate_order(rules, known)
            status = result["status"]
            old = evaluate(rules, known)["status"]
            if old != "unknown" and old != status:
                raise AssertionError("Changed definitive verdict")
            if old != status:
                counts[family + "_resolved_" + status] += 1
            for verdict, fields in result["witnesses"].items():
                tree = rules if isinstance(rules, dict) else {"all": rules}
                if fields.keys() & known.keys() or truth(tree, {**known, **fields}) != (
                    verdict == "clear"
                ):
                    raise AssertionError("Incorrect witness")
                counts["witnesses"] += 1
            lines.append(
                json.dumps(
                    [rules, [[k, str(v)] for k, v in known.items()]],
                    separators=(",", ":"),
                    ensure_ascii=False,
                )
            )
            expected.append(status)
        proc = subprocess.run(
            ["node", NODE],
            input="\n".join(lines) + "\n",
            text=True,
            stdout=subprocess.PIPE,
            timeout=90,
            check=True,
        )
        if proc.stdout.splitlines() != expected:
            raise AssertionError("Node verdict mismatch: " + family)
        counts[family + "_matched"] = len(lines)
    for line in [
        '[[["A","lt","a","b"]],[["b","-1"]]]',
        '[[["A","sum_le","a","b"]],[]]',
        '[[["A","lt","a","b"]],[["a","1"],["a","2"]]]',
        '[[["A","lt","a","b"]],[["a",9007199254740993]]]',
    ]:
        proc = subprocess.run(["node", NODE], input=line, text=True, capture_output=True, timeout=5)
        if proc.returncode != 2 or proc.stdout:
            raise AssertionError("Invalid wire record accepted")
        counts["wire_rejections"] += 1
    return dict(v86=ref, counts=dict(counts))


if __name__ == "__main__":
    print(json.dumps(check(), indent=2, sort_keys=True))
