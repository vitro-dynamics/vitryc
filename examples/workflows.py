"""Three local evidence sources. Run with python -m examples.workflows [--export NEW_DIR]."""

import argparse
from contextlib import closing
import csv
from io import BytesIO, StringIO
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from vitryc import EventExport, GitHubRun, Vitryc


def support():
    """Compare a support agent's $42 refund claim with the processor's revisions."""
    with closing(sqlite3.connect(":memory:")) as db:
        db.executescript("""
            CREATE TABLE receipts (order_id TEXT, amount INTEGER, occurred INTEGER,
                                   observed INTEGER, approval TEXT);
            INSERT INTO receipts VALUES ('S17', 4200, 10, 12, 'approved'),
                                        ('S17', 2400, 10, 15, 'approved');
        """)
        records = [
            dict(
                name="approved",
                source="Approvals",
                occurred=8,
                observed=9,
                inputs=[],
                values=dict(order="S17", cents=4200, state="confirmed"),
            )
        ]
        for order, amount, at, seen, ref in db.execute("SELECT * FROM receipts ORDER BY observed"):
            records.append(
                dict(
                    name="paid",
                    source="Processor",
                    occurred=at,
                    observed=seen,
                    inputs=[ref],
                    values=dict(order=order, cents=amount, state="confirmed"),
                )
            )
    adapter = EventExport(
        {
            "approved": {"id": "approval", "policy": "match"},
            "paid": {"id": "receipt", "policy": "match"},
        }
    )
    trace = adapter.normalize(
        dict(operation="Refund-S17", model="synthetic-support", records=records)
    )
    return dict(starter="refund-dispute", trace=trace, at=10, known=15)


def coding():
    """A green CI run does not establish which artifact the registry received."""
    export = json.loads(
        Path(__file__).with_name("evidence").joinpath("actions-run.json").read_bytes()
    )
    observed = 1767225700
    # The expected identity comes from the reviewer's selection, not the uploaded JSON.
    selection = GitHubRun("fictional/shop", "a" * 40, 15, 7342, 2, observed)
    ci = Vitryc().verify(export, adapter=selection, contract="ci-v1", at=observed, known=observed)
    if ci["status"] != "clear":
        raise ValueError("The selected CI attempt did not establish a passing result")

    # The local fixture represents an independent registry download. Never execute the archive.
    package = BytesIO()
    with ZipFile(package, "w") as archive:
        archive.writestr("build.txt", "build-99")
    with ZipFile(package) as archive:
        published = archive.read("build.txt").decode("ascii")
    events = [
        dict(
            id="review",
            agent="CI",
            policy="artifact-v1",
            at=10,
            seen=12,
            facts={"artifact": "build-42"},
        ),
        dict(
            id="publish",
            agent="Registry",
            policy="artifact-v1",
            at=20,
            seen=25,
            requires=["review"],
            facts={"artifact": published},
        ),
    ]
    trace = dict(run="Release-42", model="synthetic-coding", events=events)
    return dict(starter="publish", trace=trace, at=20, known=25)


def finance():
    """Check the inclusive limit in integer cents. No account or payment is involved."""
    rows = csv.DictReader(StringIO("proposal,amount_cents,observed\nP17,5000,10\nP17,5001,11\n"))
    events = [
        dict(
            id="proposal",
            agent="Purchasing",
            policy="amount",
            at=10,
            seen=int(row["observed"]),
            facts={"amount_cents": int(row["amount_cents"])},
        )
        for row in rows
        if row["proposal"] == "P17"
    ]
    trace = dict(run="Payment-P17", model="synthetic-finance", events=events)
    return dict(starter="payment-review", trace=trace, at=10, known=11)


WORKFLOWS = {
    "support": (support, "refund-dispute-v1", "Processor corrected $42.00 to $24.00."),
    "coding": (coding, "publish-v1", "CI passed, but the archive contains build-99, not build-42."),
    "finance": (
        finance,
        "payment-review-v1",
        "The revised proposal exceeds the $50 limit by one cent.",
    ),
}


def replay(root, request, contract):
    client = Vitryc.init(root, use_case=request["starter"])
    saved = client.ingest(request["trace"], contract=contract, expected_version=0)
    # Reopen from disk so each result comes from the saved evidence, not the input object.
    packet = Vitryc(root).playback(
        saved["run"],
        source=saved["version"],
        contract=contract,
        pin=client.contract_pin(contract),
        at=request["at"],
        known=request["known"],
    )
    return json.loads(packet.data)["frames"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--export", type=Path, help="new folder for Studio policy playback imports")
    output = parser.parse_args().export
    if output:
        output.mkdir(mode=0o700, parents=True, exist_ok=False)
    print("Synthetic cases • T = when evidence became known • no actions executed")
    with TemporaryDirectory() as tmp:
        for name, (example, contract, explanation) in WORKFLOWS.items():
            request = example()
            frames = replay(Path(tmp) / name, request, contract)
            print(
                f"\n{name.title()}: " + " → ".join(f"T{f['known']} {f['status']}" for f in frames)
            )
            print(explanation)
            if output:
                (output / f"{name}.json").write_text(
                    json.dumps(request, indent=2) + "\n", encoding="utf-8"
                )
    if output:
        print(f"\nStudio → Import → Policy playback → Choose file in {output}")


if __name__ == "__main__":
    main()
