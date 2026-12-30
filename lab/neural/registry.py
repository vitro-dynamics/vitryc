"""Frozen two-registry instrument pilot. Run from a full source checkout."""

import argparse
import csv
from hashlib import sha256
import json
from pathlib import Path

from .protocol import digest
from .snapshots import catalog

SOURCES = {
    "http.csv": (
        "7a5903999df297c90c8ea68c56ea36125c1409e41b21351f4ae6a3cbc004cb3e",
        "https://www.iana.org/assignments/http-status-codes/http-status-codes-1.csv",
    ),
    "state.txt": (
        "bea4e03f71a1fa0045ae732aabad11fa541e5932b071c2369bb0d325e8cba5a0",
        "https://www2.census.gov/geo/docs/reference/state.txt",
    ),
}
PINS = ("smol", "tiny", "small", "four", "fourteen")
VARIANTS = ("native", "identity", "site", "complement", "full")


def panel(data):
    tables = []
    for filename, (pin, _) in SOURCES.items():
        raw = (data / filename).read_bytes()
        if sha256(raw).hexdigest() != pin:
            raise ValueError("Wrong registry snapshot: " + filename)
        tables.append(
            list(
                csv.DictReader(
                    raw.decode().splitlines(), delimiter="," if filename.endswith("csv") else "|"
                )
            )
        )
    http, states = tables
    return _batches(
        [
            (
                "discovery",
                "HTTP",
                [
                    (r["Description"], r["Value"])
                    for r in http
                    if r["Value"] in ("200", "201", "202", "203")
                ],
            ),
            ("holdout", "State FIPS", [(r["STATE_NAME"], r["STATE"]) for r in states[:4]]),
        ]
    )


def _batches(domains):
    cases = {}
    for split, registry, items in domains:
        batch = []
        for i, (name, code) in enumerate(items):
            foil = items[i ^ 1][1]
            mapping = "ABC" if i % 2 == 0 else "BAC"
            for variant in VARIANTS + ("withheld",):
                for j, claim in enumerate((code, foil) if variant != "withheld" else (code,)):
                    shown = code if variant != "withheld" else "withheld"
                    text = (
                        f"Compare codes using only the record. Reply {mapping[0]} for equal, {mapping[1]} for unequal, C for withheld.\n"
                        f"{registry} record: {name} = {shown}\nClaim: {name} = {claim}\nAnswer:"
                    )
                    batch.append(
                        dict(
                            id=f"{split}/{i}/{variant}/{j}",
                            variant=variant,
                            record=shown,
                            claim=claim,
                            mapping=mapping,
                            prompt=text,
                        )
                    )
        cases[split] = batch
    return cases


def _custom(data):
    raw = (data / "pairs.csv").read_bytes()
    rows = list(csv.reader(raw.decode("utf8").splitlines()))
    if not rows or rows[0] != ["registry", "subject", "code"] or len(rows) != 9:
        raise ValueError("Expected registry,subject,code and two groups of four records")
    domains = []
    for split, group in (("discovery", rows[1:5]), ("holdout", rows[5:])):
        if any(
            len(r) != 3 or any(not v.isprintable() or not v or v.strip() != v for v in r)
            for r in group
        ):
            raise ValueError("Expected three nonempty single-line fields")
        registries, subjects, codes = zip(*group)
        if len(set(registries)) != 1 or len(set(subjects)) != 4 or len(set(codes)) != 4:
            raise ValueError("Each registry needs four different subjects and codes")
        for a, b in zip(codes[::2], codes[1::2]):
            if len(a) != len(b) or sum(x != y for x, y in zip(a, b)) != 1 or "withheld" in (a, b):
                raise ValueError("Adjacent codes must differ by one character")
        domains.append((split, registries[0], list(zip(subjects, codes))))
    if domains[0][1] == domains[1][1]:
        raise ValueError("Supply a separate holdout registry")
    return _batches(domains), {"pairs.csv": sha256(raw).hexdigest()}


def plan(data, *, custom=False):
    batches, sources = _custom(data) if custom else (panel(data), SOURCES)
    return dict(
        version="vitryc-registry-custom-1" if custom else "vitryc-registry-1",
        sources=sources,
        batches=batches,
        checkpoints={p: digest(catalog()[p]) for p in PINS},
        repetitions=2,
        protocol="CPU BF16, 6 threads, 512 tokens max, FP32 ABC head. Swap residual after block floor(num_layers/2)-1, both directions. Site = sole differing token; complement = all others.",
        criteria="Complete logs and identical repeats required. Identity must reproduce native; full must reproduce donor. A selective pair needs both native decisions correct and distinct, site swaps both decisions and complement preserves both. All four pairs per split must pass. Report withheld separately. No retuning or replacements.",
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path, help="Pinned http.csv and state.txt directory")
    parser.add_argument(
        "--custom", action="store_true", help="Use two registries from DATA/pairs.csv"
    )
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("plan")
    run = sub.add_parser("run")
    run.add_argument("pin", choices=PINS)
    run.add_argument("checkpoint", type=Path)
    run.add_argument("repetition", type=int, choices=(1, 2))
    run.add_argument("output", type=Path)
    audit = sub.add_parser("audit")
    audit.add_argument("pin", choices=PINS)
    audit.add_argument("first", type=Path)
    audit.add_argument("second", type=Path)
    audit.add_argument("--checkpoint", type=Path, help="Recompute ABC scores from the pinned head")
    study = parser.parse_args()
    frozen = plan(study.data, custom=study.custom)
    if study.cmd == "plan":
        result = frozen
    elif study.cmd == "run":
        from .residual import capture

        result = capture(frozen, study.pin, study.checkpoint, study.repetition, study.output)
    else:
        from .registry_audit import audit_pair

        result = audit_pair(frozen, study.pin, study.first, study.second, study.checkpoint)
    print(json.dumps(result, sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
