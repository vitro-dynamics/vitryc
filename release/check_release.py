"""Exercise the built wheel in an empty offline venv, never importing from the checkout."""

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def inspect(wheel):
    with ZipFile(wheel) as archive:
        files = archive.namelist()
        metadata = [p for p in files if p.endswith(".dist-info/METADATA")]
        require(len(metadata) == 1, "Expected one distribution")
        require(b"Requires-Dist:" not in archive.read(metadata[0]), "Unexpected runtime dependency")
        require(
            b"Author: Vitro Dynamics Limited" in archive.read(metadata[0]).splitlines(),
            "Distribution identity",
        )
        require("vitryc/py.typed" in archive.namelist(), "Missing PEP 561 marker")
        forbidden = (
            "vitryc/studies/",
            "vitryc/web/",
            "vitryc/use_cases/payments/",
            "vitryc/integrations/bridge.py",
            "vitryc/health.py",
        )
        for f in files:
            require(
                f.startswith(("vitryc/", metadata[0].split("/")[0] + "/"))
                and not f.startswith(forbidden),
                f"Unexpected wheel member: {f}",
            )
    print(
        f"{wheel.name}: {wheel.stat().st_size} bytes, {len(files)} files; no lab or runtime dependencies",
        flush=True,
    )


def installed():
    from vitryc import EventExport, Vitryc, Observer, VersionConflict

    def cli(*args, expected=0):
        p = subprocess.run(["vitryc", *args], capture_output=True, timeout=15)
        require(p.returncode == expected, (args, p.returncode, p.stderr))
        if expected == 2:
            require(not p.stdout, "Invalid input produced a decision")
            return None
        return json.loads(p.stdout)

    client, contract, trace = Vitryc.starter()
    statuses = [
        client.verify(trace, contract=contract, at=10, known=k)["status"] for k in (10, 12, 15)
    ]
    require(statuses == ["unknown", "clear", "violation"], "Installed starter replay changed")

    # Verify shipped diagnostics and template without checkout imports or model inference.
    from vitryc.tuning import input_pin

    case = dict(
        id="case",
        lane="guidance",
        skill="selection",
        split="dev",
        request="Which?",
        prior="A",
        current="B",
        answer="B",
        trials={},
    )
    study = dict(model="fixture", revision="v1", baseline="Answer", candidate="Check", cases=[case])
    for context in ("present", "missing"):
        case["trials"][context] = {
            arm: dict(
                reply="A",
                eos=True,
                input_tokens=4,
                generated_tokens=1,
                prompt_sha256=input_pin(study, case, context, arm),
            )
            for arm in ("baseline", "candidate")
        }
    Path("study.json").write_text(json.dumps(study))
    require(
        cli("diagnose", "study.json", "--html", "report.html")["pairs"] == 2,
        "Diagnostic pair mismatch",
    )
    require(
        "__VITRYC_DATA__" not in Path("report.html").read_text(encoding="utf-8"), "Missing report"
    )
    cli("diagnose", "study.json", "--html", "report.html", expected=2)
    require(
        cli("diagnose", "study.json", "--dataset", "dev.jsonl", "--approve-dev", "case")["examples"]
        == 2,
        "Missing corrections",
    )
    check = ["diagnose", "study.json"]
    panel = cli(*check, "--pin")["pin"]
    cli(*check, "--ci", "0" * 64, expected=2)
    require(cli(*check, "--ci", panel, expected=3)["status"] == "incomplete", "Missing evaluation")
    templates = cli("use-cases")
    require(
        {"publish", "payment-review", "cold-chain", "refund-dispute"}
        <= {x["name"] for x in templates},
        "Missing starters",
    )
    for row in templates:
        cli("init", row["name"], "--use-case", row["name"])
        health = cli("--project", row["name"], "doctor")
        require(
            health["ready"] and health["graphql"] == "not-installed", "Core health check failed"
        )
    project = "publish"
    client = Vitryc(project)
    selected = dict(run="release-42", contract="publish-v1", at=20)
    # A static release fixture pin catches unintended edits to the shipped policy.
    pin = client.contract_pin("publish-v1")
    require(pin == PUBLISH_PIN, "Unexpected publish-v1 policy; review version and fixture")
    raw = json.loads(Path(project, "trace.json").read_text())
    adapter = EventExport({e["id"]: dict(id=e["id"], policy=e["policy"]) for e in raw["events"]})
    payload = dict(
        operation=raw["run"],
        model=raw["model"],
        records=[
            dict(
                name=e["id"],
                source=e["agent"],
                occurred=e["at"],
                observed=e["seen"],
                inputs=e.get("requires", []),
                values=e["facts"],
            )
            for e in raw["events"]
        ],
    )
    args = [
        "--project",
        project,
        "gate",
        "publish/trace.json",
        "--contract",
        "publish-v1",
        "--run",
        "release-42",
        "--at",
        "20",
        "--pin",
        pin,
    ]
    for tick, code, status in ((21, 3, "unknown"), (25, 0, "clear"), (30, 1, "violation")):
        receipt = cli(*args, "--known", str(tick), expected=code)
        sdk = client.gate(payload, adapter=adapter, known=tick, pin=pin, **selected)
        require(
            receipt["status"] == sdk["status"] == status and sdk["passed"] == (code == 0),
            "SDK/CLI decision disagreement",
        )
    cli(*args[:-1], "0" * 64, "--known", "25", expected=2)
    require(not Path(project, "history.sqlite3").exists(), "A read created the journal")
    client.ingest(payload, adapter=adapter, contract="publish-v1", expected_version=0)
    try:
        client.ingest(payload, adapter=adapter, contract="publish-v1", expected_version=0)
    except VersionConflict:
        pass
    else:
        raise RuntimeError("Stale write accepted")
    task = client.tasks.create("tracked", contract="publish-v1", model="publisher", pin=pin, at=20)
    task.claim("clear", actor="agent", known=20, request="claim", expected_version=1)
    for i, event in enumerate(raw["events"]):
        task.observe(event, request=str(i), expected_version=i + 2)
    snapshot = cli("--project", project, "backup", "snapshot")
    cli("restore", "snapshot", "wrong", "--manifest-pin", "0" * 64, expected=2)
    require(not Path("wrong").exists(), "Created project on pin mismatch")
    head = client.check_journal()["journal_pin"]
    require(snapshot["journal_pin"] == head, "Snapshot logical content differs")
    restored = cli(
        "restore",
        "snapshot",
        "copy",
        "--manifest-pin",
        snapshot["manifest_pin"],
        "--journal-pin",
        head,
    )
    require(
        cli("--project", "copy", "doctor", "--journal-pin", head)["pin_match"], "Wrong recovery cut"
    )
    verifier = Path(__file__).resolve().parents[1] / "portable" / "check_journal.py"
    subprocess.run([sys.executable, "-I", verifier, "copy", head], check=True, timeout=10)
    require(restored["pinned"], "Unpinned restore")
    cli("--project", "snapshot", "recover-journal", expected=2)
    cli("--project", "copy", "recover-journal")
    copy = Vitryc("copy")
    timeline = cli("--project", "copy", "task", "playback", "tracked", "--known", "30")
    require(
        [v["verdict"] for v in timeline["frames"]]
        == ["unknown", "unknown", "established", "refuted"],
        "Task timeline changed after restore",
    )
    scores = ["--project", "copy", "scorecard", "--known", "30"]
    roster = cli(*scores, "--template")
    require(cli(*scores)["overall"]["correctness"]["percent"] is None, "Invented unlabeled score")
    roster["tasks"]["tracked"]["expected"] = "violation"
    Path("reference.json").write_text(json.dumps(roster))
    stats = cli(*scores, "--references", "reference.json")["overall"]
    require(
        stats["correctness"]["percent"] == 0
        and stats["wrong_answers"]["detected"]["percent"] == 100,
        "Task grade mismatch",
    )
    with copy.concurrent_journal():
        copy.ingest_batch([(dict(raw, run="another"), 0)], contract="publish-v1")
    retained = cli("--project", "copy", "check-continuity", "snapshot", "--journal-pin", head)
    require(retained["retained"] and retained["added_versions"] == 1, "Lost original cut")
    Path("order.json").write_text(
        json.dumps(
            dict(
                rules=[["lower", "lt", "a", "b"], ["upper", "lt", "b", "c"]],
                evidence={"a": 8, "c": 9},
            )
        )
    )
    require(cli("evaluate-order", "order.json")["status"] == "violation", "Skipped integer gap")

    require(
        Vitryc("copy").replay("release-42", version=1, at=20, known=25)["status"] == "clear",
        "Restore differs",
    )
    print(
        "PASS: templates, project health, gate exits 0/1/2/3, trusted adapter, stale writes and recovery"
    )

    arguments = {"order": "A17"}
    result = {"code": "CEDAR-82"}
    Path("args.json").write_text(json.dumps(arguments))
    Path("result.json").write_text(json.dumps(result))
    for raw, code, verdict in [
        (b'{ "code": "CEDAR-82" }', 0, "established"),
        (b'{"code":"MAPLE-17"}', 1, "refuted"),
        (b"{}", 3, "unknown"),
    ]:
        ob = Observer("order")
        ob.call("lookup-1", "lookup", arguments)
        ob.result("lookup-1", "lookup", result)
        checkpoint = ob.finish(raw)["checkpoint"]
        Path("trace.json").write_text(json.dumps(ob.export()))
        Path("reply.json").write_bytes(raw)
        flags = [
            "verify-field",
            "trace.json",
            "--checkpoint",
            checkpoint,
            "--run",
            "order",
            "--attempt",
            "lookup-1",
            "--tool",
            "lookup",
            "--arguments",
            "args.json",
            "--result",
            "result.json",
            "--response",
            "reply.json",
            "--field",
            "code",
        ]
        require(cli(*flags, expected=code)["verdict"] == verdict, verdict)
        Path("reply.json").write_bytes(raw + b" ")
        cli(*flags, expected=2)
    print("PASS: matching, contradicted, absent and misbound response controls")


