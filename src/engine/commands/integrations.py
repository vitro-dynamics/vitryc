"""Local configuration, metadata tools and evidence checks for pipelines."""

from dataclasses import asdict
from pathlib import Path
import sys

from vitryc import GitHubRun, EventExport, Vitryc
from vitryc.adapters import document
from vitryc.settings import load


def register(add):
    config = add("config", help="Validate and print effective JSON settings (no secrets)")
    mcp = add("mcp", help="Serve read-only MCP tools over stdio (requires the MCP SDK)")
    mcp.add_argument(
        "--studio-url",
        type=str,
        default=None,
        help="Vitryc Studio URL (or VITRYC_STUDIO_URL + VITRYC_API_KEY) for GraphQL run inspection & audits",
    )
    mcp.add_argument(
        "--project",
        type=str,
        default=None,
        help="Studio project slug for GraphQL mode (default: VITRYC_PROJECT or 'default')",
    )
    mcp.add_argument(
        "--db",
        type=str,
        default=None,
        help="Optional PostgreSQL 17 DSN (or VITRYC_STUDIO_DSN env) / local traces DB for run inspection & audits",
    )
    audit = add(
        "check",
        aliases=["audit"],
        help="Run a zero-write counterfactual check/audit report on a recorded execution (via --studio-url or --db)",
    )
    audit.add_argument("run_id", help="Recorded execution run ID to check")
    audit.add_argument(
        "--studio-url",
        type=str,
        default=None,
        help="Vitryc Studio URL (or VITRYC_STUDIO_URL + VITRYC_API_KEY)",
    )
    audit.add_argument(
        "--project",
        type=str,
        default=None,
        help="Studio project slug for GraphQL mode (default: VITRYC_PROJECT or 'default')",
    )
    audit.add_argument(
        "--db",
        type=str,
        default=None,
        help="PostgreSQL 17 DSN (or VITRYC_STUDIO_DSN env) or local traces SQLite DB",
    )
    compare = add(
        "diff",
        help="Compare two recorded or forked executions side by side across phases (via --studio-url or --db)",
    )
    compare.add_argument("original_run_id", help="Original recorded run ID")
    compare.add_argument("experiment_run_id", help="Forked or candidate run ID")
    compare.add_argument(
        "--studio-url",
        type=str,
        default=None,
        help="Vitryc Studio URL (or VITRYC_STUDIO_URL + VITRYC_API_KEY)",
    )
    compare.add_argument(
        "--project",
        type=str,
        default=None,
        help="Studio project slug for GraphQL mode (default: VITRYC_PROJECT or 'default')",
    )
    compare.add_argument(
        "--db",
        type=str,
        default=None,
        help="PostgreSQL 17 DSN (or VITRYC_STUDIO_DSN env) or local traces SQLite DB",
    )
    check = add(
        "check-json", help="Verify a JSON event export or native trace with a configured starter"
    )
    actions = add(
        "check-actions", help="Check one GitHub Actions REST export against a trusted selection"
    )
    for command in (config, mcp, check, actions):
        command.add_argument("--config", type=Path, help="Operator JSON file (or VITRYC_CONFIG)")
    actions.add_argument("file", nargs="?", help="REST workflow-run export or - for stdin")
    actions.add_argument(
        "--fetch",
        action="store_true",
        help="Read the selected attempt from GitHub.com with GH_TOKEN",
    )
    actions.add_argument(
        "--public", action="store_true", help="Fetch without credentials (requires --fetch)"
    )
    check.add_argument("file", help="JSON file or - for stdin")
    for command in (check, actions):
        command.add_argument("--known", type=int, help="Observation cutoff")
    check.add_argument("--at", type=int, help="Action cutoff")
    check.add_argument(
        "--native", action="store_true", help="Read run/model/events instead of mapping records"
    )
    check.add_argument(
        "--studio", action="store_true", help="Emit a Studio playback request instead of gating"
    )
    for name in ("repository", "head"):
        actions.add_argument("--" + name)
    for name in ("workflow", "run-id", "attempt"):
        actions.add_argument("--" + name, type=int)


def _read(path):
    payload = document(sys.stdin.read() if path == "-" else Path(path).read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("Expected a JSON object")
    return payload


def run(args, parser):
    if args.action == "mcp":
        from vitryc.integrations.mcp import main

        return main(args.config, args.db, studio_url=args.studio_url, project=args.project)
    if args.action in ("check", "audit"):
        from vitryc.integrations.mcp import (
            _audit_run,
            _gql_audit_run,
            _resolve_db_target,
            _resolve_studio_target,
        )

        studio_target = _resolve_studio_target(studio_url=args.studio_url, project=args.project)
        if studio_target is not None:
            return _gql_audit_run(studio_target, args.run_id)
        db_target = _resolve_db_target(args.db)
        if db_target is None:
            raise ValueError(
                "Specify --studio-url (or VITRYC_STUDIO_URL) or --db (or VITRYC_STUDIO_DSN) to check a run"
            )
        return _audit_run(db_target, args.run_id)
    if args.action == "diff":
        from vitryc.integrations.mcp import (
            _diff_runs,
            _gql_diff_runs,
            _resolve_db_target,
            _resolve_studio_target,
        )

        studio_target = _resolve_studio_target(studio_url=args.studio_url, project=args.project)
        if studio_target is not None:
            return _gql_diff_runs(studio_target, args.original_run_id, args.experiment_run_id)
        db_target = _resolve_db_target(args.db)
        if db_target is None:
            raise ValueError(
                "Specify --studio-url (or VITRYC_STUDIO_URL) or --db (or VITRYC_STUDIO_DSN) to compare runs"
            )
        return _diff_runs(db_target, args.original_run_id, args.experiment_run_id)
    settings = load(args.config)
    if args.action == "config":
        return asdict(settings)
    if args.action == "check-actions":
        if (args.file is None) != args.fetch or (args.public and not args.fetch):
            raise ValueError("Supply an export or use --fetch [--public], not both")
        # Never take the expected identity from the export being checked.
        fields = asdict(settings.github)
        fields.update({k: getattr(args, k) for k in fields if getattr(args, k) is not None})
        if args.fetch:
            from vitryc.integrations.actions import collect

            if args.known is not None:
                raise ValueError("A live check uses the actual observation time")
            fields.pop("known")
            trace = collect(**fields, public=args.public)
            known = trace["events"][0]["seen"]
            return Vitryc().verify(trace, contract="ci-v1", at=known, known=known)
        selector = GitHubRun(**fields)
        return Vitryc().verify(
            _read(args.file),
            adapter=selector,
            contract="ci-v1",
            at=selector.known,
            known=selector.known,
        )
    payload = _read(args.file)
    source = settings.json
    if source.starter not in settings.starters:
        raise ValueError("Enable json.starter in starters before checking this export")
    at = source.at if args.at is None else args.at
    known = source.known if args.known is None else args.known
    if not 0 <= at <= known <= 2**53 - 1:
        raise ValueError("Choose safe integer cutoffs with 0 <= at <= known")
    if args.native and set(payload) != {"run", "model", "events"}:
        raise ValueError("Expected exactly run, model, events")
    trace = payload if args.native else EventExport(source.mapping).normalize(payload)
    client, contract, _ = Vitryc.starter(
        source.starter, parameters=settings.policies.get(source.starter)
    )
    finding = client.verify(trace, contract=contract, at=at, known=known)
    if args.studio:
        return dict(starter=source.starter, trace=trace, at=at, known=known)
    return finding
