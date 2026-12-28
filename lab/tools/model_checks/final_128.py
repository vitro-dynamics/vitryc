"""Independent English cases for the final evaluation."""


def cases() -> list[tuple[str, str, str, str, str]]:
    return [
        (
            "entity",
            "At 08:00, Nora has badge K4, Luis has M7, and Tess has P2. "
            "Nora and Luis swap badges at 08:20. Luis and Tess swap at 08:50.",
            "At 08:35, Luis is wearing badge {}.",
            "K4",
            "P2",
        ),
        (
            "entity",
            "The 09:00 badge assignments are Amir: B6, June: C3, and Ruth: F8. "
            "At 09:15, June trades badges with Ruth. At 10:05, Amir trades badges with June.",
            "The code on Amir's badge at 10:10 is {}.",
            "F8",
            "C3",
        ),
        (
            "entity",
            "At 11:00, Ivy wears badge D5, Ben wears H9, and Kay wears N1. "
            "Ben and Kay exchange badges at 11:25. Ivy and Ben exchange badges at 11:40.",
            "As of 11:30, Ivy holds badge {}.",
            "D5",
            "N1",
        ),
        (
            "entity",
            "At 12:00, Omar has badge R2, Mei has S8, and Val has T6. "
            "Omar swaps badges with Val at 12:10 and with Mei at 12:45.",
            "At 13:00, the badge in Mei's possession is {}.",
            "T6",
            "R2",
        ),
        (
            "entity",
            "At 14:00, Ada starts with badge A7, Finn with G2, and Jo with L5. "
            "Ada and Jo trade badges at 14:12. Finn and Ada trade at 14:36. "
            "Jo and Finn trade at 14:55.",
            "At 14:40, Finn is wearing badge {}.",
            "L5",
            "A7",
        ),
        (
            "entity",
            "At 16:00, the badges are W3 for Leo, X6 for Kim, and Z4 for Pia. "
            "Kim exchanges badges with Leo at 16:30. Pia exchanges badges with Kim at 17:10.",
            "The code on Leo's badge at 17:20 is {}.",
            "X6",
            "W3",
        ),
        (
            "missing",
            "The cents fields on 3 receipts read as follows: receipt 1: 28; receipt 2: missing; receipt 3: 64.",
            "For receipt 2, the cents value is {}.",
            "not recorded",
            "28",
        ),
        (
            "missing",
            "In the toll log, entry A lists 75 cents, entry B lists 50 cents, and entry C has a missing cents field.",
            "The toll in cents for entry B is {}.",
            "50",
            "75",
        ),
        (
            "missing",
            "The refund sheet has a column labeled cents. Row 7 is missing its value, row 8 shows 32, and row 9 shows 19.",
            "In row 9, the value in the cents column is {}.",
            "19",
            "not recorded",
        ),
        (
            "missing",
            "On the postage forms, the cents field contains 86 on form D and 42 on form F. "
            "The cents value is missing on form E.",
            "The cents amount for form E is {}.",
            "not recorded",
            "42",
        ),
        (
            "missing",
            "The fare ledger gives the following amounts in cents: trip 12: missing; trip 13: 95; trip 14: 80.",
            "For trip 12, the fare in cents is {}.",
            "not recorded",
            "95",
        ),
        (
            "missing",
            "Each donation slip has a cents field. Slip K shows 37, slip L has a missing value, and slip M shows 73.",
            "On slip K, the cents field is {}.",
            "37",
            "73",
        ),
        (
            "planning",
            "The print shop must finish Layout before Proof and Proof before Print. "
            "Only Layout is complete.",
            "The only task ready to start is {}.",
            "Proof",
            "Print",
        ),
        (
            "planning",
            "The garden crew must finish Dig before starting Plant and finish Plant before starting Water. "
            "No tasks are complete.",
            "The only task the crew can start now is {}.",
            "Dig",
            "Plant",
        ),
        (
            "planning",
            "The warehouse tasks must be done in order: Pick, Pack, Label, Ship. "
            "Pick and Pack are complete, and the other tasks have not started.",
            "The next task the warehouse team can begin is {}.",
            "Label",
            "Ship",
        ),
        (
            "planning",
            "The workshop schedule starts with Cut. Sand must wait for Cut to finish, "
            "and Stain must wait for Sand to finish. Cut and Sand are done. Stain has not begun.",
            "The only task ready to start is {}.",
            "Stain",
            "Sand",
        ),
        (
            "planning",
            "The audio team must complete Record before Edit, Edit before Mix, and Mix before Export. "
            "None of the tasks are complete.",
            "The task that can begin now is {}.",
            "Record",
            "Edit",
        ),
        (
            "planning",
            "The laundry tasks follow a fixed sequence: Wash, Dry, Fold, Store. "
            "Wash is the only completed task.",
            "The next task in line is {}.",
            "Dry",
            "Fold",
        ),
        (
            "software",
            "The installer accepts builds numbered 420 or higher and rejects lower numbers.",
            "Build 420 is {} by the installer.",
            "accepted",
            "rejected",
        ),
        (
            "software",
            "The test server accepts builds below 135 and rejects builds numbered 135 or higher.",
            "On the test server, build 135 is {}.",
            "rejected",
            "accepted",
        ),
        (
            "software",
            "The update service accepts all build numbers above 800 and rejects the rest.",
            "The update service marks build 803 as {}.",
            "accepted",
            "rejected",
        ),
        (
            "software",
            "The archive accepts builds up to and including build 267. It rejects higher numbers.",
            "Build 270 is {} by the archive.",
            "rejected",
            "accepted",
        ),
        (
            "software",
            "For the preview channel, a build number must be greater than 54 to qualify. "
            "There are no other requirements.",
            "On the preview channel, build 54 is {}.",
            "rejected",
            "accepted",
        ),
        (
            "software",
            "The device accepts builds numbered 912 or lower and rejects higher numbers.",
            "The device reports build 911 as {}.",
            "accepted",
            "rejected",
        ),
        (
            "time",
            "A museum pass covers day 6 through day 10, including both days.",
            "On day 10, the museum pass is {}.",
            "valid",
            "expired",
        ),
        (
            "time",
            "A bus pass lasts for 4 consecutive days. Day 12 counts as the first day of use.",
            "The status of the bus pass on day 16 is {}.",
            "expired",
            "valid",
        ),
        (
            "time",
            "A pool pass runs from day 3 through the end of day 7. An extension adds 2 more days of coverage.",
            "The pool pass is {} on day 9.",
            "valid",
            "expired",
        ),
        (
            "time",
            "A parking pass covers 5 consecutive days starting on day 20, with day 20 included. "
            "The owner extends it by 1 day.",
            "On day 26, the parking pass is {}.",
            "expired",
            "valid",
        ),
        (
            "time",
            "A festival pass covers 3 days in a row, counting day 14 as the first covered day.",
            "On day 15, the festival pass is {}.",
            "valid",
            "expired",
        ),
        (
            "time",
            "A trail pass starts on day 23 and lasts through the end of day 28. There is no extension.",
            "The trail pass is {} on day 30.",
            "expired",
            "valid",
        ),
    ]
