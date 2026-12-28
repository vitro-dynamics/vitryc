"""Verify the public SDK surface and a strict consumer against the actual wheel only."""

import argparse
import ast
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1] / "src/engine"
MYPY = ["uvx", "--from", "mypy==1.19.1", "mypy"]
CONSUMER = """from vitryc import Vitryc, Observer, check_trials, review as reports
from vitryc.types import Status, Verdict, Document, PanelStatus
from vitryc.capture import Capture, observe, validate

def capture_example() -> Capture:
    with observe("example",source="sample") as run:
        with run.span("tool.lookup",kind="tool"):
            pass
    return validate(run.export())

def review(client: Vitryc, trace: Document) -> tuple[Status, Verdict]:
    with client.concurrent_journal() as owner:
        saved = owner.ingest(trace,contract="publish-v1",expected_version=0)
    version: int = saved["version"]
    status = client.replay(saved["run"],at=20,known=25,version=version)["status"]
    task = client.tasks.get("example")
    result = task.claim("clear",actor="host",known=20,request="claim",expected_version=1)
    if result["created"]:
        return status, result["view"]["verdict"]
    return status, task.status(known=25)["verdict"]

def panel(doc: Document, pin: str) -> PanelStatus:
    return check_trials(doc,pin=pin)["status"]

def percent(client: Vitryc) -> float | None:
    return client.tasks.scorecard(known=1)["overall"]["correctness"]["percent"]

def playback(client: Vitryc, trace: Document, pin: str, receipt: bytes, expected: str) -> Status:
    packet = client.playback("demo", source=trace, contract="example", pin=pin, at=10, known=25)
    data: bytes = packet.data
    return packet.verify_review(receipt, pin=expected)["current"]

def structured() -> tuple[bool, bool, bool | None, tuple[str, ...]]:
    return (
        reports.build_allowed(105, bound="gt", limit=105),
        reports.valid_on(25, start=21, duration=4),
        reports.verify_cents({("B", "fee"): None}, subject="B", field="fee", claimed=None),
        reports.ready_steps({"pack": {"inspect"}, "inspect": set()}, completed=set()),
    )

def checker(facts: str, claim: str, *, claim_first: bool) -> reports.Answer:
    return "review"

def inspect(client: Vitryc, request: reports.Request, left: reports.Report,
            right: reports.Report | None, pin: str) -> reports.ReviewResult:
    evidence = reports.corroborate(client, request, left, right, run="r", pin=pin, at=1, known=2)
    status: Status = evidence["status"]
    route = reports.prepare(client, request, left, right, run="r", pin=pin, at=1, known=2,
                            domain="editing", claim="proposal")
    if route["path"] == "model":
        facts: str = route["facts"]
    elif route["path"] == "scope":
        missing: list[str] = route["missing"]
    else:
        answer: reports.Answer = route["finding"]
    return reports.review(client, request, left, right, run="r", pin=pin, at=1, known=2,
                          domain="editing", claim="proposal", checker=checker)

held: bool | None = reports.verify_custody({"a": "1"}, [], 0, "a", "1", participants=["a"])
value: int = Observer("example").invoke("1", "count", {}, lambda: 3)
"""
NEGATIVE = """from vitryc import Vitryc, Observer, review
c = Vitryc()
c.replay("r", version="latest", at=1, known=1)
c.tasks.get("t").claim("maybe",actor="a",known=1,request="c",expected_version=1)
c.tasks.get("t").status(known=2)["decision"]
Observer("example").finish("not bytes")
rate: float = c.tasks.scorecard(known=1)["overall"]["correctness"]["percent"]
report: review.Report = {"revision": "7"}
review.check("maht", "facts", "claim")
checker: review.Checker = lambda a, b: "A"
held: bool = review.verify_custody({"a": "1"}, [], 0, "a", "1", participants=["a"])
result: review.ReviewResult
result["facts"]
from vitryc.capture import observe
with observe("sample", source="sdk") as run:
    run.span("tool",kind="unrecognized")
"""


def check_surface():
    for path in ("sdk/__init__", "sdk/tasks", "observation/runtime"):
        tree = ast.parse((ROOT / f"{path}.py").read_text(encoding="utf-8"))
        for cls in (c for c in tree.body if isinstance(c, ast.ClassDef)):
            for fn in (f for f in cls.body if isinstance(f, ast.FunctionDef)):
                if fn.name.startswith("_") and fn.name != "__init__":
                    continue
                if not fn.returns or any(
                    not arg.annotation for arg in fn.args.args[1:] + fn.args.kwonlyargs
                ):
                    raise ValueError(f"Unannotated public method {cls.name}.{fn.name}")


def check(wheel):
    check_surface()
    with TemporaryDirectory() as directory:
        temp = Path(directory)
        with ZipFile(wheel) as bundle:
            if "vitryc/py.typed" not in bundle.namelist():
                raise ValueError("Missing PEP 561 marker")
            modules = [
                p for p in bundle.namelist() if p.startswith("vitryc/") and p.endswith(".py")
            ]
            if not modules or any(
                bundle.read(p) != (ROOT / p.removeprefix("vitryc/")).read_bytes() for p in modules
            ):
                raise ValueError("Wheel differs from source being checked")
        source = temp / "source"
        source.mkdir()
        (source / "vitryc").symlink_to(ROOT, target_is_directory=True)
        cache = [
            "--config-file",
            str(ROOT.parents[1] / "pyproject.toml"),
            "--explicit-package-bases",
            "--cache-dir",
            str(temp / "cache"),
        ]
        subprocess.run([*MYPY, *cache, *modules], check=True, cwd=source)
        review = [
            "vitryc/review/__init__.py",
            "vitryc/review/content.py",
            "vitryc/review/custody.py",
            "vitryc/review/structured.py",
            "vitryc/playback.py",
            "vitryc/commands/playback.py",
        ]
        if not set(review) <= set(modules):
            raise ValueError("Missing review SDK modules")
        subprocess.run([*MYPY, *cache, "--strict", *review], check=True, cwd=source)
        subprocess.run(
            ["uv", "venv", "--offline", "--python", "3.13", str(temp / "env")], check=True
        )
        python = temp / "env/bin/python"
        subprocess.run(
            [
                "uv",
                "pip",
                "install",
                "--no-index",
                "--no-deps",
                "--python",
                str(python),
                str(wheel.resolve()),
            ],
            check=True,
            cwd=temp,
        )
        cmd = [
            *MYPY,
            "--strict",
            "--python-executable",
            str(python),
            "--no-error-summary",
            "--no-pretty",
        ]
        (temp / "consumer.py").write_text(CONSUMER)
        (temp / "negative.py").write_text(NEGATIVE)
        subprocess.run([*cmd, "consumer.py"], cwd=temp, check=True)
        proc = subprocess.run([*cmd, "negative.py"], cwd=temp, capture_output=True, text=True)
        errors = [s.split(":")[1] for s in proc.stdout.splitlines() if ": error:" in s]
        expected = {str(n) for n in (3, 4, 5, 6, 7, 8, 9, 10, 11, 13, 16)}
        if proc.returncode != 1 or set(errors) != expected:
            raise ValueError(proc.stdout + proc.stderr)
        print(
            f"PASS: strict consumer and {len(expected)} negative typing controls on installed wheel"
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("wheel", type=Path)
    check(parser.parse_args().wheel)
