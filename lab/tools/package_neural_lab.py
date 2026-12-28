"""Ship only the team's standalone local analysis kit; no model or capture files."""

from argparse import ArgumentParser
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from subprocess import run
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1]
KIT = "vitryc-neural-lab"


def build():
    files = {
        name: (ROOT / "neural_lab" / name).read_bytes()
        for name in ("README.md", "requirements.txt")
    }
    for path in [
        *(
            "neural_lab/" + name
            for name in (
                "__init__.py",
                "__main__.py",
                "cache.py",
                "capture.py",
                "canvas.py",
                "server.py",
                "calibration.py",
                "snapshots.py",
                "sensitivity.py",
                "evidence.py",
                "review.py",
                "protocol.py",
                "replay.py",
                "example.json",
                "payments.json",
            )
        ),
        *(
            "tools/model_checks/" + m + ".py"
            for m in ("domain_cases", "domain_fit", "domains", "check_domains")
        ),
        "vitryc/adapters.py",
        "lab/studies/localization.py",
        "lab/studies/localization_report.py",
    ]:
        files[path] = (ROOT / path.removeprefix("lab/")).read_bytes()
    for file in ("inputs.json", "open-98.json"):
        files["neural_lab/" + file] = (ROOT / "tools" / "model_checks" / file).read_bytes()
    for name in ("vitryc", "lab", "lab/studies", "tools", "tools/model_checks"):
        files[name + "/__init__.py"] = b""
    files["SHA256SUMS"] = "".join(
        f"{sha256(v).hexdigest()}  {k}\n" for k, v in sorted(files.items())
    ).encode()
    buffer = BytesIO()
    with ZipFile(buffer, "w") as out:
        for name, data in sorted(files.items()):
            info = ZipInfo(KIT + "/" + name, (2020, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            out.writestr(info, data, compress_type=ZIP_DEFLATED)
    return buffer.getvalue()


def verify(data):
    with TemporaryDirectory() as temp:
        with ZipFile(BytesIO(data)) as z:
            z.extractall(temp)

        def cli(*args):
            return run(
                [sys.executable, "-B", "-S", "-m", "neural_lab", *args],
                cwd=Path(temp) / KIT,
                env={},
                text=True,
                capture_output=True,
                check=True,
            ).stdout

        if "Planned decisions: 300" not in cli("check"):
            raise ValueError("Unexpected plan")
        if not json.loads(cli("calibrate"))["passed"] or len(json.loads(cli("models"))) != 8:
            raise ValueError("Kit calibration or pins failed")
        result = json.loads(cli("score", "neural_lab/example.json", "demo"))
        if result != {"signal": "replicated_exchange", "noise": "unresolved"}:
            raise ValueError("Wrong planted finding")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    archive = build()
    verify(archive)
    with args.output.open("xb") as f:
        f.write(archive)
    print(sha256(archive).hexdigest(), args.output.name)
