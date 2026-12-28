"""Fetch the locked model inputs. Never execute remote model code."""

from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path.home() / ".cache" / "argus"
LOCK = json.loads(Path(__file__).with_name("inputs.json").read_text(encoding="utf-8"))
MODELS = {key: (row["model"], row["revision"]) for key, row in LOCK.items()}


def directory(key, *, lock=LOCK):
    model, revision = lock[key]["model"], lock[key]["revision"]
    return ROOT / model.split("/")[1] / revision


def valid(path, digest):
    from hashlib import file_digest

    if not path.is_file():
        return False
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest() == digest


def prepare(key, *, offline, lock=LOCK):
    model, revision = lock[key]["model"], lock[key]["revision"]
    dest = directory(key, lock=lock)
    files = lock[key]["files"]
    if not offline:
        dest.mkdir(parents=True, exist_ok=True)
    unexpected = {
        p.name for p in dest.iterdir() if p.suffix in (".json", ".jinja", ".safetensors")
    } - files.keys()
    if unexpected:
        raise ValueError(f"Unpinned model inputs: {unexpected}")

    def get(name):
        path = dest / name
        digest = files[name]
        if offline or path.exists():
            if not valid(path, digest):
                raise ValueError(f"Missing or altered file: {path}")
            return
        if key == "earlier" and valid(directory("small") / name, digest):
            os.link(directory("small") / name, path)
            return
        tmp = path.with_suffix(path.suffix + ".part")
        subprocess.run(
            [
                "curl",
                "--proto",
                "=https",
                "--proto-redir",
                "=https",
                "-fsSL",
                "--retry",
                "2",
                "--connect-timeout",
                "15",
                "--speed-limit",
                "1024",
                "--speed-time",
                "60",
                f"https://huggingface.co/{model}/resolve/{revision}/{name}?download=true",
                "-C",
                "-",
                "-o",
                str(tmp),
            ],
            check=True,
        )
        if not valid(tmp, digest):
            raise ValueError(f"Invalid download: {name}")
        tmp.replace(path)

    with ThreadPoolExecutor(3) as pool:
        list(pool.map(get, files))
    return dest


if __name__ == "__main__":
    for name in sys.argv[1:] or MODELS:
        print(prepare(name, offline=False), flush=True)
