"""CLI entry point for the standalone wheel and the optional source workbench."""

import argparse
import json
from pathlib import Path
import sqlite3
import sys

from vitryc import workspace, sdk
from vitryc.authorization import attest, guard, lifecycle, integrity
from vitryc.commands import decisions, history, inputs, integrations, projects, tasks, trials
from vitryc.journal import governance
from vitryc.observation import vitryc_run, commands as observation
from vitryc.rules import gate


def _register(sub, group):
    def add(*args, **kwargs):
        command = sub.add_parser(*args, **kwargs)
        command.set_defaults(handler=group.run)
        return command

    group.register(add)


def _parser(workbench=None):
    parser = argparse.ArgumentParser(
        description="Vitryc by Vitro Dynamics Limited • independent agent integrity and playback"
    )
    parser.add_argument(
        "--project",
        type=Path,
        help="Directory containing operator-owned contracts.json and a local journal",
    )
    sub = parser.add_subparsers(dest="action", metavar="COMMAND")
    for group in (projects, decisions, history, inputs, integrations, tasks, trials):
        _register(sub, group)
    governance.register(sub)
    attest.register(sub)
    guard.register(sub)
    lifecycle.register(sub)
    integrity.register(sub)
    observation.register(sub)
    vitryc_run.register(sub)
    if workbench is not None:
        _register(sub, workbench)
    return parser


def _dispatch(args, parser):
    if hasattr(args, "handler"):
        return args.handler(args, parser)
    if args.action in ("policy-review", "policy-approve", "retain"):
        return governance.run(args)
    if args.action in ("correlate", "runtime-demo"):
        return vitryc_run.command(args)
    if args.action in observation.ACTIONS:
        return observation.command(args)
    if args.action == "integrity":
        return integrity.command(args)
    if args.action == "guard-init":
        return guard.initialize(
            args.directory, args.identity_key, args.approval_key, args.processor_key
        )
    if args.action in ("playback", "simulate", "observe", "trust-demo"):
        return lifecycle.command(args)
    if args.action == "guard":
        return guard.consume(args.directory, args.request, args.identity, args.approval)
    if args.action == "attested":
        return attest.verify(args)
    parser.error("Unregistered command")


def _exit_code(args, result):
    if args.action == "check-actions" or (args.action == "check-json" and not args.studio):
        return gate.EXIT[result["status"]]
    if args.action == "diagnose" and args.ci is not None:
        return {"pass": 0, "regression": 1, "candidate_failed": 1, "incomplete": 3}[
            result["status"]
        ]
    if args.action == "doctor" and not result["ready"]:
        return 2
    if args.action in ("gate", "signed-gate", "attested") or (args.action == "claim" and args.gate):
        return gate.EXIT[result["status"]]
    if args.action == "verify-field":
        return {"established": 0, "refuted": 1, "unknown": 3}[result["verdict"]]
    if args.action in ("integrity", "correlate"):
        pair = result["pair"] if args.action == "correlate" else result
        return {"established": 0, "refuted": 1, "unknown": 3}[pair["integrity"]["claim_status"]]
    if args.action == "guard":
        return {"permit": 0, "deny": 1, "hold": 3, "spent": 4}[result["decision"]]
    return 0


def main(*, workbench=None):
    parser = _parser(workbench)
    args = parser.parse_args()
    if args.action is None:
        print(
            "Vitryc by Vitro Dynamics Limited • Agent verification\n"
            "  use-cases       List project templates\n"
            "  init PROJECT    Start a local release-check project\n"
            "  contract-pin    Fingerprint the rules you reviewed\n"
            "  gate            Check the expected run and policy\n"
            "  claim           Explain a decision\n"
            "  verify-field    Compare one structured answer with a tool result\n"
            "  config          Show validated settings\n"
            "  check-json      Verify mapped JSON or a native trace\n"
            "  check-actions   Check an exported workflow attempt\n"
            "  mcp             Run a local MCP server\n"
            "  capture-otlp    Convert one OTLP JSON trace for Studio\n"
            "  task            Track and replay a verification task\n"
            "  scorecard       Measure task correctness and coverage\n"
            "  diagnose        Compare paired chat prompts and evidence\n"
            "  --help          List all commands"
        )
        return 0
    try:
        if args.action == "policy-recover":
            print(json.dumps(governance.recover(args.project), indent=2))
            return 0
        with workspace.using(sdk.open_project(args.project)):
            result = _dispatch(args, parser)
            if type(result) is int:  # Interactive and streaming workbench commands.
                return result
            print(json.dumps(result, indent=2))
            return _exit_code(args, result)
    except (OSError, ValueError, RecursionError, EOFError, sqlite3.Error) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2
