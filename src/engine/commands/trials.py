"""Read-only diagnostic comparison. Report and training exports always require new paths."""

import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

from vitryc import tuning
from vitryc.adapters import document


def register(add):
    cmd = add("diagnose", help="Compare a paired chat study; never calls a model")
    cmd.add_argument("study", type=Path)
    mode = cmd.add_mutually_exclusive_group()
    mode.add_argument(
        "--pin", action="store_true", help="Fingerprint a reviewed trial specification and baseline"
    )
    mode.add_argument(
        "--ci",
        metavar="PIN",
        help="Strict pinned comparison: exit 0 exact, 1 failure, 2 invalid, 3 incomplete",
    )
    mode.add_argument(
        "--html", type=Path, help="Write a standalone private workbench with raw replies"
    )
    mode.add_argument(
        "--dataset", type=Path, help="Write approved development corrections as JSONL"
    )
    cmd.add_argument(
        "--approve-dev",
        action="append",
        metavar="ID",
        help="Reviewed, cleared development case; repeat per ID",
    )


def workbench(study, report):
    template = Path(__file__).with_name("workbench.html").read_text(encoding="utf-8")
    data = json.dumps(
        dict(study=study, report=report), ensure_ascii=True, allow_nan=False, separators=(",", ":")
    )
    return template.replace("__VITRYC_DATA__", data.replace("<", r"\u003c"))


def _publish(path, content):
    """Owner-only temporary file, atomically linked without replacing a prior export."""
    with NamedTemporaryFile(dir=path.parent, mode="w", encoding="utf-8", delete=False) as f:
        temporary = Path(f.name)
        try:
            f.write(content)
            f.flush()
            os.fsync(f.fileno())
            f.close()
            os.link(temporary, path)
        finally:
            f.close()
            temporary.unlink(missing_ok=True)


def run(args, parser):
    if bool(args.approve_dev) != bool(args.dataset):
        raise ValueError("Use --dataset and --approve-dev together")
    with args.study.open("rb") as stream:
        raw = stream.read(8 * 1024**2 + 1)
    if len(raw) > 8 * 1024**2:
        raise ValueError("Study exceeds 8 MiB")
    study = document(raw.decode("utf-8"))
    if args.pin:
        return dict(pin=tuning.trial_pin(study))
    if args.ci is not None:
        return tuning.check_trials(study, pin=args.ci)
    report = tuning.diagnose_trials(study)
    if args.dataset:
        rows = tuning.training_examples(study, args.approve_dev)
        if not rows:
            raise ValueError("No eligible baseline failures in the approved set")
        content = "".join(json.dumps(r, sort_keys=True) + "\n" for r in rows)
        result = dict(examples=len(rows), file=str(args.dataset))
    elif args.html:
        content = workbench(study, report)
        result = dict(file=str(args.html), decision=report["decision"], **report["overall"])
    else:
        return report
    _publish(args.dataset or args.html, content)
    return result
