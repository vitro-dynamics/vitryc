"""The Vitryc side: one exported case becomes the file Studio's Import page opens.

The browser never supplies the rule. A file names the packaged `refund-limit` policy, and
Studio rebuilds the finding with its own limits. The pin proves both used the same rule.
"""

from __future__ import annotations

from collections import defaultdict
from contextlib import closing
from http.client import HTTPConnection
import json
from pathlib import Path
from typing import Any, NamedTuple
from urllib.parse import urlsplit

from lab.pilot.intake import Export, outside_git, write_private
from vitryc import Vitryc

STARTER = "refund-limit"


class Packet(NamedTuple):
    request: dict[str, Any]
    finding: str
    pin: str  # SHA-256 of the case Studio stores.


def parameters(policy: dict[str, Any]) -> dict[str, dict[str, int]]:
    """Paste into the `policies` section of Studio's settings file."""
    caps = dict(action_cap=policy["action_cap_cents"], order_cap=policy["order_cap_cents"])
    return {"refund-v1": caps}


def _conflict(rows: list[dict[str, Any]], owners: dict[str, set[str]]) -> bool:
    """Two different answers for the same moment. Neither can be trusted over the other."""
    versions: dict[tuple[str, int], dict[str, Any]] = {}
    issued: dict[str, int] = {}
    for row in rows:
        if (
            versions.setdefault((row["refund_id"], row["seen_at"]), row) != row
            or issued.setdefault(row["refund_id"], row["issued_at"]) != row["issued_at"]
            or len(owners[row["refund_id"]]) > 1
        ):
            return True
    return False


def _facts(
    rows: list[dict[str, Any]], covers: bool, case: dict[str, Any], currency: str, seen: int
) -> dict[str, Any]:
    latest: dict[str, dict[str, Any]] = {}
    for row in rows:
        old = latest.get(row["refund_id"])
        if row["seen_at"] <= seen and (old is None or old["seen_at"] < row["seen_at"]):
            latest[row["refund_id"]] = row
    target = latest[case["refund_id"]]
    facts = {}
    if target["outcome"] in ("success", "failure"):
        facts["outcome"] = target["outcome"]
    if target["approval"]:
        facts["approval"] = target["approval"]
    if target["currency"] == currency and target["amount_cents"] is not None:
        facts["action_cents"] = target["amount_cents"]
    # Rows issued later are already gone. A tie has no order, so it blocks a clearance instead.
    others = [r for r in latest.values() if r is not target]
    earlier = [r for r in others if r["issued_at"] < target["issued_at"]]
    counted = [
        r
        for r in (*earlier, target)
        if r["outcome"] == "success" and r["currency"] == currency and r["amount_cents"]
    ]
    if target in counted:
        facts["known_issued_cents"] = sorted(r["amount_cents"] for r in counted)
        if covers and all(r["outcome"] == "failure" or r in counted for r in others):
            facts["complete_issued_cents"] = facts["known_issued_cents"]
    return facts


