"""CLI for named verification tasks, independent of application orchestration."""

from pathlib import Path
import sys
from vitryc import workspace
from vitryc.adapters import document
from vitryc.sdk.tasks import Tasks


def register(add):
    score = add("scorecard", help="Task correctness and evidence coverage at one cut")
    score.add_argument("--known", type=int, required=True)
    score.add_argument(
        "--summary",
        action="store_true",
        help="Show a compact human-readable report instead of JSON",
    )
    mode = score.add_mutually_exclusive_group()
    mode.add_argument(
        "--template", action="store_true", help="Emit an unlabeled, pinned task roster"
    )
    mode.add_argument("--references", help="Complete adjudicated task roster JSON, or -")
    root = add("task", help="Track evidence, inspect pending work and replay decisions")
    commands = root.add_subparsers(dest="operation", required=True)
    for name in (
        "create",
        "claim",
        "observe",
        "escalate",
        "status",
        "pending",
        "plan",
        "playback",
        "records",
    ):
        cmd = commands.add_parser(name)
        if name != "pending":
            cmd.add_argument("id")
        if name not in ("create", "observe"):
            cmd.add_argument("--known", type=int, required=True)
        if name in ("claim", "observe", "escalate"):
            cmd.add_argument("--request", required=True)
            cmd.add_argument("--expected-version", type=int, required=True)
        _options(cmd, name)


def _options(cmd, name):
    if name == "create":
        for k in ("contract", "pin", "model"):
            cmd.add_argument("--" + k, required=True)
        cmd.add_argument("--at", type=int, required=True)
    elif name == "claim":
        cmd.add_argument("assertion", choices=["clear", "violation"])
        cmd.add_argument("--actor", required=True)
    elif name == "observe":
        cmd.add_argument("event")
        cmd.add_argument("--expires", type=int)
        cmd.add_argument("--cost", type=int, default=0)
        cmd.add_argument("--exposure", type=int, default=0)
    elif name == "escalate":
        cmd.add_argument("reason")
    elif name == "pending":
        cmd.add_argument("--after", default="")
        cmd.add_argument("--limit", type=int, default=50)
    elif name == "plan":
        cmd.add_argument("--offers")
        cmd.add_argument("--objective", choices=["cost", "exposure"], default="cost")
        cmd.add_argument("--budget", type=int)
    else:
        cmd.add_argument("--version", type=int)


def _json(path, limit=65536):
    if path == "-":
        raw = sys.stdin.buffer.read(limit + 1)
    else:
        with Path(path).open("rb") as stream:
            raw = stream.read(limit + 1)
    if len(raw) > limit:
        raise ValueError(f"Use at most {limit} bytes of UTF-8 JSON")
    return document(raw.decode("utf-8"))


def _rate(rate):
    if rate["of"] == 0:
        return "not measured"
    return f"{rate['percent']:.2f}% ({rate['n']}/{rate['of']})"


def _scorecard(tasks, args):
    if args.template:
        if args.summary:
            raise ValueError("Use either --template or --summary")
        return tasks.reference_template(known=args.known)
    refs = _json(args.references, 8 * 1024**2) if args.references is not None else None
    if args.references is not None and not isinstance(refs, dict):
        raise ValueError("Supply a task roster")
    report = tasks.scorecard(known=args.known, references=refs)
    if not args.summary:
        return report
    total = report["overall"]
    print(f"Tasks: {total['attempts']}  |  Known through {args.known}")
    for label, rate in (
        ("Answer correctness", total["correctness"]),
        ("Reference coverage", total["reference_coverage"]),
        ("Evidence coverage", total["evidence"]["coverage"]),
        ("Wrong answers detected", total["wrong_answers"]["detected"]),
    ):
        print(f"{label:24} {_rate(rate)}")
    print(
        f"Unlabeled: {total['ungraded']}  |  No answer: {total['no_answer']}  |  Evidence unknown: {total['evidence']['unknown']}"
    )
    print(
        f"Wrongly supported: {total['wrong_answers']['incorrectly_supported']}  |  Correct refuted: {total['correct_answers_refuted']['n']} (graded only)"
    )
    for name, result in report["by_model"].items():
        print(f"  {ascii(name)}: {_rate(result['correctness'])}, {result['ungraded']} unlabeled")
    return 0


def run(args, parser):
    tasks = Tasks(workspace.current.get())
    if args.action == "scorecard":
        return _scorecard(tasks, args)
    action = args.operation
    if action == "pending":
        return tasks.pending(known=args.known, after=args.after, limit=args.limit)
    if action == "create":
        task = tasks.create(
            args.id, contract=args.contract, pin=args.pin, at=args.at, model=args.model
        )
        return task.status(known=0, version=1)
    task = tasks.get(args.id)
    if action in ("status", "playback", "records"):
        return getattr(task, action)(known=args.known, version=args.version)
    if action == "plan":
        return task.plan(
            known=args.known,
            offers=_json(args.offers) if args.offers else [],
            objective=args.objective,
            budget=args.budget,
        )
    write = dict(request=args.request, expected_version=args.expected_version)
    if action == "claim":
        return task.claim(args.assertion, actor=args.actor, known=args.known, **write)
    if action == "escalate":
        return task.escalate(args.reason, known=args.known, **write)
    return task.observe(
        _json(args.event), expires=args.expires, cost=args.cost, exposure=args.exposure, **write
    )