PUBLISH_PIN = "84ef9ca724c76fe6d6439a7bc9f78a4ac8219b50c50fd22404d9cf8f183f539a"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("wheel", type=Path)
    parser.add_argument(
        "--resilience",
        action="store_true",
        help="Run POSIX process-loss checks against the installed wheel",
    )
    parser.add_argument(
        "--sources",
        action="store_true",
        help="Run signed coverage tests using temporary OpenSSH fixture keys",
    )
    args = parser.parse_args()
    wheel = args.wheel.resolve(strict=True)
    inspect(wheel)
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        env = root / "env"
        binary = env / ("Scripts" if os.name == "nt" else "bin")
        python = binary / ("python.exe" if os.name == "nt" else "python")
        subprocess.run(
            ["uv", "venv", "--offline", "--python", sys.executable, env], cwd=root, check=True
        )
        subprocess.run(
            [
                "uv",
                "pip",
                "install",
                "--offline",
                "--no-deps",
                "--no-index",
                "--python",
                python,
                wheel,
            ],
            cwd=root,
            check=True,
        )
        isolated = dict(
            os.environ,
            PATH=str(binary) + os.pathsep + os.environ["PATH"],
            PYTHONPATH="",
            PYTHONNOUSERSITE="1",
        )
        subprocess.run(
            [python, "-I", Path(__file__).with_name("check_namespace.py").resolve()],
            env=isolated,
            cwd=root,
            check=True,
        )
        subprocess.run(
            [
                python,
                "-I",
                "-c",
                "import runpy,sys;runpy.run_path(sys.argv[1])['installed']()",
                Path(__file__).resolve(),
            ],
            env=isolated,
            cwd=root,
            check=True,
            timeout=90,
        )
        if args.sources:
            subprocess.run(
                [
                    python,
                    "-I",
                    "-B",
                    Path(__file__).resolve().parents[1] / "lab/tools/check_sources.py",
                    "--installed",
                ],
                cwd=root,
                env=isolated,
                check=True,
                timeout=90,
            )
        if args.resilience:
            subprocess.run(
                [
                    python,
                    "-I",
                    "-B",
                    Path(__file__).resolve().parents[1] / "lab/tools/check_resilience.py",
                    "--scratch",
                    Path.cwd(),
                ],
                env=isolated,
                cwd=root,
                check=True,
                timeout=180,
            )


if __name__ == "__main__":
    main()
