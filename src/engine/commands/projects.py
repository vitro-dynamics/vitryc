"""Project lifecycle and operator-owned definitions."""

from pathlib import Path

from vitryc import sdk, use_cases, workspace
from vitryc.journal import operations
from vitryc.rules import contracts, gate


def register(add):
    starters = add("use-cases", help="List or export packaged project starters")
    starters.add_argument(
        "--export", choices=tuple(use_cases.templates()), help="Print editable JSON"
    )
    init = add("init", help="Create a new project with an editable contract and example")
    init.add_argument("directory", type=Path)
    init.add_argument(
        "--use-case", default="publish", help="Packaged starter name or local .json file"
    )
    add("validate", help="Validate installed contracts and list their IDs")
    doctor = add("doctor", help="Check local history and fingerprint the project")
    doctor.add_argument("--journal-pin", help="Require a previously recorded project state")
    add("recover-journal", help="Allow SQLite crash recovery, then validate history (offline only)")
    add("backup", help="Snapshot contracts and journal to a new private directory").add_argument(
        "directory", type=Path
    )
    restore = add("restore", help="Verify a backup and restore to a new project")
    restore.add_argument("backup", type=Path)
    restore.add_argument("directory", type=Path)
    restore.add_argument("--journal-pin", help="Require the expected logical journal state")
    restore.add_argument("--manifest-pin", help="Independently retained SHA-256 from backup")
    retain = add(
        "check-continuity", help="Require all records of an independently pinned earlier project"
    )
    retain.add_argument("previous", type=Path)
    retain.add_argument("--journal-pin", required=True)
    add("contracts", help="list installed evidence contracts")
    export = add("export-contract", help="Print one project policy only, without trace or journal")
    export.add_argument("contract")
    pin = add("contract-pin", help="Fingerprint one installed contract for review")
    pin.add_argument("contract")


def _export(contract):
    if contract not in workspace.current.get().contracts:
        raise ValueError("Choose a project-defined contract with --project")
    return {contract: contracts.get(contract)}


def _journal(args, parser):
    if args.action == "check-continuity":
        return operations.continuity(args.previous, journal_pin=args.journal_pin)
    if args.action == "recover-journal":
        return operations.recover_journal()
    if args.action == "doctor":
        result = operations.doctor(journal_pin=args.journal_pin)
    elif args.action == "backup":
        result = operations.backup(args.directory)
    else:  # restore
        if args.project:
            parser.error("restore takes a new destination directory, not --project")
        result = operations.restore(
            args.backup,
            args.directory,
            manifest_pin=args.manifest_pin,
            journal_pin=args.journal_pin,
        )
    return result


def run(args, parser):
    if args.action in ("doctor", "recover-journal", "backup", "restore", "check-continuity"):
        return _journal(args, parser)
    if args.action == "use-cases":
        result = use_cases.starter(args.export)[1] if args.export else use_cases.catalog()
    elif args.action == "init":
        result = sdk.initialize(args.directory, use_case=args.use_case)
    elif args.action == "validate":
        result = {"valid": True, "contracts": [item["id"] for item in contracts.catalog()]}
    elif args.action == "contracts":
        result = contracts.catalog()
    elif args.action == "export-contract":
        result = _export(args.contract)
    else:  # contract-pin
        result = {"contract": args.contract, "pin": gate.contract_pin(args.contract)}
    return result
