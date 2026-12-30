"""Build the private offline kit from an explicit source list. Never glob user data."""

from hashlib import sha256
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[2]
LAB = ROOT / "lab/neural"
WEB = ROOT / "src/studio/web"
FILES = (
    "__init__.py",
    "__main__.py",
    "cache.py",
    "calibration.py",
    "canvas.py",
    "capture.py",
    "evidence.py",
    "localization.py",
    "localization_report.py",
    "protocol.py",
    "replay.py",
    "review.py",
    "sensitivity.py",
    "server.py",
    "snapshots.py",
    "example.json",
    "payments.json",
    "inputs.json",
    "open-98.json",
    "requirements.txt",
    "README.md",
)


def package():
    page = WEB / "dist/Neural.html"
    if not page.is_file():
        raise SystemExit("Run npm run build in src/studio/web first.")
    files = {f"runner/lab/neural/{name}": (LAB / name).read_bytes() for name in FILES}
    files.update(
        {
            "Neural.html": page.read_bytes(),
            "start.py": (LAB / "start.py").read_bytes(),
            "README.md": (LAB / "README.md").read_bytes(),
            "runner/lab/__init__.py": b"",
            "runner/vitryc/__init__.py": b"",
            "runner/vitryc/adapters.py": (ROOT / "src/engine/adapters.py").read_bytes(),
            "runner/vitryc/observation/__init__.py": b"",
            "runner/vitryc/observation/binding.py": (
                ROOT / "src/engine/observation/binding.py"
            ).read_bytes(),
        }
    )
    out = ROOT / "dist/neural-lab"
    out.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=out) as work:
        stage = Path(work)
        archive = stage / "Vitryc-Neural-Lab.zip"
        with ZipFile(archive, "w") as bundle:
            for name, data in sorted(files.items()):
                item = ZipInfo(name, (2000, 1, 1, 0, 0, 0))
                item.external_attr = 0o100644 << 16
                bundle.writestr(item, data, compress_type=ZIP_DEFLATED)
        with ZipFile(archive) as bundle:
            bundle.extractall(stage)
        # The extracted runner must work without the development machine's SDK or site packages.
        for args in (
            ("check",),
            ("models",),
            ("calibrate",),
            ("score", "lab/neural/example.json", "example"),
        ):
            subprocess.run(
                [sys.executable, "-ESB", "-m", "lab.neural", *args],
                cwd=stage / "runner",
                check=True,
                stdout=subprocess.DEVNULL,
            )
        hashes = []
        for artifact in (stage / "Neural.html", archive):
            hashes.append(f"{sha256(artifact.read_bytes()).hexdigest()}  {artifact.name}\n")
            artifact.replace(out / artifact.name)
        (out / "SHA256SUMS").write_text("".join(hashes), encoding="ascii")
    print(out / archive.name)


if __name__ == "__main__":
    package()
