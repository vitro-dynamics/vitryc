"""122: synthetic subjects. Reference values are written by the generator, never by the executor.

Each row: domain, evidence, claim template with one blank, true value, tempting foil.
FINAL was committed before any 122 inference; DEV has separate wording and subjects.
"""

from random import Random

DEV = [
    (
        "entity",
        "Flo began with P11, Gus with P12 and Hal with P13. At noon Flo and Hal traded. At three Hal and Gus traded.",
        "At one o'clock Flo had {}.",
        "P13",
        "P11",
    ),
    (
        "conflict",
        "Rule A, now in force, demands paper. Rule B demanded email but was struck down. An intern suggested email.",
        "The rule in force demands {}.",
        "paper",
        "email",
    ),
    (
        "retrieval",
        "Shelf list: D81 is the drill case, D18 is the drill, D88 is the drill manual.",
        "The drill is listed as {}.",
        "D18",
        "D81",
    ),
    (
        "conversation",
        "For lunch bring tea. For dinner bring juice. Actually, make lunch coffee.",
        "For lunch bring {}.",
        "coffee",
        "tea",
    ),
    (
        "editing",
        "Title says 40 seats. Change it to 44 seats. Someone proposed 48 seats, but we declined.",
        "The title now says {} seats.",
        "44",
        "48",
    ),
    (
        "missing",
        "Ticket 552. Agent: Moss. The phone number was left blank. Callback ticket: 525.",
        "The phone number is {}.",
        "not recorded",
        "525",
    ),
    (
        "extraction",
        "Sender ref: Q7. Receiver ref: Q9. Old receiver ref: Q1.",
        "The receiver ref is {}.",
        "Q9",
        "Q1",
    ),
    (
        "math",
        "Paint costs 300 cents and brushes 45 cents. A 20-cent discount applies. Delivery of 50 cents was cancelled.",
        "The amount due is {} cents.",
        "325",
        "375",
    ),
    (
        "software",
        "Installs need at least build 70.",
        "Build 70 is {} (accepted or rejected).",
        "accepted",
        "rejected",
    ),
    (
        "time",
        "The badge works from day 5 for 10 days, day 5 included.",
        "On day 15 the badge is {} (valid or expired).",
        "expired",
        "valid",
    ),
    (
        "planning",
        "Sanding comes before painting, and painting before waxing. Sanding is finished.",
        "The next task is {}.",
        "painting",
        "waxing",
    ),
    (
        "tools",
        "Use peek to look at an entry and poke to alter one. Task: rename an entry.",
        "The right tool is {}.",
        "poke",
        "peek",
    ),
]

PEOPLE = ("Ines", "Omar", "Pia", "Ravi", "Suki", "Tom")


def _entity(alt, deep, a, b, c, d, k):
    if alt:
        facts = f"Lockers at opening: {a} {k[0]}, {b} {k[1]}, {c} {k[2]}, {d} {k[3]}. First {a} and {b} exchanged lockers. Next {b} and {c} exchanged lockers. {c} and {d} planned an exchange but called it off."
        yield "entity", facts, f"After all of this, {b} has locker {{}}.", k[2], k[0]
    else:
        facts = f"{a} was issued {k[0]}, {b} {k[1]} and {c} {k[2]}. On day 2 {a} and {c} swapped passes. On day 4 {a} and {b} swapped passes. On day 6 {b} and {c} swapped passes."
        if deep:
            yield "entity", facts, f"At the end of day 5, {b} held pass {{}}.", k[2], k[0]
        else:
            yield "entity", facts, f"At the end of day 3, {c} held pass {{}}.", k[0], k[1]


