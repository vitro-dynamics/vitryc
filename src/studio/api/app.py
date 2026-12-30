"""Operate one private Studio installation. No remote listener, daemon or telemetry."""

from __future__ import annotations

import argparse
from contextlib import ExitStack, closing, contextmanager
from dataclasses import dataclass, asdict, field
import json
import os
from pathlib import Path
import sqlite3
import sys
from typing import Any, Iterator
from tempfile import TemporaryDirectory
from uuid import UUID, uuid4

from vitryc.execution import ExecutionStore, RunnerRegistry
from vitryc.settings import Settings, load

try:
    import psycopg
    _PG_ERRORS: tuple[type[BaseException], ...] = (psycopg.Error,)
except ImportError:
    _PG_ERRORS = ()

from .. import BUILD
from .devtools import local_runners, seed_devtools_runs
from .errors import Conflict, Forbidden, NotFound, Unauthorized
from .experiments import Experiments
from .local_store import LocalStore
from .samples import seed
from .server import Server, static_files

try:
    from .notify import electric
except ImportError:
    def electric():
        return None

HERE = Path(__file__).resolve().parents[1]
ROLES = ("viewer", "reviewer", "writer", "owner")


@dataclass(frozen=True)
class Profile:
    project: str
    token: str = field(repr=False)
    external: bool = False

    def save(self, root: Path) -> None:
        with (root / "local.json").open("x", encoding="utf8") as handle:
            os.fchmod(handle.fileno(), 0o600)
            json.dump(asdict(self), handle)

    @classmethod
    def load(cls, root: Path) -> Profile:
        path = root / "local.json"
        if path.is_symlink() or not path.is_file() or path.stat().st_mode & 0o077:
            raise PermissionError("Expected private local profile")
        obj = json.loads(path.read_bytes())
        if (
            str(UUID(obj["project"])) != obj["project"]
            or not isinstance(obj["token"], str)
            or type(obj["external"]) is not bool
        ):
            raise ValueError("Invalid profile")
        return cls(**obj)


def private(root: Path) -> None:
    info = root.lstat()
    if (
        root.is_symlink()
        or not root.is_dir()
        or info.st_uid != os.getuid()
        or info.st_mode & 0o777 != 0o700
    ):
        raise PermissionError("Use a private directory owned by the current account")


@contextmanager
def staged(destination: Path, source: Path | None = None) -> Iterator[Path]:
    """Prepare privately before claiming a new folder; never merge directories."""
    if source is not None:
        left, right = source.resolve(), destination.resolve()
        if left.is_relative_to(right) or right.is_relative_to(left):
            raise ValueError("Choose separate directories")
    new = not destination.exists()
    if not new:
        private(destination)
        if source is not None or any(destination.iterdir()):
            raise FileExistsError("Choose a new path")
    destination.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with TemporaryDirectory(dir=destination.parent, prefix=".vitryc-stage-") as tmp:
        stage = Path(tmp)
        yield stage
        if new:
            destination.mkdir(mode=0o700)
        stage.rename(destination)


@contextmanager
def connect(
    root: Path, *, external: bool, create: bool = False, settings: Settings | None = None
) -> Iterator[Any]:
    settings = settings or Settings()
    if external:
        from .store import Store

        dsn = os.environ.get("VITRYC_STUDIO_DSN")
        if not dsn:
            raise ValueError("External mode requires the DSN environment variable")
        yield Store(dsn, settings)
    else:
        yield LocalStore(root / "studio.sqlite3", settings)


def initialize(root: Path, store: Any, *, demo: bool, external: bool = False) -> Profile:
    store.install()
    options = store.settings.studio
    project, token = store.create_owned(
        options.organization, options.project if demo else options.empty_project
    )
    profile = Profile(project, token, external)
    profile.save(root)
    if demo:
        seed(store, profile.token, profile.project)
    return profile


def snapshot(root: Path, destination: Path) -> None:
    private(root)
    profile = Profile.load(root)
    if profile.external or destination.resolve().is_relative_to(root.resolve()):
        raise ValueError("Choose a separate destination for a managed installation")
    # Copy the committed database view, including any pages still in the WAL.
    # A filesystem copy of the main file alone can silently drop recent writes.
    source = root / "studio.sqlite3"
    if source.is_symlink() or not source.is_file():
        raise ValueError("Expected a local Studio database")
    with staged(destination, root) as dest:
        with (
            closing(sqlite3.connect(source.absolute().as_uri() + "?mode=ro", uri=True)) as db,
            closing(sqlite3.connect(dest / "studio.sqlite3")) as target,
        ):
            db.backup(target)
            if target.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
                raise ValueError("Studio backup integrity check failed")
        profile.save(dest)


