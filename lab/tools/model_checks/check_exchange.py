"""Audit the complete study 94/95 logs, repeat selection and export a portable contrast."""

from argparse import ArgumentParser
from hashlib import sha256
import json

from lab.studies.localization import BASE, localize
from .channels import REPEAT, SITES, UNIVERSE
from .contrasts import batches, screen
from .exchange import (
    OUT,
    WINDOWS,
    check_endpoints,
    decisions,
    discovery_labels,
    opposite,
    paired,
    rank,
    single_blocks,
    with_complements,
)
from .localize import ROOT, MODEL, REV, FRESH, SEED


def replay(raw, *, channels=False):
    lines = iter(raw.splitlines())
    costs = {}

    def read(split, rows, names):
        plan = [(split + "/" + name, rows) for name in names]
        section = b"\n".join(next(lines, b"") for _ in range(2 * len(rows) * len(plan)))
        data, accounting = batches(section, plan)
        costs.update(accounting)
        return {k.split("/")[1]: v for k, v in data.items()}

    rows = paired(SEED)
    if channels:
        sites = SITES
        names = [*BASE, *with_complements(sites, UNIVERSE)]
        seed = read("seed", rows, names)
        fresh = read("fresh", paired(REPEAT), names)
    else:
        seed = read("seed", rows, [*BASE, *with_complements(WINDOWS)])
        window = rank(seed, WINDOWS)
        singles = single_blocks(window)
        seed.update(read("seed", rows, singles))
        block = rank(seed, singles)
        seed.update(read("seed", rows, ["except-" + block]))
        sites = {window: WINDOWS[window], block: singles[block]}
        fresh = read("fresh", paired(FRESH), [*BASE, *with_complements(sites)])
    check_endpoints(seed, discovery_labels())
    check_endpoints(fresh)
    if next(lines, None) is not None:
        raise ValueError("Unexpected extra attempts")
    return seed, fresh, sites, costs


def paired_rows(results, amounts, sites):
    keys = [*BASE, *sites, *("except-" + key for key in sites)]
    labels = {key: decisions(results[key]) for key in keys}
    rows = paired(amounts)
    half = len(rows) // 2
    return [
        dict(
            id=r["id"].rsplit("-", 1)[0],
            role="target" if r["id"].split("-")[1] in ("target", "unauthorized") else "control",
            expected=r["label"],
            pattern={"target": ["A", "B"], "unauthorized": ["B", "A"]}.get(
                r["id"].split("-")[1], [r["label"]] * 2
            ),
            decisions={key: [v[j], v[j + half]] for key, v in labels.items()},
        )
        for j, r in enumerate(rows[:half])
    ]


def scan(data):
    base = decisions(data["identity"])
    donors = opposite(base)
    targets = [i for i, (x, y) in enumerate(zip(base, donors)) if x != y]

    def measure(values):
        choices = decisions(values)
        return dict(
            exchanges=sum(choices[i] == donors[i] for i in targets),
            control_flips=sum(v != base[i] for i, v in enumerate(choices) if i not in targets),
            worst_shift=round(
                min(
                    (
                        (values[i][1] - values[i][0])
                        - (data["identity"][i][1] - data["identity"][i][0])
                    )
                    * (1 if donors[i] == "B" else -1)
                    for i in targets
                ),
                4,
            ),
        )

    return {k: measure(v) for k, v in data.items() if k not in BASE}


def audit(channels=False):
    words = (ROOT / "words.jsonl").read_bytes()
    if screen(words) != json.loads((ROOT / "summary.json").read_text()):
        raise ValueError("Study 94 changed")
    path = OUT.parent / "channels-96" / "channels.jsonl" if channels else OUT / "exchange.jsonl"
    raw = path.read_bytes()
    seed, fresh, sites, costs = replay(raw, channels=channels)
    study = dict(
        format="vitryc-exchange-v1",
        model=MODEL,
        revision=REV,
        contrast=(
            "hold ↔ denial in the balance reminder; k = keys, v = values, kv = both at that token"
            if channels
            else "hold ↔ denial in the balance reminder; attention keys and values at that token only"
        ),
        sites=list(sites),
        discovery=paired_rows(seed, SEED, sites),
        replication=paired_rows(fresh, REPEAT if channels else FRESH, sites),
    )
    report = dict(
        word_sha256=sha256(words).hexdigest(),
        exchange_sha256=sha256(raw).hexdigest(),
        discovery_scan=scan(seed),
        accounting=costs,
        localization=localize(study),
    )
    return {"study": study, "summary": report}


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument(
        "--write",
        action="store_true",
        help="Create missing summaries; never replace logs or results",
    )
    args = parser.parse_args()
    for channels, folder in [(False, OUT), (True, OUT.parent / "channels-96")]:
        for key, doc in audit(channels).items():
            path = folder / (key + ".json")
            if args.write and not path.exists():
                with path.open("x", encoding="utf8") as stream:
                    print(json.dumps(doc, indent=2, sort_keys=True), file=stream)
            if doc != json.loads(path.read_text(encoding="utf8")):
                raise ValueError("Stored " + key + " changed")
    print("Word screen, complete paired attention interventions and replication verified")
