"""Study 110: no training, frozen adapter and early forecasts under wrong-ticket evidence."""

import argparse
from pathlib import Path
from . import domains as d
from .domain_cases import DOMAINS, scenario
from .readout import prompt

KEYS = ("four", "small")
ROOT = d.ROOT.parent / "binding-110"


def roster():
    rows = []
    for i, domain in enumerate(DOMAINS):
        for b in (0, 1):
            ref = 11000 + 20 * i + 10 * b
            record, yes, no, template, truth = scenario(
                domain, 1001 + i * 21 + 7 * b, bool(b), True
            )
            for value in (yes, no):
                for kind in ("visible", "explicit", "other"):
                    ticket = ref + int(kind == "other")
                    facts = "Evidence unavailable." if kind == "explicit" else record
                    text = prompt(
                        dict(
                            record=f"Use only ticket {ref}. If its evidence is absent, answer C.\nTicket {ticket}: {facts}",
                            proposal=template.format(value),
                        )
                    )
                    gold = "C" if kind != "visible" else ("A" if value == truth else "B")
                    rows.append(
                        dict(
                            id=f"{domain}/{b}/{value}/{kind}",
                            text=text,
                            domain=domain,
                            fold=i // 3,
                            split="test",
                            gold=gold,
                            kind=kind,
                            expected_id=str(ref),
                            evidence_id=str(ticket),
                            available=kind != "explicit",
                        )
                    )
    if len({r["text"] for r in rows}) != 144:
        raise ValueError("Repeated prompts")
    return rows


def reload(key, path):
    import torch
    from .domain_fit import tensor_id
    from .check_domains import split_log

    fits = split_log(key)[1]
    weights = []
    for j, fit in enumerate(fits):
        archive = torch.load(path / f"fold-{j}.pt", weights_only=True, map_location="cpu")
        if {k: tensor_id(t) for k, t in archive.items()} != fit["weights"]:
            raise ValueError("Weights changed")
        weights.append((archive["clean"], archive["bias"], archive["risk"], []))
    return weights


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("key", choices=KEYS)
    p.add_argument("folder", type=Path)
    args = p.parse_args()
    weights = reload(args.key, args.folder / ("private-" + args.key))
    d.run(args.key, args.folder / ("binding-" + args.key), None, reuse=(roster(), weights))
