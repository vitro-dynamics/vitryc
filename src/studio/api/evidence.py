"""Server-owned starter definitions. Clients can submit traces but never select paths or rules."""

from __future__ import annotations

import json
from typing import Any

from vitryc import Vitryc
from vitryc.settings import Settings

Json = dict[str, Any]
STARTERS = {
    "refund-dispute": (10, 15),
    "publish": (20, 21),
    "payment-review": (10, 10),
    "cold-chain": (20, 25),
    "refund-limit": (20, 30),
}


def template(starter: str = "refund-dispute") -> Json:
    at, known = STARTERS[starter]
    _, _, trace = Vitryc.starter(starter)
    trace["run"] += "-import"
    return dict(starter=starter, at=at, known=known, trace=trace)


def playback(body: Json, settings: Settings | None = None) -> Json:
    settings = settings or Settings()
    if not isinstance(body, dict) or set(body) != {"starter", "at", "known", "trace"}:
        raise ValueError("Expected one starter and trace, with two cutoffs")
    starter, trace = body["starter"], body["trace"]
    if (
        not isinstance(starter, str)
        or starter not in settings.starters
        or not isinstance(trace, dict)
    ):
        raise ValueError("Choose a Studio starter")
    if not isinstance(trace.get("run"), str) or not 1 <= len(trace["run"]) <= 96:
        raise ValueError("Invalid run name")
    client, key, _ = Vitryc.starter(starter, parameters=settings.policies.get(starter))
    packet = client.playback(
        trace["run"],
        source=trace,
        contract=key,
        pin=client.contract_pin(key),
        at=body["at"],
        known=body["known"],
    )
    value: Json = json.loads(packet.data)
    return value
