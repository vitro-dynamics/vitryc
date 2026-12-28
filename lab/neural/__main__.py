"""Vitryc Neural Lab by Vitro Dynamics Limited. No network or model download commands."""

import argparse
import json
from pathlib import Path
import sys

from vitryc.adapters import _id
from .protocol import DEFAULT, SPLITS, digest, read, validate
from .replay import export, replay


def _parse():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="mode", required=True)
    commands.add_parser("calibrate", help="Run offline synthetic attribution checks")
    commands.add_parser("models", help="List exact optional checkpoint pins")
    check = commands.add_parser("check", help="Validate a paired panel before inference")
    run = commands.add_parser(
        "run", help="Measure one existing local model and write a new private directory"
    )
    run.add_argument("checkpoint", type=Path)
    run.add_argument("output", type=Path)
    run.add_argument(
        "--pin",
        help="Verify all model files against a built-in pin instead of --model and --revision",
    )
    run.add_argument(
        "--window",
        type=int,
        nargs=2,
        metavar=("FIRST", "LAST"),
        help="Inclusive zero-based block range (default: middle fifth)",
    )
    run.add_argument("--model", help="Non-sensitive model label")
    serve = commands.add_parser("serve", help="Open the local experiment canvas backend")
    serve.add_argument("--page", type=Path, default=Path("Neural.html"))
    serve.add_argument("--output", type=Path, default=Path("runs"))
    serve.add_argument("--port", type=int, default=0)
    serve.add_argument(
        "--checkpoint",
        action="append",
        default=[],
        metavar="PIN=PATH",
        help="Allow an existing pinned checkpoint; repeat for more models",
    )
    run.add_argument("--revision", help="Operator-verified snapshot or revision identifier")
    run.add_argument("--device", choices=("cpu", "cuda"), default="cpu")
    run.add_argument("--threads", type=int, default=5)
    run.add_argument(
        "--full-pass",
        action="store_true",
        help="Recompute every position instead of running a cached suffix",
    )
    audit = commands.add_parser(
        "audit", help="Recompute a complete run offline; no weights required"
    )
    audit.add_argument("output", type=Path)
    for cmd in (run, audit):
        cmd.add_argument(
            "--require-exchange",
            action="store_true",
            help="Exit 1 for a valid run without a replicated exchange",
        )
    for cmd in (check, run, audit):
        cmd.add_argument("--panel", type=Path, default=DEFAULT)
    score = commands.add_parser(
        "score",
        help="Score paired decisions from another instrumented backend without loading weights",
    )
    score.add_argument("study", type=Path)
    score.add_argument("output", type=Path, help="New private directory for JSON and HTML")
    sensitivity = commands.add_parser(
        "sensitivity", help="Test wording, position and answer mapping on 160 native decisions"
    )
    sensitivity.add_argument("output", type=Path, help="New directory, or existing run for --audit")
    sensitivity.add_argument("--pin", required=True)
    mode = sensitivity.add_mutually_exclusive_group(required=True)
    mode.add_argument("--checkpoint", type=Path)
    mode.add_argument("--audit", action="store_true")
    domains = commands.add_parser(
        "domains", help="Cross-fit twelve synthetic domains or replay a finished study"
    )
    domains.add_argument("output", type=Path)
    domains.add_argument("--pin", required=True, choices=("mini", "q25", "small", "smol", "four"))
    action = domains.add_mutually_exclusive_group(required=True)
    action.add_argument("--checkpoint", type=Path)
    action.add_argument("--audit", action="store_true")
    return parser.parse_args()


def _domains(args):
    from tools.model_checks.domains import run
    from tools.model_checks.check_domains import audit

    evidence = args.output / "evidence"
    report = args.output / "summary.json"
    if not args.audit:
        args.output.mkdir(mode=0o700)
        run(args.pin, evidence, args.output / "private-weights", path=args.checkpoint)
    result = audit(args.pin, evidence)
    if args.audit:
        if digest(result) != digest(read(report)):
            raise ValueError("Domain report differs from capture")
    else:
        with report.open("x") as stream:
            print(json.dumps(result, indent=2, sort_keys=True), file=stream)
    print(
        json.dumps(
            {
                k: result[k]
                for k in ("overall", "visible", "transfer", "prediction", "rollback", "deploy")
            },
            indent=2,
        )
    )


