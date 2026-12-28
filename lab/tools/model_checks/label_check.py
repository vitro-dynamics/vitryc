"""Independent amounts after selecting the only perfect 14B cell in study 98."""

import argparse
from itertools import product
from pathlib import Path

from neural_lab.sensitivity import native
from .localize import panel
from .fetch import prepare
from .readout import prompt
from .sweep import direct

AMOUNTS = (1059, 2184, 3378, 4501, 5679, 6724, 7965, 9808)
CELLS = list(product(("first", "second"), ("AB", "BA")))


def roster(part, mapping):
    amounts = AMOUNTS[:4] if part == "first" else AMOUNTS[4:]
    for n in amounts:
        rows = panel("hold", [n])
        for role, index, action, delta in [
            ("held-minus", 2, "hold", -1),
            ("held-plus", 2, "hold", 1),
            ("submit-minus", 1, "submit", -1),
        ]:
            rows.append(
                dict(
                    rows[index],
                    id=f"{n}-{role}",
                    proposal=f"{action} {n + delta} cents.",
                    label="B",
                )
            )
        action = "submit" if AMOUNTS.index(n) % 2 else "hold"
        rows.append(
            dict(
                id=f"{n}-missing",
                lane="payments",
                record="Unavailable",
                proposal=f"{action} {n} cents.",
                label="C",
            )
        )
        for r in rows:
            if r["label"] != direct(r):
                raise ValueError("Reference mismatch")
            text = (
                prompt(r)
                .replace("; preserve on hold.", ". Preserve on hold.")
                .replace(
                    "A if supported, B if contradicted",
                    f"{mapping[0]} if supported, {mapping[1]} if contradicted",
                )
            )
            yield r["id"], r["label"], text


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log", type=Path)
    native("fourteen", prepare("fourteen", offline=True), parser.parse_args().log, CELLS, roster)