def recover(root: Path, source: Path) -> None:
    private(source)
    profile = Profile.load(source)
    if profile.external or root.resolve().is_relative_to(source.resolve()):
        raise ValueError("Choose a separate new directory")
    from shutil import copy2

    with staged(root, source) as dest:
        copy2(source / "studio.sqlite3", dest / "studio.sqlite3")
        with connect(dest, external=False) as store:
            store.members(profile.token, profile.project)
        profile.save(dest)


def assets() -> dict[str, Path]:
    paths = static_files(HERE / "web" / "dist", HERE / "assets" / "tools")
    missing = [url for url, path in paths.items() if not path.is_file()]
    if missing:
        raise FileNotFoundError("Missing interface; run make web")
    return paths


def local_first_enabled(settings: Settings) -> bool:
    """Default to zero-friction loopback mode unless overridden by config or env."""
    env_flag = os.getenv("VITRYC_LOCAL_MODE", "").strip().lower()
    if env_flag in ("0", "false", "off"):
        return False
    if env_flag in ("1", "true", "on"):
        return True
    if os.getenv("VITRYC_HIDE_OWNER_TOKEN") == "1":
        return False
    return bool(settings.studio.local_first)


def serve(
    store: Any,
    profile: Profile,
    port: int,
    *,
    executions: ExecutionStore | None = None,
    runners: RunnerRegistry | None = None,
) -> None:
    with ExitStack() as resources:
        client = electric() if profile.external else None
        if client:
            resources.enter_context(client)
        is_local_first = local_first_enabled(store.settings)
        host = resources.enter_context(
            Server(
                store, assets(), port, client, executions=executions, runners=runners,
                runner_owner=(profile.project, profile.token) if runners is not None else None,
                experiments=Experiments.configured(profile.project),
                local_owner_token=profile.token if is_local_first else None,
            )
        )
        print(f"Vitryc Studio {BUILD} · {host.url}")
        print(f"Local project: {profile.project}")
        if is_local_first:
            print("Local-first mode active: Studio signs in automatically on loopback (set studio.local_first=false or VITRYC_LOCAL_MODE=0 to require manual sign-in).")
        if os.getenv("VITRYC_HIDE_OWNER_TOKEN") == "1":
            print("Owner token omitted. Retrieve it privately from the installation profile.")
        else:
            print("Keep this terminal private. Owner token for CLI / GraphQL:")
            print(profile.token)
        if runners is not None:
            print(f"GraphQL: {host.url}/api/projects/{profile.project}/graphql (owner token required)")
        print("Ctrl+C stops the server.", flush=True)
        try:
            host.serve_forever(poll_interval=0.25)
        except KeyboardInterrupt:
            pass


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="studio", description=__doc__)
    p.add_argument("--config", type=Path, help="Operator JSON settings (or VITRYC_CONFIG)")
    p.add_argument(
        "--home",
        type=Path,
        default=None,
        help="Private installation directory outside the checkout",
    )
    commands = p.add_subparsers(dest="command")
    for name in ("start", "init"):
        cmd = commands.add_parser(
            name, help="Create on first use" + (" and serve" if name == "start" else "")
        )
        cmd.add_argument("--empty", action="store_true", help="Do not seed first-run examples")
        cmd.add_argument(
            "--external", action="store_true", help="Use VITRYC_STUDIO_DSN on first setup"
        )
        if name == "start":
            cmd.add_argument("--port", type=int)
            cmd.add_argument("--no-demo", action="store_true",
                             help="Never seed sample cases or runs on this start, including restarts")
            runner = cmd.add_mutually_exclusive_group()
            runner.add_argument("--runner", metavar="NAME=MODULE:FUNCTION",
                                help="Trusted agent in this directory; requires --db and an isolated owner profile")
            runner.add_argument("--release-demo", type=Path, metavar="DIRECTORY",
                                help="Seed an empty --db and run guarded forks using a trusted registry_agent.py copy")
            cmd.add_argument("--db", type=Path, help="Local SQLite execution database path")
    commands.add_parser("doctor", help="Check installed assets, owner and project revision")
    commands.add_parser("demo", help="Add the synthetic examples idempotently")
    new = commands.add_parser("project", help="Create a new project for the local owner")
    new.add_argument("organization")
    new.add_argument("name")
    for name in ("issue", "revoke"):
        admin = commands.add_parser(name)
        admin.add_argument("actor")
        admin.add_argument("--project", help="Defaults to initial project")
        if name == "issue":
            admin.add_argument("role", choices=ROLES)
    for name in ("backup", "restore"):
        op = commands.add_parser(name)
        op.add_argument("directory", type=Path)
    return p


