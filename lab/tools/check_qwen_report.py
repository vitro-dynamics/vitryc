"""Offline verification of the pinned read-only Qwen fixture. No inference or dispatch."""

from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import sys

from vitryc import Vitryc, Observer, sdk, verify_neural, workspace
from vitryc.journal import operations
from vitryc.observation import runtime
from .run_qwen_agent import FILES, MODEL, REVISION


def check(record):
    if (record["model"], record["revision"], record["weights_sha256"]) != (
        MODEL,
        REVISION,
        FILES["model.safetensors"],
    ):
        raise ValueError("Wrong fixture model metadata")
    trace = record["trace"]
    state = verify_neural(trace, record["probes"], checkpoint=trace["checkpoint"])
    if [e["kind"] for e in trace["events"]] != ["neural", "call", "result", "neural", "response"]:
        raise ValueError("Expected two generations around one tool attempt")
    call, result = trace["events"][1:3]
    if (
        call["tool"] != "lookup_order"
        or not result["ok"]
        or call["digest"] != runtime.fingerprint({"order_id": "A17"})
        or result["digest"] != runtime.fingerprint({"tracking_code": "CEDAR-82"})
    ):
        raise ValueError("Tool commitments disagree with the fixed test")
    exact = state["response_sha256"] == sha256(b"CEDAR-82").hexdigest()
    if record["outcome"] != ("exact_match" if exact else "not_exact"):
        raise ValueError("Answer grade does not match the response digest")
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        client = Vitryc.init(root / "project")
        for i in range(1, state["step"] + 1):
            prefix = runtime.replay(trace, step=i)
            export = dict(trace, events=trace["events"][:i], checkpoint=prefix["checkpoint"])
            restored = Observer.resume(export, checkpoint=prefix["checkpoint"])
            if restored.state() != prefix:
                raise ValueError("Prefix replay mismatch")
            client.save_runtime(export, expected_version=i - 1)
        with workspace.using(sdk.open_project(root / "project")):
            operations.backup(root / "backup")
        operations.restore(root / "backup", root / "restored")
        copy = Vitryc(root / "restored")
        if trace != copy.load_runtime(
            trace["run"], version=state["step"], checkpoint=trace["checkpoint"]
        ):
            raise ValueError("Restored trace mismatch")
    return {
        "model": record["model"],
        "verified_prefixes": state["step"],
        "tool_return_matched": True,
        "answer_exact": exact,
        "restored": True,
        "source": "bundled commitments; no independent signature",
    }


if __name__ == "__main__":
    print(json.dumps(check(runtime.read(Path(sys.argv[1]))), indent=2))
