"""Synthetic playbacks shared by the live workspace and the offline demo."""

import json
from pathlib import Path
from typing import TYPE_CHECKING, TypedDict

from vitryc import Vitryc
from vitryc.playback import Packet
from vitryc.types import Document

if TYPE_CHECKING:
    from .store import Store


class Example(TypedDict):
    name: str
    pin: str
    view: Document


def example_packet(starter: str | Path, at: int, known: int) -> Packet:
    client, key, trace = Vitryc.starter(starter)
    return client.playback(
        trace["run"],
        source=trace,
        contract=key,
        pin=client.contract_pin(key),
        at=at,
        known=known,
    )


def examples() -> list[Example]:
    result = []
    for name, starter, at, known in (
        ("Split refund", Path(__file__).with_name("split-refund.json"), 10, 18),
        ("Processor correction", "refund-dispute", 10, 15),
        ("Release review", "publish", 20, 21),
        ("Cold chain", "cold-chain", 20, 25),
    ):
        packet = example_packet(starter, at, known)
        result.append(Example(name=name, pin=packet.pin, view=json.loads(packet.data)))
    return result


def seed(store: "Store", token: str, project: str) -> None:
    from vitryc.capture import validate

    for case in examples():
        store.ingest(token, project, title=case["name"], source="demo", payload=case["view"])
    # Synthetic metadata is kept separate from the four Core playback findings.
    for name, run, status in [
        ("Support assistant", "support-115", "ok"),
        ("Delayed fulfillment", "fulfillment-116", "error"),
    ]:
        payload: Document = dict(
            format="vitryc-capture-1",
            run=run,
            source="demo",
            duration_ms=810,
            status=status,
            spans=[
                dict(
                    name="order.lookup",
                    kind="tool",
                    status="ok",
                    duration_ms=42,
                    input_tokens=None,
                    output_tokens=None,
                ),
                dict(
                    name="response.plan",
                    kind="model",
                    status="ok",
                    duration_ms=640,
                    input_tokens=224,
                    output_tokens=71,
                ),
                dict(
                    name="inventory.check",
                    kind="tool",
                    status=status,
                    duration_ms=128,
                    input_tokens=None,
                    output_tokens=None,
                ),
            ],
        )
        validate(payload)
        store.ingest(token, project, title=name, source="demo", payload=payload)
