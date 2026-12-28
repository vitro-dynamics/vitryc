"""Host-side capture and independent recomputation on a signed, fictional refund."""

import json
from pathlib import Path
import sys

from vitryc.authorization import integrity, lifecycle, lifecycle_demo


def demo(root):
    root.mkdir(mode=0o700, exist_ok=False)
    ledger = root / "ledger"
    did = lifecycle_demo.create(ledger)["decision_id"]
    request = lifecycle.playback(ledger, did, step=1)["request"]

    def scripted_agent(action):
        # A deliberately fixed claim. This is not a live model or processor.
        return json.dumps(dict(claim=integrity.SUCCESS, decision_id=did, action=action)).encode()

    raw, current = integrity.capture(ledger, did, scripted_agent, request)
    (root / "response.json").write_bytes(raw)
    summary = {"decision_id": did, "steps": {}}
    for step in (2, 3, 4):
        pair = integrity.pair(ledger, did, raw, step=step)
        (root / f"pair-{step}.json").write_text(json.dumps(pair, indent=2) + "\n", encoding="utf-8")
        integrity.verify_pair(ledger, did, raw, pair, step=step)
        summary["steps"][step] = pair["integrity"]["claim_status"]
    integrity.verify_pair(ledger, did, raw, current)
    return summary


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python examples/evidence/integrity_pair.py NEW_DIRECTORY")
    print(json.dumps(demo(Path(sys.argv[1])), indent=2))
