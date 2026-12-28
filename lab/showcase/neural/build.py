"""Build Studio's private, read-only neural investigation page from audited captures."""

from argparse import ArgumentParser
from hashlib import sha256
from html import escape
import json
import re
from subprocess import check_output
from pathlib import Path
from typing import Any
from tempfile import TemporaryDirectory

from neural_lab import calibration
from neural_lab.protocol import SPLITS, predict, site
from showcase.build import compile_page
from tools.model_checks import check_intervals, check_transfer, intervals
from tools.model_checks.readout import prompt
from lab.studies.localization import localize

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
Json = dict[str, Any]


def capture(log: Path, panels: Json, sites: Json, expected_digest: str) -> Json:
    """Use the original condition and case names so every cell maps to a log ID."""
    raw = log.read_bytes()
    if sha256(raw).hexdigest() != expected_digest:
        raise ValueError("Capture changed after audit")
    splits: Json = {}
    for split, cases in panels.items():
        rows = {row["id"]: dict(**row, scores={}, attempts={}) for row in cases}
        splits[split] = dict(sites=sites[split], rows=rows)
    for number, line in enumerate(raw.splitlines(), 1):
        event = json.loads(line)
        split, condition, name = event["id"].split("/", 2)
        row = splits[split]["rows"][name]
        if event["kind"] == "start":
            row["promptHash"] = event["prompt_sha256"]
        else:
            predict(event["logits"])  # reject ambiguous argmax
            row["scores"][condition] = event["logits"]
            row["attempts"][condition] = dict(
                line=number,
                finished=event["time"],
                tokens=event["input_tokens"],
                batchSeconds=event["batch_seconds"],
            )
    return dict(log=str(log.relative_to(ROOT)), sha256=expected_digest, panels=splits)


def sweep() -> Json:
    audit = check_intervals.audit()
    if audit != json.loads((intervals.ROOT / "summary.json").read_bytes()):
        raise ValueError("Interval results differ from archive")
    panels = {}
    for split, amounts in zip(SPLITS, (intervals.g.SEED, intervals.FRESH)):
        rows = intervals.g.paired(amounts)
        targets = intervals.g.indices(rows)
        panels[split] = [
            dict(
                id=row["id"],
                donor=donor["id"],
                word=row["id"].split("-")[-1],
                text=prompt(row),
                role="target" if i in targets else "control",
                expected=row["label"],
            )
            for i, (row, donor) in enumerate(zip(rows, intervals.g.opposite(rows)))
        ]
    sites = dict(
        discovery=list(intervals.INTERVALS), replication=intervals.sites(audit["shortest"])
    )
    return dict(
        study="101",
        model=audit["study"]["model"],
        revision=audit["study"]["revision"],
        depth=len(intervals.g.ALL),
        method="cached",
        shortest=audit["shortest"],
        command="python -B -m tools.model_checks.check_intervals",
        **capture(intervals.ROOT / "intervals.jsonl", panels, sites, audit["sha256"]),
    )


def transfers() -> list[Json]:
    audit = check_transfer.audit()
    if audit != json.loads((check_transfer.ROOT / "summary.json").read_bytes()):
        raise ValueError("Transfer results differ from archive")
    fixture = check_transfer.verify_fixture()
    panels = {
        split: [
            dict(
                id=f"{row['id']}/{side}",
                donor=f"{row['id']}/{other}",
                word=word,
                text=row[side],
                role=row["role"],
                expected=row["expected"],
            )
            for side, other, word in [("left", "right", "hold"), ("right", "left", "denial")]
            for row in fixture[split]
        ]
        for split in SPLITS
    }
    runs = []
    for key in ("fourteen", "four-full", "four", "small", "earlier", "smol"):
        folder = check_transfer.ROOT / key
        meta = json.loads((folder / "run.json").read_bytes())
        result = audit["runs"][key]
        sites = {split: [site(meta["depth"])[0]] for split in SPLITS}
        runs.append(
            dict(
                study="97b" if key == "four-full" else "97",
                model=meta["model"],
                revision=meta["revision"],
                depth=meta["depth"],
                method=meta.get("execution", "cached"),
                gate=result["outcome"],
                command="python -B -m tools.model_checks.check_transfer",
                **capture(folder / "attempts.jsonl", panels, sites, result["log_sha256"]),
            )
        )
    return runs


def controls() -> Json:
    # The repo's deterministic scorer fixture, not a capture or a model call.
    trials = []
    for family, expected, study in calibration.challenge():
        findings = localize(study)["sites"]
        trials.append(
            dict(
                family=family,
                expected=sorted(expected),
                selected=[k for k, v in findings.items() if v["status"] == "replicated_exchange"],
                sites={
                    name: {
                        split: dict(
                            exchanged=result[split]["exchanged_directions"],
                            missed=len(result[split]["baseline_not_reproduced"]),
                            failed=len(result[split]["failed_controls"]),
                            outside=len(result[split]["complement_changes"]),
                        )
                        for split in SPLITS
                    }
                    for name, result in findings.items()
                },
            )
        )
    return dict(
        summary=calibration.calibrate(),
        trials=trials,
        source="neural_lab/calibration.py",
        command="python -B -m neural_lab calibrate",
    )


def icons(html: str) -> str:
    glyphs = json.loads(check_output(["node", HERE / "icons.mjs"]))
    for key, svg in glyphs["buttons"].items():
        pattern = rf'(<button\b[^>]*\bid="{key}"[^>]*>)([^<]*)'

        def decorate(match):
            text = match[2].strip().removeprefix("+ ").strip("↑↓←→ ")
            return match[1] + svg + text

        html, count = re.subn(pattern, decorate, html)
        if count != 1:
            raise ValueError(f"Expected one icon target: {key}")
    bank = "".join(f'<span id="glyph-{name}">{svg}</span>' for name, svg in glyphs["nodes"].items())
    license_text = escape(glyphs["license"])
    return html.replace("<body>", f"<body><div hidden>{bank}<pre>{license_text}</pre></div>")


def build() -> str:
    data = dict(
        sweep=sweep(),
        transfers=transfers(),
        controls=controls(),
        defaultPanel=json.loads((ROOT / "neural_lab/payments.json").read_bytes()),
    )
    # Keep the distributable page standalone without an additional JS loader.
    with TemporaryDirectory() as temp:
        page = Path(temp)
        html = (HERE / "index.html").read_text()
        for part in ("quick", "bench", "panel", "canvas"):
            html = html.replace(part.upper() + "_BODY", (HERE / f"{part}.html").read_text())
        (page / "index.html").write_text(icons(html))
        for filename, suffix in (("app.ts", "ts"), ("style.css", "css")):
            parts = [
                filename,
                *(f"{p}.{suffix}" for p in ("quick", "bench", "panel", "graph", "canvas")),
            ]
            if suffix == "ts":
                parts.append("offline.ts")
            (page / filename).write_text("\n".join((HERE / p).read_text() for p in parts))
        return compile_page(page, data)


def standalone() -> str:
    # Standalone files do not have the companion suite's Studio.html sibling.
    return build().replace(
        'href="Studio.html" aria-label="Back to Vitryc Studio"',
        'href="#" aria-label="Neural Lab"',
    )


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    destination = parser.parse_args().output
    page = standalone()
    with destination.open("x", encoding="utf8") as stream:
        stream.write(page)