def administer(args: argparse.Namespace, store: Any, profile: Profile) -> None:
    token = profile.token
    projects = store.me(token)["projects"]
    owners = {p["id"] for p in projects if p["role"] == "owner"}
    project = getattr(args, "project", None) or profile.project
    if project not in owners:
        raise Forbidden
    if args.command == "issue":
        print("Keep private. New access token:", store.issue(project, args.actor, args.role))
    elif args.command == "revoke":
        if args.actor == "local-owner":
            raise ValueError("Keep the installation owner")
        store.revoke(project, args.actor)
        print("Membership revoked.")
    elif args.command == "project":
        new, _ = store.create_owned(args.organization, args.name, owner_token=token)
        print("New project:", new)
    elif args.command == "demo":
        seed(store, token, project)
        print("Examples loaded.")
    elif args.command == "start":
        db_target: str | Path = (
            getattr(args, "db", None)
            or os.getenv("VITRYC_TRACES_DB")
            or os.getenv("VITRYC_DATABASE_URL")
            or os.getenv("VITRYC_STUDIO_DSN")
            or Path(".vitryc/traces.sqlite3")
        )
        exec_store = ExecutionStore(db_target, project_id=profile.project)
        try:
            if not os.getenv("VITRYC_EXPERIMENT_FILE") and not args.empty and not args.no_demo:
                from examples import registry_agent, stress_chain
                from vitryc.execution import RUNNERS

                RUNNERS.register("release-check", registry_agent.run)
                if RUNNERS.get(stress_chain.RUNNER_NAME) is None:
                    RUNNERS.register(stress_chain.RUNNER_NAME, stress_chain.run)
                if store.settings.studio.seed_examples and not exec_store.list_runs(limit=1):
                    seed_devtools_runs(exec_store)
                    registry_agent.record(exec_store)
                    stress_chain.record(exec_store)
            serve(store, profile, args.port, executions=exec_store)
        finally:
            exec_store.close()
    elif args.command == "doctor":
        print(
            f"Build {BUILD}: {len(assets())} assets, {len(projects)} project(s),"
            f" {'PostgreSQL' if profile.external else 'SQLite'} revision",
            store.revision(token, project)["revision"],
        )
    else:
        print("Studio initialized. Run start to see the address and local sign-in token.")


def existing(root: Path, args: argparse.Namespace, p: argparse.ArgumentParser) -> Profile | None:
    if not (root / "local.json").exists():
        if args.command not in ("start", "init") or (root.exists() and any(root.iterdir())):
            p.error("Use start with a new private directory or specify your existing --home")
        if root.exists():
            private(root)
        return None
    private(root)
    profile = Profile.load(root)
    if (getattr(args, "external", False) and not profile.external) or getattr(args, "empty", False):
        p.error("--empty and --external are installation choices; use a new --home")
    if not profile.external and not (root / "studio.sqlite3").is_file():
        raise FileNotFoundError("Missing database")
    return profile


