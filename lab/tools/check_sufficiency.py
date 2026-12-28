"""15C: reference-value masking on frozen answers, not new sessions or counted API calls."""

from collections import Counter
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from tools.check_agent_answers import CONTRACT, KEY, check
from vitryc import Vitryc


def measure():
    rows = check()["results"]
    output = {}
    with TemporaryDirectory() as tmp:
        Path(tmp, "contracts.json").write_text(json.dumps({KEY: CONTRACT}), encoding="utf-8")
        client = Vitryc(tmp)
        pin = client.contract_pin(KEY)
        for name, remove in [
            ("neither", ("balance", "expected_op")),
            ("balance", ("expected_op",)),
            ("decision", ("balance",)),
            ("available", ()),
        ]:
            counts = Counter()
            for sid, r in rows.items():
                if not r["proposal"]:
                    counts["no_proposal"] += 1
                    continue
                facts = {k: v for k, v in r["observed"].items() if k not in remove}
                event = dict(
                    id="answer",
                    agent="Host",
                    policy="comparison",
                    at=100,
                    seen=100,
                    facts={**facts, **r["proposal"]},
                )
                result = client.gate(
                    dict(run=sid, model="archived", events=[event]),
                    run=sid,
                    contract=KEY,
                    pin=pin,
                    at=100,
                    known=100,
                )["status"]
                if not remove and result != r["status"]:
                    raise AssertionError(sid)
                counts[("wrong_" if r["wrong_fields"] else "correct_") + result] += 1
            if counts["wrong_clear"] or counts["correct_violation"] or sum(counts.values()) != 256:
                raise AssertionError(counts)
            output[name] = dict(counts)
    return output


if __name__ == "__main__":
    print(json.dumps(measure(), indent=2, sort_keys=True))
