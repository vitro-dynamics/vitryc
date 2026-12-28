"""Exercise the signed gate with disposable, separate fixture authorities, never an external service."""

from copy import deepcopy
import json
from pathlib import Path
import secrets
import subprocess
import sys
from tempfile import TemporaryDirectory
import time

from vitryc import Vitryc


def require(ok, msg):
    if not ok:
        raise RuntimeError(msg)


def exercise(root, cli):
    project = root / "demo"
    client = Vitryc.init(project)
    publish, review, update = json.loads((project / "trace.json").read_text())["events"]
    allowed = root / "allowed"
    now = int(time.time())
    agents = ("CI", "Registry")
    with allowed.open("x") as f:
        for agent in (*agents, "Close"):
            key = root / agent
            subprocess.run(
                ["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", key], check=True, timeout=10
            )
            f.write(agent + " " + key.with_suffix(".pub").read_text())
    scope = dict(
        run="release-42",
        model="synthetic-publisher",
        pin=client.contract_pin("publish-v1"),
        contract="publish-v1",
        at=20,
        known=25,
        challenge=secrets.token_hex(32),
    )
    request = dict(scope=scope, issuers={a: dict(signer=a, last=1, previous=None) for a in agents})

    def closure(agent, *events):
        return dict(
            format="vitryc-source-v1",
            scope=request["scope"].copy(),
            issued=now,
            closed=True,
            agent=agent,
            signer=agent,
            last=len(events),
            records=[dict(sequence=i, event=e) for i, e in enumerate(events, 1)],
        )

    def sign(obj, key=None, namespace="vitryc-source-v1"):
        path = root / (obj["agent"] + ".json")
        raw = json.dumps(obj, sort_keys=True).encode()
        path.write_bytes(raw)
        sig = path.with_suffix(".json.sig")
        sig.unlink(missing_ok=True)
        subprocess.run(
            [
                "ssh-keygen",
                "-q",
                "-Y",
                "sign",
                "-f",
                root / (key or obj["agent"]),
                "-n",
                namespace,
                path,
            ],
            check=True,
            timeout=10,
        )
        return raw, sig

    def verify(sources):
        return client.signed_gate(
            request=request, sources=sources, allowed_signers=allowed, max_age=60, now=now
        )

    findings = []

    def accepted(sources, expected):
        output = verify(sources)
        require(
            output["status"] == expected and output["passed"] == (expected == "clear"), expected
        )
        path = root / "expected.json"
        path.write_text(json.dumps(request))
        cmd = [
            *cli,
            "--project",
            project,
            "signed-gate",
            path,
            "--allowed-signers",
            allowed,
            "--max-age",
            "60",
        ]
        for a in agents:
            cmd += ["--source", a, root / (a + ".json"), sources[a][1]]
        trial = subprocess.run(cmd, capture_output=True, timeout=15)
        require(
            trial.returncode == {"clear": 0, "unknown": 3, "violation": 1}[expected], trial.stderr
        )
        result = json.loads(trial.stdout)
        require(
            result["decision"] == output["decision"] and result["heads"] == output["heads"],
            "CLI mismatch",
        )
        findings.append(expected)
        return output

    rejected = []

    def reject(name, sources):
        try:
            verify(sources)
        except ValueError:
            rejected.append(name)
        else:
            raise AssertionError("Accepted " + name)

    sources = {"CI": sign(closure("CI", review)), "Registry": sign(closure("Registry", publish))}
    first = accepted(sources, "clear")

    def spend(expected, version):
        from vitryc.authorization.once import canonical, close_payload, CONTENT, NAMESPACE

        close = root / "close.json"
        close.write_bytes(canonical(request))
        matched = version == 2
        to_sign = close
        if matched:
            to_sign = root / "mirror.json"
            to_sign.write_bytes(
                close_payload(request, {"CI": [review], "Registry": [publish, update]})
            )
        signature = to_sign.with_suffix(".json.sig")
        signature.unlink(missing_ok=True)
        subprocess.run(
            [
                "ssh-keygen",
                "-q",
                "-Y",
                "sign",
                "-n",
                CONTENT if matched else NAMESPACE,
                "-f",
                root / "Close",
                to_sign,
            ],
            check=True,
            timeout=10,
        )
        command = [
            *cli,
            "--project",
            project,
            "signed-gate",
            close,
            "--allowed-signers",
            allowed,
            "--max-age",
            "60",
            "--consume",
            "Close",
            signature,
        ]
        for agent in agents:
            command += ["--source", agent, root / (agent + ".json"), sources[agent][1]]
        if matched:
            command.append("--match-contents")
            # Same signed count and prior prefix, but a different newly appended fact.
            replaced = closure("Registry", publish, dict(update, facts=publish["facts"]))
            sign(replaced)
            require(
                subprocess.run(command, capture_output=True, timeout=10).returncode == 2,
                "Substitution accepted",
            )
            sources["Registry"] = sign(closure("Registry", publish, update))
        run = subprocess.run(command, capture_output=True, timeout=10)
        if expected == "downgrade":
            require(
                run.returncode == 2 and b"Cannot downgrade" in run.stderr,
                "Witness downgrade accepted or not exercised",
            )
            return
        require(run.returncode == {"clear": 0, "violation": 1}[expected], run.stderr)
        require(json.loads(run.stdout)["version"] == version, "Wrong signed check version")
        try:
            client.consume_signed(
                request=request,
                sources=sources,
                allowed_signers=allowed,
                max_age=60,
                witness="Close",
                witness_signature=signature,
                match_contents=matched,
            )
        except ValueError as exc:
            require("already consumed" in str(exc), exc)
        else:
            raise RuntimeError("Challenge repeated")

    spend("clear", 1)
    reject("missing issuer", {"CI": sources["CI"]})
    request["issuers"]["CI"]["last"] = 0
    sources["CI"] = sign(closure("CI"))
    accepted(sources, "unknown")
    request["issuers"]["CI"]["last"] = 1
    sources["CI"] = sign(closure("CI", review))
    for agent in agents:
        request["issuers"][agent]["previous"] = first["heads"][agent]
    request["scope"] = {**scope, "known": 30, "challenge": secrets.token_hex(32)}
    reject("previous cut and challenge", sources)
    request["issuers"]["Registry"]["last"] = 2
    sources["CI"] = sign(closure("CI", review))
    correct = closure("Registry", publish, update)
    sources["Registry"] = sign(correct)
    accepted(sources, "violation")
    spend("violation", 2)
    require(
        client.signed_record(scope["run"])["record"]["receipt"]["status"] == "violation",
        "Reconciliation mismatch",
    )
    require(
        client.signed_record(scope["run"], version=1)["record"]["receipt"]["status"] == "clear",
        "First cut overwritten",
    )
    saved_request = deepcopy(request)
    latest = client.signed_record(scope["run"])["record"]["receipt"]
    for agent in agents:
        request["issuers"][agent]["previous"] = latest["heads"][agent]
    request["scope"]["challenge"] = secrets.token_hex(32)
    sources["CI"] = sign(closure("CI", review))
    sources["Registry"] = sign(closure("Registry", publish, update))
    spend("downgrade", 3)
    request = saved_request
    sources["CI"] = sign(closure("CI", review))
    require(client.check_journal()["consumed"] == 2, "Missing receipts")

    def substitute(name, obj, **options):
        reject(name, {**sources, "Registry": sign(obj, **options)})

    substitute("signature from other issuer", correct, key="CI")
    substitute("wrong namespace", correct, namespace="vitryc-test-other")
    substitute("unclosed", dict(correct, closed=False))
    substitute("expired", dict(correct, issued=now - 61))
    substitute("future", dict(correct, issued=now + 1))
    substitute("truncated", closure("Registry", publish))
    substitute("count mismatch", dict(correct, records=correct["records"][:1]))
    substitute(
        "rewritten prefix",
        closure("Registry", dict(publish, facts={"artifact": "build-99"}), update),
    )
    substitute("wrong authority", closure("Registry", publish, dict(update, agent="CI")))
    substitute("issuer substituted role", closure("Registry", publish, dict(update, id="review")))
    substitute("out of scope", closure("Registry", publish, dict(update, seen=31)))
    for key, value in [
        ("contract", "old"),
        ("run", "other"),
        ("model", "other"),
        ("challenge", "0" * 64),
        ("pin", "a" * 64),
        ("at", 21),
        ("known", 29),
    ]:
        substitute("scope " + key, dict(correct, scope={**correct["scope"], key: value}))
    for n in (1, 3, True):
        bad = deepcopy(correct)
        bad["records"][1]["sequence"] = n
        substitute("sequence " + str(n), bad)
    raw, sig = sign(correct)
    reject("modified bytes", {**sources, "Registry": (raw + b" ", sig)})
    request["issuers"]["Registry"]["last"] = 0
    substitute("rollback", closure("Registry"))
    # Deliberately violate BOTH trust premises: the source signs a truncated stream,
    # and the host supplies the same wrong terminal position. No visible gap remains.
    request["issuers"]["Registry"]["last"] = 1
    sources["Registry"] = sign(closure("Registry", publish))
    from vitryc.authorization.once import close_payload

    try:
        close_payload(request, {"CI": [review], "Registry": [publish, update]})
    except ValueError as exc:
        require("count mismatch" in str(exc), exc)
    else:
        raise RuntimeError("Mirror accepted hidden tail")
    hidden = verify(sources)
    require(hidden["status"] == "clear", "Revisit the hidden-tail control")
    return dict(decisions=findings, rejected=rejected, false_watermark_control=hidden["status"])


if __name__ == "__main__":
    command = ["vitryc"] if "--installed" in sys.argv else [sys.executable, "-B", "run.py"]
    with TemporaryDirectory() as tmp:
        print(json.dumps(exercise(Path(tmp), command), indent=2))
