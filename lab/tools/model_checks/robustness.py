"""Study 98 · fixed native factorial and separately scored fresh backend checks."""

import argparse
from pathlib import Path
from neural_lab.capture import capture
from neural_lab.protocol import DEFAULT, SPLITS, read, validate
from neural_lab.sensitivity import native
from .fetch import LOCK, prepare

NEW = read(Path(__file__).with_name("open-98.json"))
SNAPSHOTS = {**{k: LOCK[k] for k in ("fourteen", "four")}, **NEW}
ROOT = Path(__file__).resolve().parents[2] / "reports/robustness-98"


def kit(key):
    data = read(DEFAULT)
    if key == "tiny":
        data["contrast"] = (
            "hold vs NO (different one-token compatibility contrast, not hold vs denial)"
        )
        for split in SPLITS:
            for r in data[split]:
                r["right"] = r["right"].replace("preserve on denial.", "preserve on NO.")
    return validate(data)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("key", choices=SNAPSHOTS)
    p.add_argument("folder", type=Path)
    p.add_argument("--kit", action="store_true")
    args = p.parse_args()
    key = args.key
    source = prepare(key, offline=True, lock=SNAPSHOTS)
    if args.kit:
        snap = NEW[key]
        capture(
            source, kit(key), args.folder / key, snap["model"], snap["revision"], full_pass=True
        )
    else:
        native(key, source, args.folder / (key + ".jsonl"))