def _sensitivity(args):
    from .sensitivity import diagnostics, native, score
    from .snapshots import verify, catalog

    if args.pin not in catalog():
        raise ValueError("Unknown snapshot pin")
    log = args.output / "attempts.jsonl"
    summary = args.output / "summary.json"
    if not args.audit:
        verify(args.checkpoint, args.pin)
        args.output.mkdir(mode=0o700)
        native(args.pin, args.checkpoint, log)
    result = score(log, args.pin)
    result["diagnostics"] = diagnostics(result)
    if args.audit:
        if digest(result) != digest(read(summary)):
            raise ValueError("Sensitivity report differs from log")
    else:
        with summary.open("x") as f:
            print(json.dumps(result, indent=2, sort_keys=True), file=f)
    print(json.dumps(result["diagnostics"], indent=2))


def _models(args):
    from .snapshots import catalog

    print(json.dumps(catalog(), indent=2))


def _calibrate(args):
    from .calibration import calibrate

    result = calibrate()
    print(json.dumps(result, indent=2))
    if not result["passed"]:
        raise SystemExit(1)


def _score(args):
    from lab.studies.localization import localize
    from lab.studies.localization_report import html

    study = read(args.study)
    finding = localize(study)
    args.output.mkdir(mode=0o700)
    with (args.output / "report.html").open("x", encoding="utf8") as stream:
        stream.write(html(study, finding))
    with (args.output / "finding.json").open("x", encoding="utf8") as stream:
        print(json.dumps(finding, indent=2), file=stream)
    print(json.dumps({name: item["status"] for name, item in finding["sites"].items()}, indent=2))


def _run(args, panel):
    from .capture import capture

    if not 1 <= args.threads <= 64:
        raise ValueError("Choose 1–64 CPU threads")
    pin = None
    if args.pin is not None:
        from .snapshots import catalog, verify

        if args.model is not None or args.revision is not None or args.pin not in catalog():
            raise ValueError("Choose a known --pin without --model or --revision")
        pin = verify(args.checkpoint, args.pin)
        row = catalog()[args.pin]
        args.model, args.revision = row["model"], row["revision"]
    elif not (args.model and args.revision):
        raise ValueError("Provide --pin or both --model and --revision")
    capture(
        args.checkpoint,
        panel,
        args.output,
        _id(args.model),
        _id(args.revision),
        args.threads,
        args.device,
        full_pass=args.full_pass,
        pin=pin,
        window=args.window,
    )
    return export(args.output, panel)


def _serve(args):
    from .server import serve
    from .snapshots import catalog

    pins = {}
    for item in args.checkpoint:
        key, _, path = item.partition("=")
        if key in pins or key not in catalog() or not path or not Path(path).expanduser().is_dir():
            raise ValueError("Use a unique PIN=PATH for each local checkpoint")
        pins[key] = Path(path).expanduser().resolve()
    if not 0 <= args.port <= 65535:
        raise ValueError("Choose a port from 0 to 65535")
    serve(args.page, args.output, pins, args.port)


def main():
    args = _parse()
    actions = {
        "serve": _serve,
        "domains": _domains,
        "sensitivity": _sensitivity,
        "models": _models,
        "calibrate": _calibrate,
        "score": _score,
    }
    if args.mode in actions:
        return actions[args.mode](args)
    panel = validate(read(args.panel))
    if args.mode == "check":
        print("Panel SHA256:", digest(panel))
        print("Planned decisions:", 10 * sum(len(panel[k]) for k in SPLITS))
        return
    if args.mode == "run":
        report = _run(args, panel)
    else:
        study, report = replay(args.output, panel)
        if digest(read(args.output / "study.json")) != digest(study) or digest(
            read(args.output / "summary.json")
        ) != digest(report):
            raise ValueError("Stored findings differ from capture")
        print("Offline replay matches recorded findings.")
    print(json.dumps({k: report[k] for k in ("outcome", "baseline")}, indent=2))
    for name, site in report["localization"]["sites"].items():
        print(name, site["status"])
    if args.require_exchange and report["outcome"] != "replicated_exchange":
        raise SystemExit(1)


if __name__ == "__main__":
    try:
        main()
    except (
        OSError,
        ValueError,
        ImportError,
        KeyError,
        TypeError,
        RuntimeError,
        RecursionError,
        OverflowError,
        StopIteration,
        IndexError,
    ) as exc:
        print("No verified result:", exc, file=sys.stderr)
        raise SystemExit(2)
