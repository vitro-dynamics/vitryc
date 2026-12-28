"""Explicit imports from external systems and offline evidence mappings."""

from pathlib import Path
import sys

from vitryc import adapters
from vitryc.integrations import git_evidence, connectors, coding, otel


def register(add):
    git = add(
        "git", help="Read committed changes from a local Git checkout without executing a build"
    )
    git.add_argument("base")
    git.add_argument("head")
    git.add_argument("--repo", default=".")
    github = add("github", help="Normalize one exported GitHub Actions run for ci-v1")
    fetch = add("fetch-actions", help="GET one explicit GitHub.com Actions attempt using GH_TOKEN")
    fetch.add_argument(
        "--public", action="store_true", help="Public GitHub.com request; never send a token"
    )
    github.add_argument("file", help="REST workflow-run JSON file or - for stdin")
    for cmd in (github, fetch):
        for key in ("repository", "head"):
            cmd.add_argument("--" + key, required=True)
        for key in ("workflow", "run-id", "attempt"):
            cmd.add_argument("--" + key, required=True, type=int)
    github.add_argument("--known", required=True, type=int)
    coding = add("coding", help="Review a coding task or emit its graph")
    coding.add_argument("file")
    coding.add_argument("--graph", action="store_true")
    capture = add("capture-otlp", help="Convert one OTLP/JSON trace to a Studio metadata capture")
    capture.add_argument("file", help="OTLP/JSON file or - for stdin")
    capture.add_argument("--run", required=True, help="Non-sensitive run label")
    otel = add("otel", help="Normalize a telemetry export")
    otel.add_argument("file")
    otel.add_argument("--known", required=True, type=int)
    otel.add_argument("--trace-id")
    otel.add_argument("--require-parents", action="store_true")


def run(args, parser):
    if args.action == "fetch-actions":
        from vitryc.integrations.actions import collect

        result = collect(
            args.repository, args.head, args.workflow, args.run_id, args.attempt, public=args.public
        )
    elif args.action == "github":
        payload = adapters.document(
            sys.stdin.read() if args.file == "-" else Path(args.file).read_text(encoding="utf-8")
        )
        result = connectors.GitHubRun(
            args.repository, args.head, args.workflow, args.run_id, args.attempt, args.known
        ).normalize(payload)
    elif args.action == "git":
        result = git_evidence.observe(args.base, args.head, repo=args.repo)
    else:
        obj = adapters.document(
            sys.stdin.read() if args.file == "-" else Path(args.file).read_text(encoding="utf-8")
        )
        if args.action == "coding":
            result = coding.build(obj)[0] if args.graph else coding.audit(obj)
        elif args.action == "capture-otlp":
            from vitryc.capture import from_otlp

            result = from_otlp(obj, run=args.run)
        elif args.action == "otel":
            result = otel.ingest(obj, args.known, args.trace_id, args.require_parents)
    return result