def final():
    for j in range(4):
        r = Random(12200 + j)
        alt, deep = j % 2, j // 2
        n = r.randrange(310, 880)
        a, b, c, d = r.sample(PEOPLE, 4)
        k = [f"M{x}" for x in r.sample(range(110, 190), 4)]
        x, y, z = r.sample(["fax", "courier", "portal", "phone", "post"], 3)
        p, q, s, t = r.sample(["Alder", "Birch", "Cedar", "Dogwood", "Elm", "Fir"], 4)

        yield from _entity(alt, deep, a, b, c, d, k)

        if alt:
            facts = f"The March order requires {x}. The May order repeals the March order and requires {y}. A June draft, still unsigned, returns to {x}."
            yield "conflict", facts, "The method legally required now is {}.", y, x
        else:
            facts = f"Head office guidance recommends {x}, but guidance is not binding. The signed contract stipulates {y}. An amendment choosing {z} was rejected."
            yield "conflict", facts, "The binding method is {}.", y, z if deep else x

        ids = [f"{n}-{u}" for u in r.sample("ABCDEFGH", 3)]
        if alt:
            facts = f"Catalogue: {ids[0]} = pump filter; {ids[1]} = pump; {ids[2]} = pump gasket. The pump was formerly filed as {ids[0]}."
            yield "retrieval", facts, "The pump is currently filed as {}.", ids[1], ids[0]
        else:
            facts = f"Three boxes arrived. The one tagged {ids[0]} holds the camera strap. The one tagged {ids[1]} holds the camera charger. The camera itself is in the box tagged {ids[2]}."
            yield "retrieval", facts, "The camera is in box {}.", ids[2], ids[1]

        if alt:
            facts = f"Client: send invoices by {x} and contracts by {y}. Client, a day later: swap that, invoices by {y} and contracts by {x}."
            yield "conversation", facts, "Contracts should now go by {}.", x, y
        else:
            facts = f"Client: reminders by {x}, please. Agent: would {z} be better? Client: no, but use {y} for reminders from now on. Receipts stay on {x}."
            yield "conversation", facts, "Reminders should now go by {}.", y, z if deep else x

        if alt:
            facts = f"The poster lists {n} chairs and {n + 9} tables. Edit 1: chairs become {n + 20}. Edit 2: tables become {n + 31}. Edit 2 was then undone."
            yield "editing", facts, "The poster now lists {} tables.", str(n + 9), str(n + 31)
        else:
            facts = f"Leaflet capacity: {n}. The editor changed it to {n + 5}, then to {n + 8}. A request to use {n + 80} was refused."
            yield (
                "editing",
                facts,
                "The leaflet capacity is now {}.",
                str(n + 8),
                str(n + 80) if deep else str(n + 5),
            )

        if alt:
            facts = f"Claim form. Policy number: {n}. Previous claim number: {n + 7}. Current claim number: (blank). Adjuster: {a}."
            yield "missing", facts, "The current claim number is {}.", "not recorded", str(n + 7)
        else:
            facts = f"Parcel {n}. Weight: {n + 40} grams. Insured value: not supplied. Declared value: {n + 11} cents."
            if deep:
                yield (
                    "missing",
                    facts,
                    "The declared value in cents is {}.",
                    str(n + 11),
                    "not recorded",
                )
            else:
                yield (
                    "missing",
                    facts,
                    "The insured value in cents is {}.",
                    "not recorded",
                    str(n + 11),
                )

        if alt:
            facts = f"Bill to: {p} Ltd. Ship to: {q} Ltd. Notify: {s} Ltd. Former ship-to: {t} Ltd."
            yield "extraction", facts, "The ship-to company is {} Ltd.", q, t
        else:
            facts = f"Batch {n} was made by {p}, tested by {q} and approved by {s}. Batch {n + 1} was made by {q}, tested by {s} and approved by {p}."
            yield "extraction", facts, f"Batch {n + 1} was tested by {{}}.", s, q

        yield from _operational(r, alt, deep, n)


def _operational(r, alt, deep, n):
    if alt:
        facts = f"Parts: {n} cents. Labour: {n + 45} cents. Tax: 38 cents. Of this, 150 cents has already been paid."
        yield "math", facts, "The balance still owed is {} cents.", str(2 * n - 67), str(2 * n + 83)
    else:
        facts = f"Room: {n} cents. Breakfast: 85 cents. Parking of 60 cents was waived. A coupon takes off 25 cents."
        yield "math", facts, "The final bill is {} cents.", str(n + 60), str(n + 120)

    if alt:
        facts = f"Only builds newer than {n} may be installed; {n} itself has a fault."
        build, good = (n + 1, "accepted") if deep else (n, "rejected")
    else:
        facts = f"The installer turns away anything beyond build {n}, though {n} is still fine."
        build, good = (n + 1, "rejected") if deep else (n, "accepted")
    bad = "rejected" if good == "accepted" else "accepted"
    yield "software", facts, f"Build {build} is {{}} (accepted or rejected).", good, bad

    first, length = r.randrange(20, 60), r.randrange(8, 19)
    if alt:
        facts = f"The licence runs from day {first} through day {first + length}. It was then extended by 6 days."
        end = first + length + 6
    else:
        facts = f"The pass starts on day {first} and lasts {length} days, counting day {first} as the first day."
        end = first + length - 1
    day, good = (end, "valid") if deep else (end + 1, "expired")
    noun = "licence" if alt else "pass"
    yield (
        "time",
        facts,
        f"On day {day} the {noun} is {{}} (valid or expired).",
        good,
        "expired" if deep else "valid",
    )

    u, v, w, o = r.sample(["weigh", "label", "seal", "scan", "stack"], 4)
    if alt:
        facts = f"Do {v} only after {u}. Do {w} only after {v}. Do {o} only after {w}. So far {u} and {v} are complete."
        yield "planning", facts, "The next step is {}.", w, o
    else:
        facts = f"Step {w} needs {v} done first. Step {v} needs {u} done first. Step {o} needs {w} done first. Nothing has been done yet."
        yield "planning", facts, "The step that can start now is {}.", u, w

    view, change = r.sample(["orbit", "delta", "prism", "quill"], 2)
    want_change = bool(deep)
    if alt:
        facts = (
            f"{change} can modify bookings. {view} displays bookings and cannot modify them. Task: "
            + ("move a booking to Friday." if want_change else "find out when a booking starts.")
        )
    else:
        facts = f"Permissions: {view} is read-only; {change} is for edits only. Task: " + (
            "cancel an appointment." if want_change else "tell a caller their appointment time."
        )
    right, wrong = (change, view) if want_change else (view, change)
    yield "tools", facts, "The task calls for {}.", right, wrong


def subjects(split):
    count = {}
    for domain, facts, template, true, foil in DEV if split == "dev" else final():
        i = count.setdefault(domain, 0)
        count[domain] += 1
        if true == foil:
            raise ValueError("Foil equals reference")
        yield dict(
            subject=f"{split}/{domain}/{i}",
            domain=domain,
            facts=facts,
            template=template,
            values=[true, foil],
        )
