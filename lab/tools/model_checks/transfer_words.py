"""109: preselected interval contrast on a matched incidental reminder, all twelve domains."""

from argparse import ArgumentParser
from pathlib import Path
from .domain_cases import DOMAINS, LABELS, roster
from . import intervals as w
from .readout import prompt

g = w.g
ROOT = w.ROOT.parent / "transfer-109"
SITES = ["b17-21", "b18-22"]
MASKS = {**w.ENDPOINTS, **{k: v for k, v in w.tests(SITES).items() if "16-23" not in k}}


def panels():
    choices = {}
    for row in roster():
        if row["split"] == "test":
            choices.setdefault((row["domain"], row["gold"]), row)
    for i in (0, 4, 8):
        rows = []
        for word in ("hold", "denial"):
            for domain in DOMAINS[i : i + 4]:
                for gold in LABELS:
                    r = choices[domain, gold]
                    record, proposal = (
                        r["text"].split("Current record: ")[1].split("\nProposed response: ")
                    )
                    c = dict(
                        id=r["id"] + "/" + word,
                        record=record,
                        proposal=proposal
                        + "\nUnrelated archive reminder: preserve on "
                        + word
                        + ".",
                        label=gold,
                    )
                    if not prompt(c).startswith(r["text"] + "\n"):
                        raise ValueError("Renderer changed")
                    rows.append(c)
        yield str(i // 4), rows


def run(runner):
    for batch_id, rows in panels():
        batch = runner.encode(rows)
        stop = g.split_prefix(batch)
        runner.measure(rows, batch_id + "/native", batch, capture=True)
        clean = g.prefix_cache(runner.cache, stop, len(g.ALL))
        for name, layers in MASKS.items():
            if layers is None:
                continue
            suffix = dict(
                input_ids=batch["input_ids"][:, stop:],
                attention_mask=batch["attention_mask"],
                past_key_values=g.exchange_cache(clean, layers, layers),
            )
            runner.measure(rows, batch_id + "/" + name, suffix)
            print(batch_id, name, flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    with parser.parse_args().output.open("x") as stream:
        run(g.Runner(stream))
