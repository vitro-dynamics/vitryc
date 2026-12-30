"""Build a private evaluation ZIP, offline synthetic tour and checked SDK wheel from HEAD."""

from argparse import ArgumentParser
from hashlib import sha256
import os
from pathlib import Path
from shutil import copyfile
from subprocess import check_output, run
import sys
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

from release.stage_core import verify_payload

ROOT = Path(__file__).resolve().parents[1]
PRODUCT = (
    ".dockerignore",
    ".gitignore",
    "Dockerfile",
    "Makefile",
    "README.md",
    "compose.yaml",
    "compose.private.yaml",
    "pyproject.toml",
    "vitryc.json",
    "src",
    "examples",
    "docs",
    "CONTRIBUTING.md",
    "SECURITY.md",
    "run.py",
    "release",
    "studio.sh",
)


def export(destination: Path) -> None:
    """Use reviewed source, not local captures, environment files or stale build artifacts."""

    def git(*args: str) -> str:
        return check_output(["git", *args], cwd=ROOT, text=True).strip()

    head = git("rev-parse", "HEAD")
    destination = destination.absolute()
    destination.mkdir(mode=0o700, parents=True, exist_ok=False)
    with TemporaryDirectory(dir=destination) as tmp:
        stage = Path(tmp)
        archive = stage / "vitryc.zip"
        git(
            "archive",
            "--format=zip",
            "--prefix=vitryc/",
            f"--output={archive}",
            head,
            "--",
            *PRODUCT,
        )
        with ZipFile(archive) as source:
            source.extractall(stage)
        root = stage / "vitryc"
        inventory = (root / "release/core-files.txt").read_text().splitlines()
        inputs = {
            name: (root / name).read_bytes()
            for name in inventory
            if (
                name.startswith("src/engine/")
                and not Path(name).name.startswith(("test_", "verify_"))
                and "verify_assurance" not in Path(name).parts
            )
            or name == "pyproject.toml"
        }
        wheel_stage = stage / "wheel_src"
        for name, content in inputs.items():
            target = wheel_stage / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(content)
            target.chmod(0o644)
        env = dict(os.environ, SOURCE_DATE_EPOCH="1577836800", PYTHONPATH=str(stage / "sdk"))
        for key in ("VIRTUAL_ENV", "VITRYC_CONFIG", "VITRYC_STUDIO_DSN"):
            env.pop(key, None)

        def build(*args, cwd=root):
            run(args, cwd=cwd, env=env, check=True)

        build("uv", "build", "--wheel", "--out-dir", str(stage), cwd=wheel_stage)
        (wheel,) = stage.glob("*.whl")
        verify_payload(inputs, wheel)
        with ZipFile(wheel) as package:
            package.extractall(stage / "sdk")
        build("make", "web")
        build(sys.executable, "-B", "-m", "src.neural.package")
        neural = root / "dist/neural-lab"
        build(sys.executable, "-B", "-m", "src.studio.tour")
        build(sys.executable, "-B", "-m", "examples.workflows", "--export", "demo")
        tour = stage / "Vitryc.html"
        copyfile(root / "src/studio/assets/Tour.html", tour)
        with ZipFile(archive, "a", compression=ZIP_DEFLATED) as bundle:
            bundle.writestr("vitryc/REVISION", head + "\n")
            bundle.write(tour, "vitryc/Vitryc.html")
            bundle.write(wheel, f"vitryc/dist/{wheel.name}")
            for name in ("Neural.html", "Vitryc-Neural-Lab.zip", "SHA256SUMS"):
                bundle.write(neural / name, f"vitryc/dist/neural-lab/{name}")
            for example in sorted((root / "demo").glob("*.json")):
                bundle.write(example, f"vitryc/demo/{example.name}")
        with ZipFile(archive) as bundle:
            if bundle.testzip() or len(bundle.namelist()) != len(set(bundle.namelist())):
                raise ValueError("Incomplete or duplicate files in private kit")
        for item in (archive, wheel, tour, neural / "Vitryc-Neural-Lab.zip"):
            item.rename(destination / item.name)
    manifest = "".join(
        f"{sha256(p.read_bytes()).hexdigest()}  {p.name}\n" for p in sorted(destination.iterdir())
    )
    (destination / "SHA256SUMS").write_text(manifest)
    print(f"Private Vitryc build {head}\n{manifest}")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    export(parser.parse_args().destination)
