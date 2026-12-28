"""Run with the installed Core SDK: python examples/review/report_scope.py"""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Mapping, Optional

from vitryc import Vitryc
from vitryc.review import CONTRACT, Evidence, Report, Request, corroborate as _corroborate
from vitryc.types import Document

STARTER = Path(__file__).with_name("report-scope.json")
JOIN = ("customer", "account", "document", "revision", "date", "unit")


def intake(request: Mapping[str, object], report: Mapping[str, object], run: str) -> Document:
    """Study baseline only. Trusts reported coverage and agreement, unlike corroborate."""
    facts = {"requested_" + k: request[k] for k in JOIN if k in request}
    for k in (*JOIN, "lifecycle", "sources", "coverage"):
        if k in report:
            facts[k] = report[k]
    event = dict(
        id="scope", agent="Report intake", policy="eligible-v1", at=10, seen=12, facts=facts
    )
    return dict(run=run, model="synthetic-intake", events=[event])


def corroborate(
    client: Vitryc,
    request: Request,
    registry: Optional[Report],
    archive: Optional[Report],
    *,
    run: str,
    pin: str,
) -> Evidence:
    """Legacy study clock. Use vitryc.review directly for real observations."""
    return _corroborate(client, request, registry, archive, run=run, pin=pin, at=10, known=12)


def demo() -> None:
    with TemporaryDirectory() as tmp:
        client = Vitryc.init(Path(tmp) / "review", use_case=STARTER)
        # Demo only. In production, pin the reviewed definition outside the evidence path.
        pin = client.contract_pin(CONTRACT)
        sample = json.loads(STARTER.read_text())["trace"]["events"][0]["facts"]
        request = Request(
            customer=sample["requested_customer"],
            account=sample["requested_account"],
            document=sample["requested_document"],
            revision=sample["requested_revision"],
            date=sample["requested_date"],
            unit=sample["requested_unit"],
        )
        report = {k: v for k, v in sample.items() if not k.startswith("requested_")}
        for case, revision in [("stale", 6), ("missing", None), ("current", 7)]:
            record = dict(report, revision=revision)
            if revision is None:
                del record["revision"]
            trace = intake(request, record, case)
            result = client.gate(trace, contract=CONTRACT, pin=pin, run=case, at=10, known=12)
            print(case, result["status"], "review content" if result["passed"] else "withhold")

        current = Report(
            customer=sample["customer"],
            account=sample["account"],
            document=sample["document"],
            revision=7,
            date=sample["date"],
            unit=sample["unit"],
            lifecycle=sample["lifecycle"],
            content="Gross weight: 90 kg",
        )
        disputed = current.copy()
        disputed["content"] = "Gross weight: 95 kg"
        for name, second in [
            ("agreement", current.copy()),
            ("dispute", disputed),
            ("absent", None),
        ]:
            evidence = corroborate(client, request, current, second, run=name, pin=pin)
            print(name, evidence["status"], evidence["content"] or "withhold")


if __name__ == "__main__":
    demo()
