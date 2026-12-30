"""Build the working engine without reusing setuptools output from an earlier build."""

import os
from pathlib import Path
from subprocess import run
from tempfile import TemporaryDirectory

from .stage_core import ROOT, verify_payload


def build(root: Path = ROOT) -> Path:
    inventory = (root / "release/core-files.txt").read_text().splitlines()
    expected = {
        name
        for name in inventory
        if name.startswith("src/engine/")
        and not Path(name).name.startswith(("test_", "verify_"))
        and "verify_assurance" not in Path(name).parts
    }
    actual = {
        path.relative_to(root).as_posix()
        for path in (root / "src/engine").rglob("*")
        if path.is_file()
        and not path.name.startswith(("test_", "verify_"))
        and "verify_assurance" not in path.parts
        and path.name != ".DS_Store"
        and "__pycache__" not in path.parts
        and path.suffix != ".pyc"
    }
    if actual != expected:
        raise ValueError(f"Check release/core-files.txt: {sorted(actual ^ expected)}")

    output = root / "dist"
    output.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=output) as scratch:
        stage = Path(scratch)
        files = {}
        for name in expected | {"pyproject.toml"}:
            files[name] = (root / name).read_bytes()
            target = stage / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(files[name])
            target.chmod(0o644)
        run(
            ["poetry", "build", "--format", "wheel"],
            cwd=stage,
            env=dict(
                os.environ, SOURCE_DATE_EPOCH="1577836800", POETRY_VIRTUALENVS_IN_PROJECT="true"
            ),
            umask=0o022,
            check=True,
        )
        (wheel,) = (stage / "dist").glob("*.whl")
        verify_payload(files, wheel)
        return wheel.replace(output / wheel.name)


if __name__ == "__main__":
    print(build())
