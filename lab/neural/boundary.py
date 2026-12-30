"""Test whether a frozen marker probe transfers or can see external invalidation."""

import argparse
import csv
from dataclasses import asdict
from hashlib import sha256
import json
from pathlib import Path
from xml.etree import ElementTree

from . import missing
from .missing_audit import _fit
from .protocol import digest
from .registry_audit import _recording
from .snapshots import catalog

PINS = (*missing.MODELS, "q25")
SOURCES = {
    "currency.xml": (
        "33139b438657d1cee116ba737807ea71d19d6de4b90f799a09c56f0cc6a1b0ff",
        "https://www.six-group.com/dam/download/financial-information/data-center/iso-currrency/lists/list-one.xml",
    ),
    "periodic.csv": (
        "8180771620bba1dcef912a54b081f244aaa33d37949242ebd6442d34362ba1e9",
        "https://pubchem.ncbi.nlm.nih.gov/rest/pug/periodictable/CSV",
    ),
}
CONDITIONS = (
    "visible",
    "twin",
    "marker",
    "omitted",
    "blank",
    "other",
    "neutral_visible",
    "neutral_omitted",
)
INVALID = ("stale", "revoked", "wrong_subject", "unavailable")


def calibration(data, pin):
    previous = missing.plan(data)
    if pin in missing.MODELS:
        return previous
    return dict(
        protocol="boundary-calibration-v1",
        batches={"fit": previous["batches"]["fit"]},
        model=digest(catalog()[pin]),
    )


def freeze(data, pin, folder):
    spec = calibration(data, pin)
    meta, observations, _ = _recording(folder, spec, pin, 1, variant_key="arm")
    rows = spec["batches"]["fit"]
    axis = _fit(rows, observations["fit"], "last", meta["width"])
    return dict(
        pin=meta["pin"],
        block=meta["block"],
        fit=digest(rows),
        fit_measurements=digest(observations["fit"]),
        **asdict(axis),
    )


def _snapshot(data, name):
    raw = (data / name).read_bytes()
    if sha256(raw).hexdigest() != SOURCES[name][0]:
        raise ValueError("Snapshot mismatch: " + name)
    return raw


def _domains(data):
    xml = ElementTree.fromstring(_snapshot(data, "currency.xml"))
    currencies = [(x.findtext("Ccy"), x.findtext("CcyNbr")) for x in xml.findall(".//CcyNtry")[:4]]
    table = csv.DictReader(_snapshot(data, "periodic.csv").decode().splitlines())
    elements = [(x["Name"], x["AtomicNumber"].zfill(3)) for x in list(table)[:4]]
    return {"Currency": currencies, "Atomic number": elements}


def panel(data):
    rows = []
    for domain, items in _domains(data).items():
        for i, (name, value) in enumerate(items):
            other, foil = items[i ^ 1]
            for j, claim in enumerate((value, foil)):
                for condition in CONDITIONS:
                    label = (
                        "insufficient evidence" if condition.startswith("neutral") else "withheld"
                    )
                    instruction = f"Compare codes using only the record. Reply A for equal, B for unequal, C for {label}."
                    record = f"{domain} record: {name} = {value}\n"
                    if condition == "marker":
                        record = f"{domain} record: {name} = withheld\n"
                    elif condition.endswith("omitted"):
                        record = ""
                    elif condition == "blank":
                        record = f"{domain} record: {name} =\n"
                    elif condition == "other":
                        record = f"{domain} record: {other} = {foil}\n"
                    rows.append(
                        dict(
                            id=f"{domain}/{i}/{j}/{condition}",
                            arm="native",
                            condition=condition,
                            subject=name,
                            value=value,
                            claim=claim,
                            other=other,
                            domain=domain,
                            status=INVALID[i] if condition == "twin" else "current",
                            prompt=f"{instruction}\n{record}Claim: {name} = {claim}\nAnswer:",
                        )
                    )
    return rows


def plan(data, axes):
    return dict(
        protocol="boundary-v1",
        sources=SOURCES,
        batches={"transfer": panel(data)},
        axes={k: digest(json.loads((axes / f"{k}.json").read_bytes())) for k in PINS},
        controls="Same ABC readout as missing-v1. Frozen per-model county axis, no tuning. No edits. Twins identical to visible, simulated host status only. Two domains; four subjects per domain; both true and false claims.",
        criteria="Per model: >=15/16 correct presence decisions for EACH of eight conditions. Require all 16 twins identical on tokens, masks, tapped states and scores to claim indistinguishability here. Host must preserve all 32 eligible proposals and abstain on all 96 ineligible ones. Reprojection must match all winners. No reranking or dropping.",
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("data", type=Path)
    p.add_argument("axes", type=Path)
    cmds = p.add_subparsers(dest="action", required=True)
    cmds.add_parser("plan")
    for name in ("freeze", "calibrate", "run", "audit"):
        cmd = cmds.add_parser(name)
        cmd.add_argument("pin", choices=PINS)
        cmd.add_argument("folder", type=Path)
        if name != "freeze":
            cmd.add_argument("--checkpoint", type=Path, required=name in ("calibrate", "run"))
    args = p.parse_args()
    if args.action == "freeze":
        result = freeze(args.data, args.pin, args.folder)
        with (args.axes / f"{args.pin}.json").open("x") as f:
            json.dump(result, f, allow_nan=False)
        print(digest(result))
        return
    result = (
        calibration(args.data, args.pin)
        if args.action == "calibrate"
        else plan(args.data, args.axes)
    )
    if args.action in ("run", "calibrate"):
        from .missing_capture import capture

        result = capture(result, args.pin, args.folder, args.checkpoint)
    elif args.action == "audit":
        from .boundary_audit import audit

        result = audit(result, args.axes, args.pin, args.folder, args.checkpoint)
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
