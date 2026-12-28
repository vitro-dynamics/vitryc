"""Independent English challenge panel."""


def cases() -> list[tuple[str, str, str, str, str]]:
    """Return (domain, evidence, claim template, gold, foil) for each subject."""
    return [
        (
            "entity",
            "At 08:00 Ada had badge J14, Ben had C52, and Noor had W38. "
            "Ada and Ben traded badges at 08:15. Ben and Noor traded at 08:45. "
            "Noor and Ada traded at 09:15.",
            "At 09:00 Noor held badge {}.",
            "J14",
            "W38",
        ),
        (
            "entity",
            "The noon badge list showed S61 for Liv, N24 for Omar and D85 for Inez. "
            "At 12:20 Liv exchanged badges with Inez. At 12:50 Liv exchanged "
            "badges with Omar.",
            "The code on Liv's badge at 13:10 was {}.",
            "N24",
            "D85",
        ),
        (
            "entity",
            "Ravi started the shift at 07:00 with badge P73, June with V16, and "
            "Eli with H42. The badge swaps were Eli with Ravi at 07:30, June "
            "with Eli at 08:30, and Ravi with June at 09:30.",
            "The badge June held at 08:05 was {}.",
            "V16",
            "P73",
        ),
        (
            "entity",
            "At 14:00 badge B37 was with Mei, G92 with Cal and K54 with Tess. "
            "Cal and Tess swapped badges at 14:10. Mei and Cal did the same "
            "at 14:25, followed by Tess and Mei at 14:40.",
            "At 14:55 the badge in Mei's possession was {}.",
            "G92",
            "K54",
        ),
        (
            "entity",
            "At 10:00 Kit held R48, Jo held F31 and Val held M65. Val traded "
            "badges with Jo at 10:10 and then with Kit at 10:25. At 10:50 Jo "
            "and Kit traded badges.",
            "Val's badge at 10:40 was {}.",
            "R48",
            "F31",
        ),
        (
            "entity",
            "The desk issued badge L26 to Bo, A83 to Pia and T57 to Gus at "
            "16:00. Pia and Bo switched badges at 16:15. Gus switched badges "
            "with Bo at 16:30 and with Pia at 16:45.",
            "At 17:00 Pia held badge {}.",
            "A83",
            "L26",
        ),
        (
            "missing",
            "The stall ledger lists rent and power charges in cents. For stall "
            "A, rent is 850 and power is 125. For stall B, rent is 920 and the "
            "power field is blank. For stall C, rent is 780 and power is 140.",
            "The power charge in cents for stall B is {}.",
            "not recorded",
            "125",
        ),
        (
            "missing",
            "Each parcel slip has boxes for postage and insurance, both in cents. "
            "Slip 31 shows 415 for postage and no entry for insurance. Slip 32 "
            "shows 530 for postage and 85 for insurance. Slip 33 shows 460 for "
            "postage and 70 for insurance.",
            "On slip 32 the insurance amount in cents is {}.",
            "85",
            "not recorded",
        ),
        (
            "missing",
            "The cafe logs the sale and the tip in cents for each order. On the "
            "first order the sale was 640 and the tip was 95. On the second the "
            "sale was 810 and the tip was 120. On the third the sale field was "
            "left empty and the tip was 75.",
            "For the third order, the sale amount in cents was {}.",
            "not recorded",
            "75",
        ),
        (
            "missing",
            "The bike rental log gives all amounts in cents. The entry for the "
            "red bike gives a fee of 375 but omits the deposit. The blue bike "
            "has a fee of 425 and a deposit of 900. The green bike has a deposit "
            "of 800 but no fee entry.",
            "The rental fee for the red bike, in cents, is {}.",
            "375",
            "425",
        ),
        (
            "missing",
            "A statement has separate columns for tolls and parking, measured in "
            "cents. Monday's row has 230 under tolls and 500 under parking. "
            "Tuesday's row has a blank under tolls and 650 under parking. "
            "Wednesday's row has 310 under tolls and a blank under parking.",
            "In Tuesday's row the amount for parking in cents is {}.",
            "650",
            "not recorded",
        ),
        (
            "missing",
            "The print shop tracks paper and ink costs in cents. Job 17 lists "
            "only the ink cost of 185. Job 18 lists 340 for paper and 210 for "
            "ink. Job 19 lists only the paper cost of 275.",
            "For job 17 the paper cost in cents is {}.",
            "not recorded",
            "340",
        ),
        (
            "planning",
            "A repair has three tasks. Prime requires Sand to be finished, and "
            "Paint requires Prime to be finished. Sand has no prerequisites. "
            "No work has started.",
            "The next task that can start is {}.",
            "Sand",
            "Prime",
        ),
        (
            "planning",
            "The four tasks for a shipment must be completed in this order: "
            "Pick, Pack, Label, Dispatch. Pick and Pack are complete. Neither "
            "of the other tasks has started.",
            "The shipment is ready for the task named {}.",
            "Label",
            "Dispatch",
        ),
        (
            "planning",
            "The entire publishing plan consists of Draft, Edit and Print. "
            "Print must wait for Edit to finish. Edit must wait for Draft to "
            "finish. Only Draft is done, and nothing is in progress.",
            "The task available to begin now is {}.",
            "Edit",
            "Print",
        ),
        (
            "planning",
            "A batch goes through four tasks, one at a time. Bake follows Shape, "
            "Shape follows Knead, and Knead follows Mix. None of the tasks "
            "has started.",
            "The crew can begin with {}.",
            "Mix",
            "Bake",
        ),
        (
            "planning",
            "The only tasks are Survey, Mark, Dig and Plant. Each task after "
            "Survey depends on completion of the one immediately before it in "
            "that list. Survey, Mark and Dig are finished. Plant has not begun.",
            "The next unfinished task the team can start is {}.",
            "Plant",
            "Dig",
        ),
        (
            "planning",
            "The archive has three tasks. Scan can start immediately. Index can "
            "start only once Scan is complete. Store can start only once Index "
            "is complete. Scan is finished and both other tasks are unstarted.",
            "The archive team can now start {}.",
            "Index",
            "Store",
        ),
        (
            "software",
            "The installer accepts a build if and only if its number is at least 418.",
            "Build 418 is {} by the installer.",
            "accepted",
            "rejected",
        ),
        (
            "software",
            "The test server accepts all builds numbered below 730 and rejects all others.",
            "On the test server, build 730 is {}.",
            "rejected",
            "accepted",
        ),
        (
            "software",
            "The update service accepts builds up to and including number 265. "
            "It rejects higher numbers.",
            "The update service marks build 267 as {}.",
            "rejected",
            "accepted",
        ),
        (
            "software",
            "The emulator rejects builds numbered 582 or lower. Every build "
            "above that cutoff is accepted.",
            "Build 590 is {} by the emulator.",
            "accepted",
            "rejected",
        ),
        (
            "software",
            "A build is accepted by the release gate exactly when its number is greater than 326.",
            "At the release gate, build 326 is {}.",
            "rejected",
            "accepted",
        ),
        (
            "software",
            "The device accepts every build whose number is no higher than "
            "941 and rejects the rest.",
            "The device reports build 939 as {}.",
            "accepted",
            "rejected",
        ),
        (
            "time",
            "A pool pass covers five consecutive days. Day 12 is the first of those five days.",
            "On day 16 the pool pass is {}.",
            "valid",
            "expired",
        ),
        (
            "time",
            "A parking pass runs from day 21 through day 27, including both "
            "endpoints. An extension adds two days immediately after that period.",
            "The parking pass is {} on day 30.",
            "expired",
            "valid",
        ),
        (
            "time",
            "The gallery pass admits its holder from the start of day 8 to the end of day 14.",
            "On day 11 the gallery pass is {}.",
            "valid",
            "expired",
        ),
        (
            "time",
            "The rail pass lasts four consecutive days counting day 35 as "
            "the first day. The holder adds three consecutive days to the end "
            "of the pass.",
            "The status of the rail pass on day 41 is {}.",
            "valid",
            "expired",
        ),
        (
            "time",
            "A festival pass covers three days in a row starting on day 6, "
            "with day 6 included in the count.",
            "By the start of day 9 the festival pass is {}.",
            "expired",
            "valid",
        ),
        (
            "time",
            "Day 43 is the first day covered by a trail pass. Day 51 is the "
            "last day it covers, including the whole of that day.",
            "The trail pass is {} on day 54.",
            "expired",
            "valid",
        ),
    ]
