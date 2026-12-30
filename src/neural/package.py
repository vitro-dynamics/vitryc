"""Build the private offline kit from an explicit source list. Never glob user data."""

from hashlib import sha256
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[2]
LAB = ROOT / "src/neural"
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
    "reference-95.json",
    # Only the two published synthetic-input reference captures, never user runs.
    *(
        f"records/{case}/{file}"
        for case in ("reference", "transfer")
        for file in ("run.json", "attempts.jsonl", "study.json", "summary.json")
    ),
    "inputs.json",
    "open-98.json",
    "README.md",
)


def package():
    page = WEB / "dist/Neural.html"
    if not page.is_file():
        raise SystemExit("Run npm run build in src/studio/web first.")
    files = {f"runner/src/neural/{name}": (LAB / name).read_bytes() for name in FILES}
    files.update(
        {
            "Neural.html": page.read_bytes(),
            "start.py": (LAB / "start.py").read_bytes(),
            "README.md": (LAB / "README.md").read_bytes(),
            "runner/src/__init__.py": b"",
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
            (
                "audit",
                "src/neural/records/reference",
                "--panel",
                "src/neural/reference-95.json",
                "--require-exchange",
            ),
            ("audit", "src/neural/records/transfer"),
            ("score", "src/neural/example.json", "example"),
        ):
            subprocess.run(
                [sys.executable, "-ESB", "-m", "src.neural", *args],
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
