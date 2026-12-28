"""Source/Compose workbench only. This package is never included in the SDK wheel."""

from dataclasses import asdict
import json
from pathlib import Path
import sys

from vitryc import adapters
from lab import bridge
from lab.dashboard import access
from lab.payments import adapters as payment_input, core, scenarios
from lab.studies import pilot
from lab.payments.comparison import review
from lab.studies.impact import benchmark
from lab.studies.experiments import EXPERIMENTS
from lab.payments.planner import analyze, plan


def register(add):
    accounts = add("access-init", help="Generate local accounts in a new private directory")
    accounts.add_argument("directory", type=Path)
    accounts.add_argument("users", nargs="+", metavar="NAME:ROLE")
    diagnostic = add("localize", help="Check paired neural interventions and replication offline")
    diagnostic.add_argument("study", type=Path)
    diagnostic.add_argument("--html", type=Path, help="Write a new private inspection page")
    add("demo", help="run the legacy payment examples")
    for number, (name, _) in EXPERIMENTS.items():
        add("experiment" + number, help=name)
    poc = add("poc", help="List or replay a recorded Qwen or simulated hosted history")
    poc.add_argument("case", nargs="?")
    mode = poc.add_mutually_exclusive_group()
    mode.add_argument("--through", type=int, help="Last included second")
    mode.add_argument("--graph", action="store_true", help="Full incident history for the archive")
    add("benchmark", help="measure elapsed time on this machine")
    add("pilot", help="timed offline coding review").add_argument("--seed", required=True, type=int)
    for action in ("verify", "analyze", "plan"):
        add(
            action, help=f"{action} a legacy payment scenario (JSON file or - for stdin)"
        ).add_argument("file")
    server = add("serve", help="start local web UI")
    server.add_argument("--port", type=int, default=8765)
    server.add_argument(
        "--guard-ledger", type=Path, help="Read-only trust playback; requires --accounts"
    )
    server.add_argument(
        "--accounts", type=Path, help="Require local HTTP accounts created with access-init"
    )
    server.add_argument(
        "--allow-otlp",
        action="store_true",
        help="Accept bounded OTLP JSON exports at POST /v1/traces",
    )
    server.add_argument(
        "--read-only", action="store_true", help="Disable all HTTP journal writes, including /save"
    )
    server.add_argument(
        "--allow-ingest",
        action="store_true",
        help="Enable explicit GraphQL saves for a named project",
    )
    server.add_argument(
        "--container", action="store_true", help="container network only: bind all interfaces"
    )
    add("reports", help="rebuild snapshots in lab/reports/").add_argument(
        "--check", action="store_true"
    )
    add("review", help="run a human pilot").add_argument("--seed", type=int, required=True)
    summary = add("pilot-summary", help="Score a preassigned block of paired reviewer sessions")
    summary.add_argument("sessions", nargs="+", type=Path)
    summary.add_argument("--first-seed", type=int, default=4)
    summary.add_argument("--count", type=int, default=4)
    replay = add(
        "measure", help="Compare logical evidence reads on the frozen or a new public cohort"
    )
    replay.add_argument("--cohort", type=Path)


def demo():
    passed = 0
    for n, (name, expected, *_) in enumerate(scenarios.CASES, 1):
        finding = core.verify(payment_input.parse(scenarios.scenario(n)))
        match = finding.status == expected
        passed += int(match)
        print(
            f"A{n:02d}  {name:34} {finding.status:10} {'OK' if match else 'EXPECTED ' + expected}"
        )
    print(f"{passed}/{len(scenarios.CASES)} simulated cases matched.")
    return int(passed != len(scenarios.CASES))


def reports(check):
    failed = False
    for name, run in EXPERIMENTS.values():
        path = Path("lab/reports") / (name + ".json")
        data = json.dumps(run(), indent=2) + "\n"
        if check:
            if not path.exists() or path.read_text(encoding="utf-8") != data:
                print(f"Stale: {path}", file=sys.stderr)
                failed = True
                continue
        else:
            path.parent.mkdir(exist_ok=True)
            path.write_text(data, encoding="utf-8")
        print(f"{path} OK")
    return int(failed)


def run(args, parser):
    if args.action == "serve":
        from lab.dashboard.dashboard import serve

        if not 0 <= args.port <= 65535:
            parser.error("Choose a port in 0..65535")
        if args.allow_ingest or args.allow_otlp:
            if args.project is None:
                parser.error("Explicit ingestion requires a named --project")
            if args.read_only:
                parser.error("--read-only cannot be combined with ingestion")
        if args.guard_ledger and not args.accounts:
            parser.error("--guard-ledger requires --accounts")
        serve(
            args.port,
            guard_ledger=args.guard_ledger,
            container=args.container,
            allow_ingest=args.allow_ingest,
            allow_otlp=args.allow_otlp,
            users=access.load(args.accounts) if args.accounts else None,
            read_only=args.read_only,
        )
        return 0
    if args.action == "reports":
        return reports(args.check)
    if args.action == "localize":
        from lab.studies.localization import localize

        with args.study.open("rb") as stream:
            raw = stream.read(8 * 1024**2 + 1)
        if len(raw) > 8 * 1024**2:
            raise ValueError("Contrast study exceeds 8 MiB")
        study = adapters.document(raw.decode("utf-8"))
        result = localize(study)
        if args.html:
            from vitryc.commands.trials import _publish
            from lab.studies.localization_report import html

            _publish(args.html, html(study, result))
        return result
    if args.action == "pilot-summary":
        from lab.studies.cohort import summarize

        sessions = (
            adapters.document(sys.stdin.read())
            if args.sessions == [Path("-")]
            else [adapters.document(path.read_text(encoding="utf-8")) for path in args.sessions]
        )
        if not isinstance(sessions, list) or not sessions:
            raise ValueError("Expected session files or a JSON array on stdin")
        result = summarize(sessions, args.first_seed, args.count)
    elif args.action == "measure":
        from lab.studies import measure

        result = measure.benchmark(args.cohort) if args.cohort else measure.benchmark()
        for name in ("external", "branch", "withheld"):
            result[name].pop("attempts")
    elif args.action == "access-init":
        result = access.create(args.directory, args.users)
    elif args.action == "benchmark":
        result = benchmark()
    elif args.action == "poc":
        if not args.case and (args.graph or args.through is not None):
            parser.error("Choose a case to replay")
        if not args.case:
            result = bridge.catalog()
        else:
            result = (
                bridge.graph(args.case) if args.graph else bridge.replay(args.case, args.through)
            )
    elif args.action == "pilot":
        result = pilot.review(args.seed)
    elif args.action == "review":
        result = review(args.seed)
    elif args.action in ("verify", "analyze", "plan"):
        evidence = (
            payment_input.loads(sys.stdin.read())
            if args.file == "-"
            else payment_input.load(args.file)
        )
        if args.action == "verify":
            result = asdict(core.verify(evidence))
        else:
            result = (analyze if args.action == "analyze" else plan)(evidence)
    elif args.action and args.action.startswith("experiment"):
        result = EXPERIMENTS[args.action[len("experiment") :]][1]()
    elif args.action == "demo":
        return demo()
    else:
        parser.error("Unregistered workbench command")
    return result
