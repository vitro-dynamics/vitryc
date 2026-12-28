"""Rebuild optional companion pages from the lab archives after compiling Studio."""

import os
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory

from showcase.workspace import build as offline
from src.studio.tour import build as tour

HERE = Path(__file__).resolve().parents[2] / "src/studio"


def build() -> None:
    web = HERE / "web"
    os.environ["PATH"] = str(web / "node_modules/.bin") + os.pathsep + os.environ["PATH"]
    tools = HERE / "assets/tools"
    tools.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory() as tmp:
        pages = Path(tmp) / "tools"
        offline(pages)
        for path in pages.iterdir():
            copyfile(path, tools / path.name)
    tour()
    print("Studio assets ready. Start with sh studio.sh start")


if __name__ == "__main__":
    build()
