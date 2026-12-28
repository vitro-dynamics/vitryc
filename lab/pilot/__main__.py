"""The refund pilot kit. See docs/pilot.md. Everything runs on this computer, read-only.

python -m lab.pilot sizes                       What each test size can and can't show
python -m lab.pilot census CENSUS.csv           Stage 0: go or stop
python -m lab.pilot check EXPORT                Validate an export folder
python -m lab.pilot recheck EXPORT --seed N     Cases for the blind second look
python -m lab.pilot withhold EXPORT --seed N --out FOLDER
python -m lab.pilot plan EXPORT --reviewers A B C --seed N --out SHEET.csv
python -m lab.pilot collect EXPORT SHEET.csv --reviewers A B C --seed N --out reviews.csv
python -m lab.pilot studio EXPORT --out FOLDER  One Studio import file per case
python -m lab.pilot send FOLDER --url http://127.0.0.1:PORT   (token on standard input)
python -m lab.pilot sheets EXPORT --out FOLDER  One SQL case sheet per case
python -m lab.pilot score EXPORT                Totals and a decision
python -m lab.pilot demo FOLDER                 All of it, on invented data
"""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
import sys
from typing import Any

from lab.pilot import census, demo, design, engine, review_plan, rival, score
from lab.pilot.intake import dump, load, outside_git, table, write_private


def _show(value: Any) -> None:
    print(json.dumps(value, indent=2, ensure_ascii=False))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m lab.pilot",
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    commands = parser.add_subparsers(dest="command", required=True)

    def add(name: str, *paths: str, seed: bool = False, out: bool = False, people: bool = False):  # type: ignore[no-untyped-def]
        command = commands.add_parser(name)
        for path in paths:
            command.add_argument(path, type=Path)
        if seed:
            command.add_argument("--seed", type=int, required=True)
        if out:
            command.add_argument("--out", type=Path, required=True)
        if people:
            command.add_argument("--reviewers", nargs="+", required=True)
        return command

    add("sizes")
    add("census", "file")
    add("check", "export")
    add("recheck", "export", seed=True)
    add("withhold", "export", seed=True, out=True)
    add("plan", "export", seed=True, out=True, people=True)
    add("collect", "export", "sheet", seed=True, out=True, people=True)
    add("studio", "export", out=True)
    add("send", "folder").add_argument("--url", required=True)
    add("sheets", "export", out=True)
    add("score", "export")
    add("demo", "folder")
    args = parser.parse_args(argv)
    try:
        return _run(args)
    except (ValueError, OSError, csv.Error) as problem:
        print(f"Stopped: {problem}", file=sys.stderr)
        return 2


def _run(args: argparse.Namespace) -> int:
    if args.command == "sizes":
        print(design.report())
    elif args.command == "census":
        _show(census.count(census.read(args.file)))
    elif args.command == "send":
        token = sys.stdin.readline().strip()
        print(
            f"Studio opened {engine.send(args.folder, args.url, token)} cases with matching pins."
        )
    elif args.command == "demo":
        results = demo.build(outside_git(args.folder))
        for name, result in results.items():
            print(f"{name}: {result['decision']}. {result['because']}")
        print("Invented data. None of this is evidence about real refunds.")
    else:
        export = load(args.export)
        if args.command == "check":
            _show(
                {
                    "cases": len(export.cases),
                    "input_sha256": export.digest,
                    "size": export.size._asdict(),
                }
            )
        elif args.command == "recheck":
            print("case_id", *score.recheck(export, args.seed), sep="\n")
        elif args.command == "withhold":
            made = review_plan.withhold(export, args.seed)
            manifest = {**export.manifest, "registered_cases": len(made["cases"])}
            dump(outside_git(args.out), manifest, **made)
        elif args.command == "plan":
            tasks = review_plan.plan(export.cases, args.reviewers, args.seed)
            write_private(outside_git(args.out), review_plan.sheet(tasks))
        elif args.command == "collect":
            tasks = review_plan.plan(export.cases, args.reviewers, args.seed)
            rows = review_plan.collect(args.sheet.read_text(encoding="utf-8-sig"), tasks)
            write_private(outside_git(args.out), table("reviews.csv", rows))
        elif args.command == "studio":
            print(f"Wrote {engine.save(export, args.out)} Studio files.")
        elif args.command == "sheets":
            return rival.main([str(args.export), "--out", str(args.out)])
        else:
            _show(score.score(export))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
