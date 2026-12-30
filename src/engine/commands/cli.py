"""CLI entry point for Vitryc — Developer Tools for AI Agents."""

import argparse
import json
from pathlib import Path
import sqlite3
import sys

from vitryc import sdk, workspace
from vitryc.authorization import attest
from vitryc.commands import decisions, history, inputs, integrations, projects, tasks, trials
from vitryc.journal import governance
from vitryc.observation import commands as observation
from vitryc.rules import gate


def _register(sub, group):
    def add(*args, **kwargs):
        command = sub.add_parser(*args, **kwargs)
        command.set_defaults(handler=group.run)
        return command

    group.register(add)


def _neural(args):
    from importlib.util import find_spec
    import subprocess

    # The SDK wheel intentionally excludes the lab. Only launch the sibling checkout,
    # never a package called "lab" found in an arbitrary caller's working directory.
    engine = Path(__file__).resolve().parent.parent
    root = engine.parent.parent
    source = engine == root / "src/engine" and (root / "src/neural/__main__.py").is_file()
    page = args.page or root / "src/studio/web/dist/Neural.html"
    packages = {
        name: find_spec(name) is not None
        for name in ("torch", "numpy", "transformers", "safetensors")
    }
    if args.neural_action == "status":
        print(
            json.dumps(
                {
                    "levels": {
                        "agent": {
                            "available": True,
                            "models": "Any instrumented open or closed model",
                        },
                        "model": {
                            "available": True,
                            "models": "OpenAI, Anthropic, Google Gemini, Open Weights (Ollama/vLLM/HF), LangGraph",
                        },
                        "neural": {
                            "available": source and all(packages.values()),
                            "models": "Local open-weight checkpoints only; weights, token logits & activation checks run locally",
                            "canvas_available": source and page.is_file(),
                            "source_available": source,
                            **{f"{name}_installed": ok for name, ok in packages.items()},
                            "install": "Use the Neural Lab kit or the full checkout; see src/neural/README.md",
                        },
                    }
                },
                indent=2,
            )
        )
        return 0
    if not source or not page.is_file():
        print(
            "Neural Lab needs the full checkout and Studio web build, or use the offline kit's start.py.",
            file=sys.stderr,
        )
        return 2
    if args.checkpoint and not all(packages.values()):
        print("Missing checkpoint dependencies. Install extras with `poetry install --extras neural` or `pip install -e '.[neural]'`.", file=sys.stderr)
        return 2
    command = [
        sys.executable,
        "-B",
        "-m",
        "src.neural",
        "serve",
        "--page",
        str(page.resolve()),
        "--output",
        str(args.output.resolve()),
        "--port",
        str(args.port),
    ]
    for item in args.checkpoint:
        pin, _, path = item.partition("=")
        if not path:
            print("Use --checkpoint PIN=PATH", file=sys.stderr)
            return 2
        command.extend(["--checkpoint", f"{pin}={Path(path).expanduser().resolve()}"])
    try:
        return subprocess.run(command, cwd=root).returncode
    except KeyboardInterrupt:
        return 130


def _parser(workbench=None):
    parser = argparse.ArgumentParser(
        description="Vitryc by Vitro Dynamics Limited • Computational integrity and experiments for AI"
    )
    parser.add_argument(
        "--project",
        type=Path,
        help="Directory containing operator-owned contracts.json and a local journal",
    )
    sub = parser.add_subparsers(dest="action", metavar="COMMAND")
    studio = sub.add_parser("studio", help="Launch Vitryc Studio (local DevTools web workspace)")
    studio.add_argument(
        "--runner",
        metavar="NAME=MODULE:FUNCTION",
        help="Use a trusted local agent for guarded forks with --db (temporary private Studio)",
    )
    studio.add_argument("--config", type=Path, default=None, help="Path to vitryc.json")
    studio.add_argument("--port", type=int, default=None, help="Override Studio HTTP port")
    studio.add_argument(
        "--db", type=Path, default=None, help="Local SQLite execution database path"
    )
    dev = sub.add_parser(
        "dev",
        aliases=["try"],
        help="One-command instant local Studio with seeded agent, GraphQL Subscriptions & MCP hint",
    )
    dev.add_argument("--port", type=int, default=8129, help="Local Studio port (default: 8129)")
    dev.add_argument(
        "--db",
        type=Path,
        default=None,
        help="SQLite trace DB path (default: .vitryc/dev-traces.sqlite3)",
    )
    neural = sub.add_parser(
        "neural", help="Local research canvas; only open-weight inference needs PyTorch"
    )
    neural.add_argument("neural_action", choices=("status", "serve"), default="status", nargs="?")
    neural.add_argument("--page", type=Path, help="Trusted Neural.html (default: Studio build)")
    neural.add_argument(
        "--checkpoint",
        action="append",
        default=[],
        metavar="PIN=PATH",
        help="Register a local checkpoint on the runner; repeat for more models",
    )
    neural.add_argument(
        "--output", type=Path, default=Path(".vitryc/neural-runs"), help="Output folder"
    )
    neural.add_argument("--port", type=int, default=8135, help="Port for local Neural Lab server")
    for group in (projects, decisions, history, inputs, integrations, tasks, trials):
        _register(sub, group)
    governance.register(sub)
    attest.register(sub)
    observation.register(sub)
    if workbench is not None:
        _register(sub, workbench)
    return parser


