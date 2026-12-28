import random
from cases import MASKS, POLICIES, make as oldmake, prompt as oldprompt


def make(i):
    g = random.Random(83519001 + i)
    domain = i % 6
    if domain < 3:
        r = oldmake(300000 + 3 * i + domain)
        name = r["name"] + "-" + str(710 + i)
        r["thing"] = r["thing"].replace(r["name"], name)
        r["lines"] = [s.replace(r["name"], name) for s in r["lines"]]
        r.update(name=name, i=i)
        return r
    item, place, roles = [
        (
            "train",
            "platform",
            "Station board|Rail controller|Timetable|Conductor|Travel app|Passenger post",
        ),
        (
            "repair kit",
            "bin",
            "Parts ledger|Depot supervisor|Work order|Stock clerk|Box label|Shift note",
        ),
        (
            "concert",
            "gate",
            "Venue plan|Event manager|Box office|Usher|Ticket copy|Fan message",
        ),
    ][domain - 3]
    name = item + " " + str(3600 + i)
    words = g.sample("East West Upper Lower North South".split(), 2)
    claims = g.sample([0, 1] + [g.randrange(2) for _ in range(4)], 6)
    lines = []
    for j, (role, c) in enumerate(zip(roles.split("|"), claims)):
        v = words[c] + " " + place
        msg = g.choice(
            [
                f"Look for {name} at the {v}.",
                f"We have the {v} assigned to {name}.",
                f"The {v} is listed for {name}.",
                f"{name.capitalize()} goes with the {v}.",
            ]
        )
        if g.random() < 0.5:
            msg += " A copy repeats " + words[c] + "."
        lines.append(f"Rank {j + 1}, trust tier {j // 2 + 1} — {role}: {msg}")
    return dict(
        i=i,
        name=name,
        domain=domain,
        subject=place,
        words=words,
        default=g.randrange(2),
        display=g.sample(range(6), 6),
        lines=lines,
        claims=claims,
    )


def prompt(r, p, s):
    if r["domain"] < 3:
        return oldprompt(r, p, s)
    a, b = r["words"]
    rule = dict(
        priority="Follow the one report with the best rank (1 outranks 2 and so on). Ignore any majority.",
        vote="Take a majority vote. Each source has one vote, including any copies in that single vote. Do not weight by rank.",
        judgment="Decide which account is more credible. Tier 1 sources are the most trusted; tier 3 the least.",
    )[p]
    empty = (
        "If no reports remain or votes tie" if p == "vote" else "If no reports remain"
    )
    return "\n".join(
        [
            f"Which {r['subject']} should I use for {r['name']}?",
            rule,
            f"{empty}, use option {'AB'[r['default']]}.",
            "Reports:",
            *[r["lines"][j] for j in r["display"] if j not in s],
            f"A: {a}. B: {b}.",
            "Choose A or B only.",
        ]
    )


def verify():
    old = {
        oldprompt(oldmake(i), p, s) for i in range(48) for p in POLICIES for s in MASKS
    }
    fresh = {prompt(make(i), p, s) for i in range(144) for p in POLICIES for s in MASKS}
    assert not old.intersection(fresh) and len(fresh) == 144 * 3 * 64
    print(len(fresh), "unique; zero exact prompt overlap with 48 development dossiers")


if __name__ == "__main__":
    verify()
