"""Evidence history and read planning."""

from pathlib import Path
import sys

from vitryc import adapters
from vitryc.journal import archive, history
from vitryc.rules import investigation
from vitryc.rules.strategy import compile_plan, challenge
from vitryc.authorization.chains import trace


def register(add):
    suggest = add("suggest", help="Suggest missing evidence to collect")
    suggest.add_argument("file")
    suggest.add_argument("--exact", action="store_true", help="Use the closed binary model")
    compare = add("compare", help="Compare two knowledge cutoffs")
    compare.add_argument("file")
    compare.add_argument("--target", required=True)
    for arg in ("at", "before", "after"):
        compare.add_argument("--" + arg, required=True, type=int)
    for action in ("history", "timeline", "save"):
        command = add(action, help=f"{action} for a run JSON file or - for stdin")
        command.add_argument("file")
        if action != "save":
            command.add_argument("--target", required=True)
            command.add_argument("--at", required=True, type=int)
        if action == "history":
            command.add_argument("--known", required=True, type=int)
    add("runs", help="list explicitly saved run versions")
    recall = add("recall", help="export one saved bundle for replay")
    recall.add_argument("run")
    recall.add_argument("version", type=int)
    for action in ("chain", "strategy", "challenge"):
        command = add(action, help=f"{action} JSON document or - for stdin")
        command.add_argument("file")
        if action == "strategy":
            command.add_argument(
                "--exact", action="store_true", help="reason over the declared closed binary model"
            )
            command.add_argument("--objective", choices=["cost", "exposure"], default="cost")


def run(args, parser):
    if args.action == "runs":
        return archive.catalog()
    if args.action == "recall":
        return archive.load(args.run, args.version)
    doc = adapters.document(
        sys.stdin.read() if args.file == "-" else Path(args.file).read_text(encoding="utf-8")
    )
    if args.action == "compare":
        return history.compare(doc, args.target, args.at, args.before, args.after)
    if args.action == "suggest":
        adapters._fields(doc, "doc", "target", "at", "known", "offers", "objective")
        return investigation.suggest(**doc, exact=args.exact)
    if args.action == "save":
        return archive.save(doc)
    if args.action == "history":
        return history.snapshot(doc, args.target, args.at, args.known)
    if args.action == "timeline":
        return history.timeline(doc, args.target, args.at)
    if args.action == "strategy":
        return compile_plan(doc, args.objective, exact=args.exact)
    return (trace if args.action == "chain" else challenge)(doc)