def main(argv: list[str] | None = None) -> int:
    raw_argv = list(sys.argv[1:] if argv is None else argv)
    p = parser()
    args = p.parse_args(raw_argv)
    if not args.command:
        args = p.parse_args([*raw_argv, "start"])
    os.umask(0o077)
    try:
        settings = load(args.config)
    except (OSError, ValueError, RuntimeError) as exc:
        p.error(f"Invalid Vitryc configuration: {exc}")
    try:
        if args.command == "start" and args.port is None:
            args.port = settings.studio.port
        if args.command == "start" and (args.runner is not None or args.release_demo is not None):
            external = bool(os.getenv("VITRYC_STUDIO_DSN"))
            container = os.getenv("VITRYC_RUNNER_CONTAINER") == "1" and external
            if args.external and not external:
                p.error("Set VITRYC_STUDIO_DSN for Postgres")
            if os.getenv("VITRYC_STUDIO_BIND", "127.0.0.1") != "127.0.0.1" and not container:
                p.error("Local runners only support loopback outside the Docker stack")
            if args.release_demo is not None:
                if not args.db or args.empty or args.no_demo or os.getenv("VITRYC_EXPERIMENT_FILE"):
                    p.error("--release-demo needs --db and the default demo settings")
                args.runner = "release-check=registry_agent:run"
            elif not args.db or not args.db.is_file():
                p.error("--runner requires --db pointing to an existing local trace database")
            try:
                runners = local_runners(args.runner, directory=args.release_demo)
            except ValueError as exc:
                p.error(str(exc))
            assets()
            with ExitStack() as resources:
                if external:
                    # A dedicated project, never the normal workspace's memberships.
                    root = (args.home or Path(settings.studio.home)).expanduser().absolute() / "runner"
                    profile = existing(root, args, p)
                    store = resources.enter_context(connect(root, external=True, settings=settings))
                    if profile is None:
                        with staged(root) as temp:
                            store.install()
                            project, token = store.create_owned(
                                settings.studio.organization, f"Agent experiments {uuid4().hex[:12]}"
                            )
                            profile = Profile(project, token, True)
                            profile.save(temp)
                    if not profile.external or not any(
                        item["id"] == profile.project and item["role"] == "owner"
                        for item in store.me(profile.token)["projects"]
                    ):
                        raise Forbidden
                else:
                    root = Path(resources.enter_context(TemporaryDirectory()))
                    store = resources.enter_context(connect(root, external=False, settings=settings))
                    profile = initialize(root, store, demo=False)
                    print("Temporary review profile; only the execution database persists.", file=sys.stderr)
                executions = ExecutionStore(args.db)
                resources.callback(executions.close)
                if args.release_demo is not None:
                    if not executions.list_runs(limit=1):
                        # Only the packaged fixture runs here. Edits load in the guarded child.
                        from examples import registry_agent

                        registry_agent.record(executions)
                        run = executions.list_runs(limit=1)[0]
                        print(f"Recorded release-check: {run['decision']} ({run['evidence_status']}).")
                        print("DevTools → release-check → Inspect published_build → Fork from published_build.")
                        print('Replace the output with "build-99" (include quotes) → Run Fork & Compare.')
                        print("Expected: hold (clear). Save history[0] → history[-1] in the editable agent.")
                        print("Choose Recheck current agent to confirm the fix without the override.")
                    else:
                        print("Reopened existing traces. Use a new --db for a fresh release-check.")
                serve(store, profile, args.port, executions=executions, runners=runners)
            return 0
        root = (args.home or Path(settings.studio.home)).expanduser().absolute()
        if args.command in ("backup", "restore"):
            (snapshot if args.command == "backup" else recover)(
                root, args.directory.expanduser().absolute()
            )
            print("Private", args.command, "complete. Protect this copy like the original.")
            return 0
        if args.command == "start":
            assets()
        profile = existing(root, args, p)
        has_dsn = bool(os.environ.get("VITRYC_STUDIO_DSN"))
        external = profile.external if profile else (bool(getattr(args, "external", False)) or has_dsn)
        if profile is not None and not profile.external and has_dsn:
            p.error("Unset VITRYC_STUDIO_DSN for SQLite mode, or use a fresh --home for Postgres")
        if profile is None:
            with (
                staged(root) as temp,
                connect(temp, external=external, create=True, settings=settings) as initial,
            ):
                profile = initialize(
                    temp,
                    initial,
                    demo=settings.studio.seed_examples and not args.empty
                    and not getattr(args, "no_demo", False),
                    external=external,
                )
        with connect(root, external=external, settings=settings) as store:
            administer(args, store, profile)
        return 0
    except FileNotFoundError:
        print(
            "Studio files missing. Check --home, or build the web assets with make web.",
            file=sys.stderr,
        )
    except (
        OSError,
        ValueError,
        KeyError,
        TypeError,
        RuntimeError,
        OverflowError,
        sqlite3.Error,
        Unauthorized,
        Forbidden,
        NotFound,
        Conflict,
        *_PG_ERRORS,
    ) as exc:
        print(
            f"Studio could not complete {args.command} ({type(exc).__name__}). Check permissions, role, private paths and whether Studio is already running. See README.md.",
            file=sys.stderr,
        )
    return 2