def _utc(value: int) -> str:
    from datetime import datetime, timezone

    return datetime.fromtimestamp(value, timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


def _request(
    case: dict[str, Any],
    rows: list[dict[str, Any]],
    coverage: list[dict[str, Any]],
    owners: dict[str, set[str]],
    currency: str,
) -> dict[str, Any]:
    """Only evidence known by the cutoff goes in, so the file cannot leak a later correction."""
    known = case["known_at"]
    target = [r for r in rows if r["refund_id"] == case["refund_id"]]
    conflict = _conflict(rows, owners)
    events: list[dict[str, Any]] = []
    at = known
    export = "Payments export"
    if conflict:
        events = [
            dict(id="refund", at=known, seen=known, agent=export, policy="refund-v1", facts={}),
            dict(
                id="order records",
                at=known,
                seen=known,
                agent=export,
                policy="conflict-v1",
                facts={"records": "contradict each other"},
            ),
        ]
    elif target:
        at = target[0]["issued_at"]
        rows = [r for r in rows if r["issued_at"] <= at]
        others = sorted(
            {(r["issued_at"], r["refund_id"]) for r in rows if r["refund_id"] != case["refund_id"]}
        )
        names = {refund: f"earlier refund {n}" for n, (_, refund) in enumerate(others, 1)}
        for row in rows:
            if row["refund_id"] in names:
                facts = {
                    "amount_cents": row["amount_cents"],
                    "currency": row["currency"],
                    "outcome": row["outcome"],
                }
                events.append(
                    dict(
                        id=names[row["refund_id"]],
                        at=row["issued_at"],
                        seen=row["seen_at"],
                        agent=export,
                        policy="record-v1",
                        facts={k: v for k, v in facts.items() if v is not None},
                    )
                )
        through: dict[int, int] = {}
        for row in sorted(coverage, key=lambda r: r["complete_through"]):
            through[row["seen_at"]] = row["complete_through"]
        start = min([at, *through])
        for seen, period in through.items():
            facts = {"complete_through": _utc(period)}
            if period >= at:
                facts["includes_this_refund"] = "yes"
            events.append(
                dict(
                    id="refund history",
                    at=start,
                    seen=seen,
                    agent="Completeness sign-off",
                    policy="coverage-v1",
                    facts=facts,
                )
            )
        links = sorted(names.values()) + ["refund history"] * bool(through)
        previous = None
        first = min(r["seen_at"] for r in target)
        for seen in sorted({r["seen_at"] for r in rows} | set(through)):
            if seen < first:
                continue
            covers = any(s <= seen and period >= at for s, period in through.items())
            facts = _facts(rows, covers, case, currency, seen)
            if facts != previous:
                events.append(
                    dict(
                        id="refund",
                        at=at,
                        seen=seen,
                        agent=export,
                        policy="refund-v1",
                        links=links,
                        facts=facts,
                    )
                )
                previous = facts
    trace = {"run": case["case_id"], "model": "not-recorded", "events": events}
    return {"starter": STARTER, "at": at, "known": known, "trace": trace}


def packets(export: Export) -> dict[str, Packet]:
    policy = export.manifest["policy"]
    client, contract, _ = Vitryc.starter(STARTER, parameters=parameters(policy))
    pin = client.contract_pin(contract)
    by_order, attested = defaultdict(list), defaultdict(list)
    for row in export.refunds:
        if row not in by_order[row["order_id"]]:  # An export may repeat a row exactly.
            by_order[row["order_id"]].append(row)
    for row in export.coverage:
        attested[row["order_id"]].append(row)
    found = {}
    for case in export.cases:
        known = case["known_at"]
        rows = [r for r in by_order[case["order_id"]] if r["seen_at"] <= known]
        owners: dict[str, set[str]] = defaultdict(set)
        for row in export.refunds:
            if row["seen_at"] <= known:
                owners[row["refund_id"]].add(row["order_id"])
        coverage = [r for r in attested[case["order_id"]] if r["seen_at"] <= known]
        request = _request(case, rows, coverage, owners, policy["currency"])
        playback = client.playback(
            case["case_id"],
            source=request["trace"],
            contract=contract,
            pin=pin,
            at=request["at"],
            known=known,
        )
        frames = json.loads(playback.data)["frames"]
        found[case["case_id"]] = Packet(request, frames[-1]["status"], playback.pin)
    return found


def save(export: Export, folder: Path) -> int:
    """One import file per case, plus the pins the operator checks after import."""
    folder = outside_git(folder)
    folder.mkdir(mode=0o700)
    made = packets(export)
    for case_id, packet in made.items():
        if not case_id.replace("-", "").replace("_", "").isalnum():
            raise ValueError("Use letters, digits, - and _ in case IDs")
        write_private(folder / f"{case_id}.json", json.dumps(packet.request, indent=1) + "\n")
    settings = {
        "policies": {STARTER: parameters(export.manifest["policy"])},
        "studio": {"seed_examples": False},
    }
    write_private(folder / "studio-settings.json", json.dumps(settings, indent=2) + "\n")
    pins = {case_id: packet.pin for case_id, packet in made.items()}
    write_private(folder / "pins.json", json.dumps(pins, indent=1, sort_keys=True) + "\n")
    return len(made)


def send(folder: Path, url: str, token: str) -> int:
    """Import a saved folder into a Studio on this computer and check every pin."""
    parts = urlsplit(url)
    if parts.scheme != "http" or parts.hostname != "127.0.0.1" or not parts.port:
        raise ValueError("Send only to Studio on this computer: http://127.0.0.1:PORT")

    def call(path: str, body: Any = None) -> Any:
        headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
        data = None if body is None else json.dumps(body).encode()
        # Not urlopen: it would send private cases through a proxy or follow a redirect.
        with closing(HTTPConnection("127.0.0.1", parts.port, timeout=30)) as studio:
            studio.request("GET" if data is None else "POST", path, data, headers)
            reply = studio.getresponse()
            if reply.status >= 300:
                raise ValueError(f"Studio answered {reply.status}: {reply.read(300).decode()}")
            return json.load(reply)

    pins = json.loads((folder / "pins.json").read_text(encoding="utf-8"))
    project = call("/api/me")["projects"][0]["id"]
    for case_id, pin in pins.items():
        request = json.loads((folder / f"{case_id}.json").read_text(encoding="utf-8"))
        if call(f"/api/projects/{project}/playbacks", request)["pin"] != pin:
            raise ValueError(
                f"Studio read {case_id} differently. Start it with this folder's "
                "studio-settings.json, in a new home folder"
            )
    return len(pins)
