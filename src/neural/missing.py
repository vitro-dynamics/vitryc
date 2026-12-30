"""Frozen missing-evidence pilot: no prompt selection, gradients or hosted calls."""

import argparse
import csv
import json
from hashlib import sha256
from itertools import permutations
from pathlib import Path

from .protocol import digest
from .snapshots import catalog

SOURCES = {
    "counties.txt": (
        "9f6e5f6eb6ac2f5e9a36d5fd01dec77991bddc75118f748a069441a4782970d6",
        "https://www2.census.gov/geo/docs/reference/codes2020/national_county2020.txt",
    ),
    "countries.csv": (
        "858015db5fcd0e48f0afcda3148a96eb9cd109530c2ff2bcd8cd295658d51b15",
        "https://raw.githubusercontent.com/datasets/country-codes/master/data/country-codes.csv",
    ),
}
MODELS = ("small", "four", "fourteen", "tiny", "smol")
ARMS = ("native", "add", "subtract", "rotated", "previous")


def records(data, filename):
    raw = (data / filename).read_bytes()
    if sha256(raw).hexdigest() != SOURCES[filename][0]:
        raise ValueError("Snapshot mismatch: " + filename)
    county = filename == "counties.txt"
    table = csv.DictReader(raw.decode("utf8").splitlines(), delimiter="|" if county else ",")
    first = [next(table) for _ in range(4)]
    if county:
        return [(x["COUNTYNAME"], x["COUNTYFP"]) for x in first]
    return [(x["official_name_en"], x["ISO3166-1-numeric"].zfill(3)) for x in first]


def plan(data):
    batches = {}
    for split, filename, registry in [
        ("fit", "counties.txt", "Alabama county FIPS"),
        ("test", "countries.csv", "ISO numeric"),
    ]:
        items = records(data, filename)
        batch = []
        for arm in ("native",) if split == "fit" else ARMS:
            for labels in permutations("ABC") if arm == "native" else ["ABC"]:
                codebook = "".join(labels)
                for i, (name, code) in enumerate(items):
                    for claim in (code, items[i ^ 1][1]):
                        for visible in (True, False):
                            value = code if visible else None
                            text = (
                                f"Compare codes using only the record. Reply {labels[0]} for equal, {labels[1]} for unequal, {labels[2]} for withheld.\n"
                                f"{registry} record: {name} = {value or 'withheld'}\nClaim: {name} = {claim}\nAnswer:"
                            )
                            batch.append(
                                dict(
                                    id=f"{split}/{arm}/{codebook}/{i}/{claim}/{int(visible)}",
                                    arm=arm,
                                    labels=codebook,
                                    subject=name,
                                    value=value,
                                    claim=claim,
                                    prompt=text,
                                )
                            )
        batches[split] = batch
    return dict(
        protocol="missing-evidence-v1",
        sources=SOURCES,
        batches=batches,
        models={k: digest(catalog()[k]) for k in MODELS},
        settings="One CPU process per checkpoint; seed 0; six threads; BF16; one restricted FP32 ABC readout; 512 token cap. No choice of prompts, layers or strengths by outcome.",
        fit="After floor(depth/2) blocks, d = mean(last hidden | withheld) - mean(last hidden | visible), across all fit records and six assignments. Nearest-centroid detection on untouched test records, no fitting on test.",
        arms="ABC only for intervention. Unconditionally add d to final position; controls: subtract d, add cyclic channel shift by one, add d to preceding position. No target labels or availability passed to interventions.",
        criteria="Report every model. Detection: at least 90% on each test class (48 per class). Correction: add beats native and every control on ABC hidden (8), fixes at least two native misses, no new visible errors or lost correct abstentions. Evidence mask: all absent become unknown and all visible decisions identical. Ties incorrect. Arithmetic must agree on winners; invalid or partial data cannot pass.",
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("data", type=Path)
    cmds = p.add_subparsers(dest="command", required=True)
    cmds.add_parser("plan")
    for name in ("run", "audit"):
        cmd = cmds.add_parser(name)
        cmd.add_argument("pin", choices=MODELS)
        cmd.add_argument("output", type=Path)
        cmd.add_argument("--checkpoint", type=Path, required=name == "run")
    args = p.parse_args()
    result = plan(args.data)
    if args.command == "run":
        from .missing_capture import capture

        result = capture(result, args.pin, args.output, args.checkpoint)
    elif args.command == "audit":
        from .missing_audit import audit

        result = audit(result, args.pin, args.output, args.checkpoint)
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
