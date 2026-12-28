"""Build a private Vitryc download from HEAD, including an offline tour and SDK wheel."""

from argparse import ArgumentParser
from hashlib import sha256
import os
from pathlib import Path
from shutil import copyfile
from subprocess import check_output, run
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
PRODUCT = (
    ".dockerignore",
    ".gitignore",
    "Dockerfile",
    "Makefile",
    "README.md",
    "compose.yaml",
    "poetry.lock",
    "pyproject.toml",
    "vitryc.json",
    "src",
    "tests",
    "examples",
    "docs/integrations.md",
    "docs/configuration.md",
    "docs/graphql.md",
    "docs/langchain.md",
    "docs/mcp.md",
    "docs/pilot.md",
    "docs/readiness.md",
    "portable",
    "CONTRIBUTING.md",
    "SECURITY.md",
    "run.py",
    "release",
    "studio.sh",
)


def export(destination: Path) -> None:
    def git(*args: str) -> str:
        return check_output(["git", *args], cwd=ROOT, text=True).strip()

    head = git("rev-parse", "HEAD")
    destination.mkdir(parents=True, exist_ok=False)
    archive = destination / "vitryc.zip"
    git(
        "archive",
        "--format=zip",
        "--prefix=vitryc/",
        f"--output={archive}",
        head,
        "--",
        *PRODUCT,
    )
    with TemporaryDirectory() as tmp:
        with ZipFile(archive) as source:
            source.extractall(tmp)
        root = Path(tmp) / "vitryc"
        # Build against the archived lock, never the invoking checkout's Poetry environment.
        env = dict(
            os.environ, POETRY_VIRTUALENVS_CREATE="true", POETRY_VIRTUALENVS_IN_PROJECT="true"
        )
        env.pop("VIRTUAL_ENV", None)
        env.pop("PYTHONPATH", None)
        run(["make", "setup"], cwd=root, env=env, check=True)
        run(["make", "tour", "test-web", "core"], cwd=root, env=env, check=True)
        run(
            ["poetry", "run", "python", "-B", "-m", "examples.workflows", "--export", "demo"],
            cwd=root,
            env=env,
            check=True,
        )
        copyfile(root / "src/studio/assets/Tour.html", destination / "Vitryc.html")
        (wheel,) = (root / "dist").glob("*.whl")
        copyfile(wheel, destination / wheel.name)
        # A single download should be useful without Git, Poetry or a running server.
        with ZipFile(archive, "a", compression=ZIP_DEFLATED) as bundle:
            bundle.write(destination / "Vitryc.html", "vitryc/Vitryc.html")
            bundle.write(wheel, f"vitryc/dist/{wheel.name}")
            for example in sorted((root / "demo").glob("*.json")):
                bundle.write(example, f"vitryc/demo/{example.name}")
    manifest = "".join(
        f"{sha256(p.read_bytes()).hexdigest()}  {p.name}\n" for p in sorted(destination.iterdir())
    )
    (destination / "SHA256SUMS").write_text(manifest)
    print(f"Private Vitryc build {head}\n{manifest}")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    export(parser.parse_args().destination.absolute())
