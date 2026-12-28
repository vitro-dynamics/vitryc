"""Entry point distributed beside Neural.html and the extracted Python kit."""

from pathlib import Path
import sys


if __name__ == "__main__":
    root = Path(__file__).resolve().parent
    kit = root / "runner"
    if not (kit / "neural_lab/server.py").is_file():
        sys.exit("Extract the complete Vitryc-Neural-Lab.zip before starting the runner.")
    sys.path.insert(0, str(kit))
    from neural_lab.__main__ import main

    sys.argv[1:1] = ["serve", "--page", str(root / "Neural.html"), "--output", str(root / "runs")]
    try:
        main()
    except (OSError, ValueError) as exc:
        sys.exit(str(exc))
