"""Run after release-check. Rebuild a private candidate outside the lab and compare wheels."""

import argparse
from io import BytesIO
import os
from pathlib import Path
from subprocess import run
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from .stage_core import selected, package


def verify(wheel):
    archive = package(selected(), wheel)
    if archive != package(selected(), wheel):
        raise ValueError("Non-reproducible source export")
    with TemporaryDirectory() as temp:
        with ZipFile(BytesIO(archive)) as snapshot:
            snapshot.extractall(temp)
        (project,) = Path(temp).iterdir()
        env = dict(
            os.environ,
            SOURCE_DATE_EPOCH="1577836800",
            UV_LINK_MODE="copy",
            PYTHONNOUSERSITE="1",
            PYTHONDONTWRITEBYTECODE="1",
        )
        env.pop("PYTHONPATH", None)

        def check(command):
            run(command, env=env, cwd=project, check=True, timeout=120, umask=0o022)

        # Match the normalized file modes of the main build, independent of checkout umask.
        for path in (project / "src/engine").rglob("*"):
            if path.is_file():
                path.chmod(0o644)
        check(["uvx", "--from", "poetry==2.2.1", "poetry", "build", "-f", "wheel"])
        rebuilt = project / "dist" / wheel.name
        if rebuilt.read_bytes() != wheel.read_bytes():
            raise ValueError("Isolated wheel differs from release wheel")
        check(["uv", "venv", "--offline", "--python", sys.executable, ".venv"])
        python = project / ".venv/bin/python"
        check(["uv", "pip", "install", "--offline", "--no-deps", "--python", python, rebuilt])
        check([python, "-B", "ci.py"])
    print("PASS: reproducible private source archive, extracted tests and byte-identical wheel")
    return archive


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("wheel", type=Path)
    parser.add_argument(
        "--output", type=Path, help="Write a new private candidate only after checks"
    )
    args = parser.parse_args()
    data = verify(args.wheel)
    if args.output:
        with args.output.open("xb") as f:
            f.write(data)
