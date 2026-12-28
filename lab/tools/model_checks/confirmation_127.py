"""Independent English confirmation set: six subjects in each of five domains."""

from __future__ import annotations

Case = tuple[str, str, str, str, str]


def cases() -> list[Case]:
    """Return (domain, facts, claim template, gold answer, incorrect alternative)."""
    return [
        # entity: badge codes, then timed swaps
        (
            "entity",
            "At 08:00, Mirela was issued badge K41 and Tobias was issued badge R17. "
            "At 10:30, Mirela and Tobias swapped badges. There were no other badge changes that day.",
            "At 11:15, Mirela's badge code was {}.",
            "R17",
            "K41",
        ),
        (
            "entity",
            "Odette started the day at 09:30 with badge P22, and Casimir started at the same time with badge L58. "
            "They exchanged badges with each other at 13:45. No other exchanges took place.",
            "The badge Casimir held at 12:10 was {}.",
            "L58",
            "P22",
        ),
        (
            "entity",
            "Badge log. 07:15: Ines receives D03, Bram receives H76, and Yusuf receives V29. "
            "09:20: Ines and Bram swap badges. 11:50: Bram and Yusuf swap badges. The log has no further entries.",
            "As of 12:30, Yusuf was holding badge {}.",
            "D03",
            "V29",
        ),
        (
            "entity",
            "The front desk gave out three badges at 09:00: T64 to Leocadia, B90 to Niklas, and M12 to Priya. "
            "Leocadia and Priya traded badges at 11:10. Priya and Niklas traded badges at 15:40. "
            "Those were the only trades.",
            "At 14:05, the badge assigned to Priya was {}.",
            "T64",
            "B90",
        ),
        (
            "entity",
            "At 06:30, Halvard was given badge C35 and Zuri was given badge N81. "
            "The two of them swapped badges at 08:45 and swapped with each other again at 16:00. "
            "No other swaps happened.",
            "At 17:20, Halvard's badge code was {}.",
            "C35",
            "N81",
        ),
        (
            "entity",
            "Badge log. 10:00: Anselm receives F07, Keiko receives W53, and Rosalind receives J68. "
            "12:25: Anselm and Rosalind swap badges. 14:50: Anselm and Keiko swap badges. "
            "The log has no further entries.",
            "As of 15:30, Rosalind was holding badge {}.",
            "F07",
            "J68",
        ),
        # missing: cents fields, some explicitly missing
        (
            "missing",
            "Receipt 1 shows a total of 450 cents. The total on receipt 2 is missing. "
            "Receipt 3 shows a total of 725 cents.",
            "The total in cents for receipt 3 is {}.",
            "725",
            "450",
        ),
        (
            "missing",
            "Invoice A: shipping fee, 380 cents. Invoice B: shipping fee, missing. "
            "Invoice C: shipping fee, 615 cents.",
            "Shipping fee in cents on invoice B: {}.",
            "not recorded",
            "380",
        ),
        (
            "missing",
            "The clerk entered a deposit of 1200 cents for locker 14 and a deposit of 950 cents for locker 16. "
            "For locker 15, the deposit field was left blank.",
            "The deposit in cents for locker 15 is {}.",
            "not recorded",
            "950",
        ),
        (
            "missing",
            "Ticket P: price missing. Ticket Q: price 840 cents. Ticket R: price missing. "
            "Ticket S: price 275 cents.",
            "Price in cents of ticket Q: {}.",
            "840",
            "not recorded",
        ),
        (
            "missing",
            "Four parcels were logged. Parcel 21 has a postage amount of 530 cents. "
            "Parcel 22 has a postage amount of 665 cents. Parcel 23 has no postage amount on file. "
            "Parcel 24 has a postage amount of 410 cents.",
            "The postage amount in cents for parcel 23 is {}.",
            "not recorded",
            "665",
        ),
        (
            "missing",
            "The repair charge on work order D is 1875 cents. The repair charge on work order E is missing. "
            "The repair charge on work order F is 90 cents.",
            "The repair charge in cents on work order D is {}.",
            "1875",
            "not recorded",
        ),
        # planning: dependency chains with one ready task
        (
            "planning",
            "The bakery job has four tasks: Mixing, Proofing, Baking, and Glazing. "
            "Proofing can start only after Mixing is done. Baking can start only after Proofing is done. "
            "Glazing can start only after Baking is done. Mixing is done. The other three tasks are not done.",
            "The next task that is ready to start is {}.",
            "Proofing",
            "Baking",
        ),
        (
            "planning",
            "A garden project runs in this fixed order: Clearing, then Tilling, then Planting, then Watering. "
            "Each task requires the one before it to be finished. No task has been finished yet.",
            "The task that can be started now is {}.",
            "Clearing",
            "Tilling",
        ),
        (
            "planning",
            "Printing depends on Editing. Binding depends on Printing. Shipping depends on Binding. "
            "Editing depends on nothing. Editing and Printing are complete. Binding and Shipping are not complete.",
            "The only task ready to begin is {}.",
            "Binding",
            "Shipping",
        ),
        (
            "planning",
            "The wall must be finished in order. Sanding comes first and has no prerequisite. "
            "Priming requires Sanding. Painting requires Priming. Sealing requires Painting. "
            "Sanding, Priming, and Painting are done. Sealing is not done.",
            "The next task that is ready to start is {}.",
            "Sealing",
            "Painting",
        ),
        (
            "planning",
            "Mounting cannot begin until Drilling is finished. Drilling cannot begin until Measuring is finished. "
            "Wiring cannot begin until Mounting is finished. Measuring has no prerequisite. "
            "So far, only Measuring is finished.",
            "The task that can be started now is {}.",
            "Drilling",
            "Mounting",
        ),
        (
            "planning",
            "Folding depends on Drying. Drying depends on Washing. Washing depends on Sorting. "
            "Sorting depends on nothing. Sorting and Washing are complete. Drying and Folding are not complete.",
            "The only task ready to begin is {}.",
            "Drying",
            "Folding",
        ),
        # software: build-number limits, at and off the boundary
        (
            "software",
            "The installer accepts every build numbered 340 or higher. It rejects every build numbered below 340.",
            "The installer's result for build 340 is {}.",
            "accepted",
            "rejected",
        ),
        (
            "software",
            "The test server accepts only builds with a number greater than 512. "
            "Build 512 itself and all lower-numbered builds are rejected.",
            "On the test server, build 512 is {}.",
            "rejected",
            "accepted",
        ),
        (
            "software",
            "Rule for the legacy plugin: a build is accepted if its number is at most 275, "
            "and it is rejected if its number is more than 275.",
            "Under the legacy plugin rule, build 275 is {}.",
            "accepted",
            "rejected",
        ),
        (
            "software",
            "The archive tool accepts builds numbered strictly below 860. "
            "It rejects builds numbered 860 and above.",
            "The archive tool's result for build 860 is {}.",
            "rejected",
            "accepted",
        ),
        (
            "software",
            "The mobile gateway accepts only builds with a number greater than 1430. "
            "All other builds are rejected.",
            "On the mobile gateway, build 1431 is {}.",
            "accepted",
            "rejected",
        ),
        (
            "software",
            "Rule for the export module: a build is accepted if its number is 698 or lower, "
            "and it is rejected if its number is higher than 698.",
            "Under the export module rule, build 703 is {}.",
            "rejected",
            "accepted",
        ),
        # time: inclusive day windows, some extended
        (
            "time",
            "A museum pass is valid for 6 days in a row. Its first valid day is day 14, "
            "and day 14 counts as one of the 6 days. The pass was not extended.",
            "On day 19, the museum pass is {}.",
            "valid",
            "expired",
        ),
        (
            "time",
            "A ferry pass begins on day 31 and lasts 5 days, counting day 31 as the first day. "
            "It expires once those 5 days are over. The pass was not extended.",
            "The status of the ferry pass on day 36 is {}.",
            "expired",
            "valid",
        ),
        (
            "time",
            "A gym pass is valid from day 8 through day 21, including both day 8 and day 21. "
            "It is expired from day 22 onward.",
            "On day 8, the gym pass is {}.",
            "valid",
            "expired",
        ),
        (
            "time",
            "A parking pass was first issued for day 40 through day 52, with both days included. "
            "Before it ran out, it was extended by 4 days, so its last valid day moved 4 days later. "
            "After its last valid day, the pass is expired.",
            "The status of the parking pass on day 57 is {}.",
            "expired",
            "valid",
        ),
        (
            "time",
            "A rail pass starts on day 63 and originally lasts 10 days, counting day 63 as the first day. "
            "While it was still valid, 3 more days were added directly to the end. "
            "There were no other changes.",
            "When checked on day 74, the rail pass is {}.",
            "valid",
            "expired",
        ),
        (
            "time",
            "The first valid day of a pool pass is day 90 and the last valid day is day 97. "
            "The pass is valid on both of those days and every day between them. "
            "It was never extended, and it is expired after its last valid day.",
            "When checked on day 101, the pool pass is {}.",
            "expired",
            "valid",
        ),
    ]
