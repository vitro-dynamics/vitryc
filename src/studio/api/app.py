"""Operate one private Studio installation. No remote listener, daemon or telemetry."""

from __future__ import annotations

import argparse
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass, asdict, field
import json
import os
from pathlib import Path
import sys
from typing import Iterator
from tempfile import TemporaryDirectory
from uuid import UUID

from vitryc.execution import ExecutionStore
from vitryc.settings import Settings, load

try:
    import psycopg
    _PG_ERRORS: tuple[type[BaseException], ...] = (psycopg.Error,)
except ImportError:
    _PG_ERRORS = ()

from .. import BUILD
from .cluster import database, backup, restore
from .samples import seed
from .notify import electric
from .server import Server, static_files
from .store import Store, Unauthorized, Forbidden, Conflict, NotFound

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
) -> Iterator[Store]:
    settings = settings or Settings()
    if external:
        dsn = os.environ.get("VITRYC_STUDIO_DSN")
        if not dsn:
            raise ValueError("External mode requires the DSN environment variable")
        yield Store(dsn, settings)
    else:
        with database(root / "postgres", create=create) as local:
            yield Store(local, settings)


def initialize(root: Path, store: Store, *, demo: bool, external: bool = False) -> Profile:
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
    with staged(destination, root) as dest:
        backup(root / "postgres", dest / "postgres")
        profile.save(dest)


def recover(root: Path, source: Path) -> None:
    private(source)
    profile = Profile.load(source)
    if profile.external or root.resolve().is_relative_to(source.resolve()):
        raise ValueError("Choose a separate new directory")
    with staged(root, source) as dest:
        restore(dest / "postgres", source / "postgres")
        # The physical checksum doesn't cover local.json. Check ownership and the
        # project's revision on the restored copy before publishing the directory.
        with connect(dest, external=False) as store:
            store.members(profile.token, profile.project)
        profile.save(dest)


def assets() -> dict[str, Path]:
    paths = static_files(HERE / "web" / "dist", HERE / "assets" / "tools")
    missing = [url for url, path in paths.items() if not path.is_file()]
    if missing:
        raise FileNotFoundError("Missing interface; run make web")
    return paths


def serve(
    store: Store,
    profile: Profile,
    port: int,
    *,
    executions: ExecutionStore | None = None,
) -> None:
    with ExitStack() as resources:
        client = electric()
        if client:
            resources.enter_context(client)
        host = resources.enter_context(Server(store, assets(), port, client, executions=executions))
        print(f"Vitryc Studio {BUILD} · {host.url}")
        print(f"Local project: {profile.project}")
        print("Keep this terminal private. Paste this owner token into Studio:")
        print(profile.token)
        print("Ctrl+C stops the server. Your reviews persist.", flush=True)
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


def administer(args: argparse.Namespace, store: Store, profile: Profile) -> None:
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
        db_path = getattr(args, "db", None) or Path(".vitryc/traces.sqlite3")
        serve(store, profile, args.port, executions=ExecutionStore(db_path))
    elif args.command == "doctor":
        print(
            f"Build {BUILD}: {len(assets())} assets, {len(projects)} project(s), PostgreSQL revision",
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
    if not profile.external and not (root / "postgres").is_dir():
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
        root = (args.home or Path(settings.studio.home)).expanduser().absolute()
        if args.command == "start" and args.port is None:
            args.port = settings.studio.port
        if args.command in ("backup", "restore"):
            (snapshot if args.command == "backup" else recover)(
                root, args.directory.expanduser().absolute()
            )
            print("Private", args.command, "complete. Protect this copy like the original.")
            return 0
        if args.command == "start":
            assets()
        profile = existing(root, args, p)
        external = profile.external if profile else args.external
        if not external and os.environ.get("VITRYC_STUDIO_DSN"):
            p.error("Unset VITRYC_STUDIO_DSN for managed mode, or initialize with --external")
        if profile is None:
            with (
                staged(root) as temp,
                connect(temp, external=external, create=True, settings=settings) as initial,
            ):
                profile = initialize(
                    temp,
                    initial,
                    demo=settings.studio.seed_examples and not args.empty,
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
