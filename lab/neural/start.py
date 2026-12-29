"""Launcher shipped next to Neural.html in the private offline kit."""

from pathlib import Path
import subprocess
import sys


def main():
    here = Path(__file__).resolve().parent
    command = [
        sys.executable,
        "-B",
        "-m",
        "lab.neural",
        "serve",
        "--page",
        str(here / "Neural.html"),
        "--output",
        str(here / "runs"),
        *sys.argv[1:],
    ]
    try:
        return subprocess.run(command, cwd=here / "runner").returncode
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
