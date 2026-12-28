"""Command-line boundary for runtime exports, project storage and comparison."""

from pathlib import Path

from . import canon, runtime, runtime_journal
from .compare import compare_traces
from .claims import verify_field

ACTIONS = (
    "trace",
    "trace-save",
    "trace-load",
    "trace-diff",
    "export-record",
    "verify-record",
    "verify-field",
    "canon-issue",
    "canon-verify",
)


def register(sub):
    runtime.register(sub)
    field = sub.add_parser(
        "verify-field", help="Compare one JSON claim with an observed tool result"
    )
    field.add_argument("trace", type=Path)
    field.add_argument("--arguments", type=Path, required=True, help="Expected call arguments JSON")
    field.add_argument("--result", type=Path, help="Disclosed tool result JSON")
    field.add_argument("--response", type=Path, help="Exact original response bytes, JSON object")
    for name in ("checkpoint", "run", "attempt", "tool", "field"):
        field.add_argument("--" + name, required=True)
    issue = sub.add_parser(
        "export-record", aliases=["canon-issue"], help="Export a portable A17 exact-answer record"
    )
    issue.add_argument("trace", type=Path, help="Plain runtime export")
    issue.add_argument("result", type=Path, help="Disclosed lookup JSON, or JSON null if absent")
    verify = sub.add_parser(
        "verify-record", aliases=["canon-verify"], help="Check a portable A17 record"
    )
    verify.add_argument("record", type=Path)
    verify.add_argument("--pin", help="Independently retained whole-record SHA-256")
    record = sub.add_parser(
        "trace-save", help="Append a complete runtime prefix to a named project"
    )
    record.add_argument("file", type=Path)
    record.add_argument("--expected-version", required=True, type=int)
    record.add_argument("--checkpoint", help="Independently retained trace digest")
    record.add_argument(
        "--agent-report",
        action="store_true",
        help="Read trace and probe from a Vitryc agent report",
    )
    recover = sub.add_parser(
        "trace-load", help="Recover one project runtime version without execution"
    )
    recover.add_argument("run")
    recover.add_argument("--version", type=int, required=True)
    recover.add_argument("--checkpoint", help="Independently retained trace digest")
    diff = sub.add_parser(
        "trace-diff", help="Compare two validated exports by event order and attempt ID"
    )
    for side in ("before", "after"):
        diff.add_argument(side, type=Path)
        diff.add_argument(f"--{side}-checkpoint", help=f"Independent digest for {side}")


def command(args):
    if args.action == "verify-field":
        response = None
        if args.response:
            with args.response.open("rb") as stream:
                response = stream.read(runtime.MAX_BYTES + 1)
        return verify_field(
            runtime.read(args.trace),
            checkpoint=args.checkpoint,
            run=args.run,
            attempt=args.attempt,
            tool=args.tool,
            field=args.field,
            arguments=runtime.read(args.arguments),
            result=runtime.read(args.result) if args.result else None,
            response=response,
        )
    if args.action in ("export-record", "canon-issue"):
        return canon.issue(runtime.read(args.trace), runtime.read(args.result))
    if args.action in ("verify-record", "canon-verify"):
        record = canon.read(args.record)
        verdict = canon.verify(record, pin=args.pin)
        return {"verdict": verdict, "pin": canon.pin(record), "pinned": args.pin is not None}
    if args.action == "trace-diff":
        return compare_traces(
            runtime.read(args.before),
            runtime.read(args.after),
            before_checkpoint=args.before_checkpoint,
            after_checkpoint=args.after_checkpoint,
        )
    if args.action in ("trace-save", "trace-load"):
        if args.project is None:
            raise ValueError("Use --project to select the runtime journal")
        if args.action == "trace-load":
            result = runtime_journal.load(args.run, args.version, checkpoint=args.checkpoint)
        else:
            exported = runtime.read(args.file)
            if args.agent_report:
                if not isinstance(exported, dict) or not isinstance(exported.get("trace"), dict):
                    raise ValueError("Expected an agent report with trace and probe")
                trace_data = exported["trace"]
                runtime.verify_neural(
                    trace_data,
                    exported.get("probes"),
                    checkpoint=args.checkpoint
                    if args.checkpoint is not None
                    else trace_data.get("checkpoint"),
                )
                exported = trace_data
            elif args.checkpoint is not None:
                runtime.replay(exported, checkpoint=args.checkpoint)
            result = runtime_journal.save(exported, expected_version=args.expected_version)
    else:
        exported = runtime.read(args.file)
        if args.neural_report:
            if (
                args.step is not None
                or not args.checkpoint
                or len(args.neural_report) > runtime.MAX_EVENTS
            ):
                raise ValueError("Check neural reports on the complete trace with --checkpoint")
            result = runtime.verify_neural(
                exported, [runtime.read(p) for p in args.neural_report], checkpoint=args.checkpoint
            )
        else:
            result = runtime.replay(exported, checkpoint=args.checkpoint, step=args.step)
    return result
