"""Write one private Studio packet. Read the case ID from stdin; print only the SHA-256 pin."""

import argparse
import os
from pathlib import Path
import sys
from typing import NoReturn, Optional

from vitryc import playback, workspace
from vitryc.journal import history
from vitryc.rules import contracts, gate

from engineering.shadow import engines
from engineering.shadow.intake import Export, IntakeError, load


def _packet(export: Export, case_id: str) -> playback.Packet:
    case = next((c for c in export.cases if c.case_id == case_id), None)
    if case is None or case.order_id in export.contradictory_orders:
        raise IntakeError("case unavailable or withheld")
    refunds = [r for r in export.refunds if r.order_id == case.order_id]
    coverage = [c for c in export.coverage if c.order_id == case.order_id]
    trace = engines._trace(case, refunds, coverage, export.policy.currency)
    # Even the action timestamp would disclose future evidence for a not-yet-visible target.
    if not trace["events"] or trace["events"][0]["seen"] > case.known_at:
        raise IntakeError("case unavailable or withheld")

    # Use the scorer's in-memory project and Core's playback builder. Never stage an
    # authorized policy in a temporary project, or put the selected ID in the run name.
    key = engines.CONTRACT
    registry = contracts.project_registry(engines.contract(export.policy))
    with workspace.using(workspace.Workspace(registry, None)):
        graph = history.validate(contracts.bind(trace, key))
        return playback._make(
            graph,
            run=trace["run"],
            contract=key,
            description=contracts.get(key)["description"],
            pin=gate.contract_pin(key),
            at=trace["events"][0]["at"],
            known=case.known_at,
            version=None,
        )


def _in_git(directory: Path) -> bool:
    return any((p / ".git").exists() for p in (directory, *directory.parents))


def _write(directory: Path, case_id: str, out: Path) -> str:
    source = directory.resolve(strict=True)
    parent = out.parent.resolve(strict=True)
    if parent.is_relative_to(source) or _in_git(parent) or out.name == ".git":
        raise IntakeError("choose a private output outside Git and the export")
    if any(
        p.is_symlink() or not p.is_file() for p in source.iterdir() if not p.name.startswith(".")
    ):
        raise IntakeError("export must contain regular files, not links")
    export = load(source)
    if export.evidence == "authorized_export" and _in_git(source):
        raise IntakeError("keep authorized records outside Git")
    packet = _packet(export, case_id)
    path = parent / out.name
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(packet.data)
    except OSError:
        path.unlink(missing_ok=True)
        raise
    return packet.pin


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:
        # argparse normally echoes unexpected arguments, including paths and IDs.
        raise IntakeError("invalid arguments; see --help")


def main(argv: Optional[list[str]] = None) -> int:
    parser = _Parser(prog="python -m engineering.shadow.packet", description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--case", help="case ID for synthetic demos; omit for private stdin")
    parser.add_argument("--out", required=True, type=Path, help="new private file outside Git")
    try:
        args = parser.parse_args(argv)
        case_id = args.case if args.case is not None else input()
        print(_write(args.directory, case_id, args.out))
        return 0
    except IntakeError as exc:
        message = str(exc)
    except (EOFError, OSError, ValueError, RuntimeError):
        message = "cannot read input or write a new supported packet"
    print(f"error: {message}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