def _dispatch(args, parser):
    if hasattr(args, "handler"):
        return args.handler(args, parser)
    if args.action in ("policy-review", "policy-approve", "retain"):
        return governance.run(args)
    if args.action in observation.ACTIONS:
        return observation.command(args)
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
    if args.action == "review-claim":
        return {"supported": 0, "contradicted": 1}.get(result["reason"], 3)
    if args.action == "verify-field":
        return {"established": 0, "refuted": 1, "unknown": 3}[result["verdict"]]
    return 0


def main(*, workbench=None):
    parser = _parser(workbench)
    args = parser.parse_args()
    if args.action is None:
        print(
            "Vitryc by Vitro Dynamics Limited • Computational integrity and experiments for AI\n"
            "  dev             One-command instant local Studio + seeded agent + MCP setup\n"
            "  studio          Launch local Vitryc Studio (Inspect, Replay, Fork, Verify)\n"
            "  neural          Optional open-weight neural inspection & intervention lab\n"
            "  init PROJECT    Initialize a local project and contracts\n"
            "  doctor          Check local environment, storage and project health\n"
            "  trace           Inspect and replay a recorded execution trace\n"
            "  trace-diff      Compare two executions side by side\n"
            "  compare         Compare evidence across two knowledge cutoffs\n"
            "  gate            Verify an execution against a pinned policy\n"
            "  claim           Explain an evidence decision\n"
            "  review-claim    Check a proposal against a separate record\n"
            "  check-json      Verify mapped JSON or a native trace\n"
            "  check-actions   Check an exported GitHub Actions workflow attempt\n"
            "  mcp             Run the local read-only MCP verification server\n"
            "  config          Validate and print vitryc.json settings\n"
            "  --help          List all commands"
        )
        return 0
    if args.action == "neural":
        return _neural(args)
    if args.action in ("studio", "dev", "try"):
        # Studio is a sibling in an editable checkout, not part of the SDK wheel.
        root = Path(__file__).resolve().parents[3]
        if not (root / "src/studio/api/app.py").is_file() or (
            Path(__file__).resolve().parent != root / "src/engine/commands"
        ):
            parser.error("Studio needs the Vitryc source checkout. Run make setup there.")
        from importlib.util import find_spec

        if find_spec("graphql") is None:
            parser.error("Studio dependencies missing. Run make setup in the checkout.")
        sys.path.insert(0, str(root))
        from src.studio.api import app as studio_app

        if args.action in ("dev", "try"):
            db_path = (args.db or (root / ".vitryc/dev-traces.sqlite3")).expanduser().resolve()
            db_path.parent.mkdir(parents=True, exist_ok=True)
            from vitryc.execution import ExecutionStore, trace

            store = ExecutionStore(db_path)
            if not store.list_runs():
                from examples import registry_agent

                with trace("release-check", store=store) as session:
                    session.set_decision(registry_agent.run())
            print(
                "\n"
                "  VITRYC.  Local DevTools · GraphQL Subscriptions (SSE) · Zero Egress\n"
                "  ────────────────────────────────────────────────────────────────────\n"
                f"  Studio UI   http://127.0.0.1:{args.port}\n"
                f"  Traces DB   {db_path}\n"
                f"  MCP Server  vitryc mcp --db {db_path}\n"
                "  First step  DevTools → release-check → Known by = 30 → Causal bisect\n",
                flush=True,
            )
            return studio_app.main(
                [
                    "start",
                    "--port",
                    str(args.port),
                    "--db",
                    str(db_path),
                    "--runner",
                    "release-check=examples.registry_agent:run",
                ]
            )

        argv = [] if args.config is None else ["--config", str(args.config)]
        argv.append("start")
        if args.port is not None:
            argv.extend(["--port", str(args.port)])
        if args.db is not None:
            argv.extend(["--db", str(args.db)])
        if args.runner is not None:
            argv.extend(["--runner", args.runner])
        return studio_app.main(argv)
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


if __name__ == "__main__":
    raise SystemExit(main())
