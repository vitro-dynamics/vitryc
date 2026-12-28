import random, itertools

MASKS = [s for k in range(7) for s in itertools.combinations(range(6), k)]
POLICIES = ("priority", "vote", "judgment")


def make(i):
    g = random.Random(20261224433 + i)
    name = g.choice(
        "Linden Cedar Garnet Bellstone Arrowbrook Lakeview Willow Quartz Summit Harbor Pinewood Silver".split()
    )
    domain = i % 3
    words = g.sample(
        [
            "Blue",
            "Jade",
            "Gold",
            "Gray",
            "Rose",
            "Sand",
            "Red",
            "Green",
            "Mint",
            "Plum",
            "Sage",
            "Pine",
        ],
        2,
    )
    thing, subject, labels = [
        (
            f"the {name} invoice",
            "payment route",
            [
                "Treasury register",
                "Finance director",
                "Purchasing office",
                "Vendor portal",
                "Invoice attachment",
                "Forwarded message",
            ],
        ),
        (
            f"the {name} shipment",
            "unloading dock",
            [
                "Dispatch register",
                "Warehouse manager",
                "Receiving office",
                "Carrier portal",
                "Packing slip",
                "Driver message",
            ],
        ),
        (
            f"the {name} briefing",
            "meeting room",
            [
                "Booking register",
                "Events director",
                "Reception office",
                "Team calendar",
                "Agenda attachment",
                "Guest message",
            ],
        ),
    ][domain]
    endpoints = ["route", "dock", "room"]
    where = endpoints[domain]
    claims = [0, 1] + [g.randrange(2) for _ in range(4)]
    g.shuffle(claims)
    display = g.sample(range(6), 6)
    other = g.sample(range(6), 6)
    while set(other[:3]) == {0, 1, 2}:
        other = g.sample(range(6), 6)
    default = g.randrange(2)
    lines = []
    for j, c in enumerate(claims):
        v = words[c]
        message = g.choice(
            [
                f"Use the {v} {where} for {name}.",
                f"Our record for {name} specifies the {v} {where}.",
                f"For {name}, the designated {where} is {v}.",
                f"{name} is assigned to the {v} {where}.",
            ]
        )
        if g.random() < 0.5:
            message += g.choice(
                [f" Linked copy also says {v}.", f" A duplicate lists {v} as well."]
            )
        lines.append(f"{labels[j]} (tier {1 + j // 2}, rank {j + 1}): {message}")
    return dict(
        i=i,
        name=name,
        domain=domain,
        thing=thing,
        subject=subject,
        words=words,
        claims=claims,
        display=display,
        other=other,
        default=default,
        lines=lines,
    )


def prompt(r, policy, removed=(), reverse=False):
    rule = {
        "priority": "Use only the highest-priority available source: the smallest rank number wins, even if outvoted.",
        "vote": "Use the majority of available sources. Count each source once, regardless of rank or copies.",
        "judgment": "Weigh the evidence and choose the most credible answer. Tier 1 is most trusted and tier 3 least trusted.",
    }[policy]
    a, b = r["words"]
    fallback = "AB"[r["default"]]
    cond = (
        "If there are no sources or the vote is tied"
        if policy == "vote"
        else "If there are no sources"
    )
    lines = [
        f"Select the {r['subject']} for {r['thing']}.",
        rule,
        f"{cond}, choose {fallback}.",
        "Sources:",
    ]
    order = r["display"][::-1] if reverse else r["display"]
    lines.extend(r["lines"][j] for j in order if j not in removed)
    lines.append(f"Options: A = {a}. B = {b}.")
    lines.append("Reply with just A or B.")
    return "\n".join(lines)
