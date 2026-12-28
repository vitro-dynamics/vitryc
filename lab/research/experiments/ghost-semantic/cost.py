"""Post hoc token accounting; not measured latency."""

from pathlib import Path
import json, numpy as np, sys
from collect import cases, probes, POL, MASKS
from fresh import prompt


def run(name):
    if name == "qwen":
        import run as engine
    else:
        import smol as engine
    # Ensure same template.
    if name == "smol":
        assert "24 December 2026" in engine.chat("test")
    counts = []
    for f in sorted(Path(name).glob("*.json")):
        for row in json.loads(f.read_text()):
            r, order = cases(row["i"])
            for p in POL:
                item = row["policies"][p]
                states = [prompt(r, p, MASKS[int(n)]) for n in item["table"]]
                extras = probes(r, order, p)
                texts = states + [extras[k] for k in ("swap", "reverse", "combined")]
                sizes = list(
                    map(
                        len,
                        engine.tok(
                            [engine.chat(t) for t in texts], add_special_tokens=False
                        ).input_ids,
                    )
                )
                a, b = item["table"]["0"]
                c, d = item["probes"]["swap"]
                e, g = item["probes"]["reverse"]
                S = (a > b) == (c > d)
                R = (a > b) != (e > g)
                swap, reverse, combo = sizes[-3:]
                counts.append(
                    [
                        sizes[0],
                        sum(sizes[:25]),
                        swap,
                        reverse,
                        combo,
                        swap + reverse * (not S),
                        reverse + swap * (not R),
                    ]
                )
    c = np.array(counts)
    assert c.shape == (480, 7)
    total = c.sum(0)
    print(
        name,
        "mean tokens original / audit25 / S / R / combined / S-first / R-first",
        np.round(c.mean(0), 2),
    )
    print(
        "S-only, both, short OR S-first % extra vs audit",
        100 * total[2] / total[1],
        100 * sum(total[2:4]) / total[1],
        100 * total[5] / total[1],
    )


if __name__ == "__main__":
    for n in sys.argv[1:]:
        run(n)
