"""Build a fictional case packet in a new directory without touching any live project."""

import json
from pathlib import Path
import sys

from vitryc import Vitryc, sdk, workspace
from vitryc.journal import operations, reviews
from lab.studies import value_split


def build(root):
    root.mkdir(mode=0o700, parents=True, exist_ok=False)
    project = root / "demo"
    project.mkdir(mode=0o700)
    (project / "contracts.json").write_text(
        json.dumps(value_split.SPEC, indent=2) + "\n", encoding="utf-8"
    )
    client = Vitryc(project)
    trace = value_split.demo()
    for i in range(1, 4):
        client.ingest(
            {**trace, "events": trace["events"][:i]},
            contract=value_split.KEY,
            expected_version=i - 1,
        )
    with workspace.using(sdk.open_project(project)):
        reviews.add(
            trace["run"],
            3,
            "Demo reviewer",
            "escalate",
            "Two $30 issuances; the approval was corrected to no. Check the original grant and contact the queue owner. Do not issue a third refund.",
        )
        operations.backup(root / "snapshot")
    recovered = root / "restored"
    operations.restore(root / "snapshot", recovered)
    client = Vitryc(recovered)
    findings = []
    for i, event in enumerate(trace["events"], 1):
        original = client.replay(trace["run"], version=i, at=10, known=event["seen"])
        replay = client.replay(trace["run"], version=3, at=10, known=event["seen"])
        if original != replay:
            raise ValueError("Recovered historical view differs from saved version")
        findings.append(
            {
                "known": event["seen"],
                "issued": event["facts"]["outcome"],
                "policy": replay["status"],
            }
        )
    with workspace.using(sdk.open_project(recovered)):
        packet = reviews.export(trace["run"], 3)
    (root / "packet.json").write_text(json.dumps(packet, indent=2) + "\n", encoding="utf-8")
    return dict(findings=findings, change=packet["change"], notes=len(packet["reviews"]))


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python examples/refund_case.py NEW_DIRECTORY")
    print(json.dumps(build(Path(sys.argv[1])), indent=2))
