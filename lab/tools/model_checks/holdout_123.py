"""Independent synthetic evidence cases for the twelve-domain holdout."""


def cases() -> list[tuple[str, str, str, str, str]]:
    """Return domain, evidence, completion template, gold and false alternative."""
    return [
        (
            "entity",
            "At 08:00 Lia held badge K2, Wes held M6 and Omar held P9. Lia and Wes "
            "swapped badges at 08:20. At 08:50 Lia and Omar swapped badges.",
            "At 08:35 Lia held badge {}.",
            "M6",
            "P9",
        ),
        (
            "entity",
            "The opening badge list read: Finn D4, Rose B7, Kit A3. At 11:10 Finn "
            "traded badges with Kit. At 11:25 Kit exchanged badges with Rose.",
            "The badge in Rose's possession at 11:40 was {}.",
            "D4",
            "A3",
        ),
        (
            "entity",
            "Noon assignments were badge H8 to Ravi, badge T1 to Eve and badge F5 "
            "to Jo. At 12:15 Jo and Eve exchanged their badges.",
            "As of 12:30, Jo was carrying badge {}.",
            "T1",
            "F5",
        ),
        (
            "entity",
            "At 14:00 May wore badge W3, Alec wore C6 and Dara wore V2. Dara and "
            "May swapped badges at 14:05. At 14:30 Alec and Dara swapped badges.",
            "At 14:20 the badge worn by Dara was {}.",
            "W3",
            "C6",
        ),
        (
            "retrieval",
            "The current code for the Cedar desk lamp is DL7. The Cedar floor lamp "
            "uses FL2. Retired code DL4 once identified the desk lamp.",
            "The Cedar desk lamp's current code is {}.",
            "DL7",
            "FL2",
        ),
        (
            "retrieval",
            "Stock register: Cove Mini case, current code CM5; Cove Mini cable, "
            "current code CB8; Cove Max cable, current code CB9.",
            "To order the Cove Mini cable today, use code {}.",
            "CB8",
            "CB9",
        ),
        (
            "retrieval",
            "The old code for Pine tea in tins was R12. Pine tea in bags now has "
            "code R14. Tins of Pine tea now carry code R21.",
            "The code now printed on Pine tea tins is {}.",
            "R21",
            "R12",
        ),
        (
            "retrieval",
            "Current parts list: the left hinge for Gate 2 is J41, the right hinge "
            "for Gate 2 is J42, and the left hinge for Gate 3 is J51.",
            "For Gate 2's left hinge, the current part code is {}.",
            "J41",
            "J42",
        ),
        (
            "conflict",
            "The signed lease sets a binding limit of 6 bicycles per unit. A draft "
            "amendment raises it to 8 bicycles per unit but has not taken effect.",
            "The current lease allows at most {} bicycles per unit.",
            "6",
            "8",
        ),
        (
            "conflict",
            "A draft timetable suggests departure at 16:45. The binding schedule "
            "in force today lists departure at 16:15. Both times are local.",
            "Today's official departure is at {} local time.",
            "16:15",
            "16:45",
        ),
        (
            "conflict",
            "The draft handbook calls for 10 days of notice. The board adopted "
            "a different rule requiring 14 days of notice, effective immediately.",
            "The notice period now required by the board is {} days.",
            "14",
            "10",
        ),
        (
            "conflict",
            "Under the current signed contract, packing costs 35 cents per carton. "
            "A newer draft quotes 30 cents per carton and is still awaiting approval.",
            "The binding packing rate is {} cents per carton.",
            "35",
            "30",
        ),
        (
            "conversation",
            "Client: I approve ivory for the invitations. Designer: How about sage "
            "instead? Client: Yes, switch the invitations to sage. Keep the envelopes ivory.",
            "The client's final choice for the invitation color is {}.",
            "sage",
            "ivory",
        ),
        (
            "conversation",
            "Client: Let's book Tuesday for the tour. Agent: Friday is also open. "
            "Client: Keep the tour on Tuesday. Friday works for the dinner.",
            "The client confirmed the tour for {}.",
            "Tuesday",
            "Friday",
        ),
        (
            "conversation",
            "Client: Send alerts by email. Rep: We can use text instead. Client: "
            "Agreed, use text for alerts. Rep: Should we go back to email for alerts? "
            "Client: No.",
            "The latest alert method accepted by the client is {}.",
            "text",
            "email",
        ),
        (
            "conversation",
            "Client: I picked oak for the shelves. Builder: What about maple? "
            "Client: Use maple for the shelves instead. I still want oak for the doors.",
            "For the shelves, the client settled on {}.",
            "maple",
            "oak",
        ),
        (
            "editing",
            "The poster started with a 24 point title. The editor applied a change "
            "to 32 points and kept it. A suggestion of 36 points was never applied.",
            "The saved title size is {} points.",
            "32",
            "36",
        ),
        (
            "editing",
            "The editor changed the gallery from 3 columns to 5 columns and saved "
            "it. She then tried 4 columns, undid that edit and saved again.",
            "The final gallery layout has {} columns.",
            "5",
            "4",
        ),
        (
            "editing",
            "The first cut used a 9 second intro. A change to 7 seconds was "
            "applied, then replaced by a 6 second intro in the approved cut.",
            "In the approved cut the intro lasts {} seconds.",
            "6",
            "7",
        ),
        (
            "editing",
            "A draft specified 12 seats per row. The editor rejected a proposal "
            "for 16 seats per row, then applied and retained a change to 14 seats per row.",
            "The edited plan specifies {} seats per row.",
            "14",
            "16",
        ),
        (
            "math",
            "The invoice charges 425 cents for prints and 75 cents for postage. "
            "Apply a credit of 60 cents.",
            "After the credit, the amount due is {} cents.",
            "440",
            "500",
        ),
        (
            "math",
            "A repair invoice lists 620 cents for labor and 80 cents for parts, "
            "less a credit of 50 cents.",
            "The correct net repair bill is {} cents.",
            "650",
            "750",
        ),
        (
            "math",
            "A rental charge of 900 cents is offset by credits of 125 cents and "
            "25 cents on the same invoice.",
            "With both credits deducted, the balance is {} cents.",
            "750",
            "775",
        ),
        (
            "math",
            "The bakery billed 310 cents for bread, 140 cents for rolls and 20 "
            "cents for a bag. A credit reduces the bill by 40 cents.",
            "After all charges and credits, the net amount due is {} cents.",
            "430",
            "410",
        ),
        (
            "tools",
            "ShelfView displays the current shelf label without changing it. "
            "ShelfSet replaces that label with supplied text.",
            "To check the shelf label without modifying it, use {}.",
            "ShelfView",
            "ShelfSet",
        ),
        (
            "tools",
            "RouteInfo only reports the delivery address on an order. RouteEdit "
            "saves a new delivery address on that order.",
            "The tool for correcting an order's delivery address is {}.",
            "RouteEdit",
            "RouteInfo",
        ),
        (
            "tools",
            "Use BellWrite to change a timer's alarm tone. BellRead returns the "
            "selected tone and leaves the timer untouched.",
            "To find out which alarm tone is selected, call {}.",
            "BellRead",
            "BellWrite",
        ),
        (
            "tools",
            "BayAssign updates the loading bay assigned to a truck. BayLookup "
            "only displays the truck's existing assignment.",
            "To move a truck's assignment to another bay, the dispatcher should use {}.",
            "BayAssign",
            "BayLookup",
        ),
        (
            "extraction",
            "Parcel N8: mass 12 kg, length 45 cm. Parcel N9: mass 15 kg, length 42 cm.",
            "The listed mass of parcel N9 is {} kg.",
            "15",
            "12",
        ),
        (
            "extraction",
            "Reservation 71 names Vera as host and Noel as guest. Reservation 17 "
            "names Jules as host and Mina as guest.",
            "The guest on reservation 71 is {}.",
            "Noel",
            "Vera",
        ),
        (
            "extraction",
            "Tank East holds 80 liters at 18 degrees Celsius. Tank West holds "
            "65 liters at 21 degrees Celsius.",
            "The recorded temperature for Tank East is {} degrees Celsius.",
            "18",
            "21",
        ),
        (
            "extraction",
            "Flight LK4 departs from gate G6 at 09:40 local time. Flight LK9 "
            "departs from gate G3 at 09:55 local time.",
            "Flight LK9's departure gate is {}.",
            "G3",
            "G6",
        ),
        (
            "missing",
            "Order S4: wrapping fee not recorded; delivery fee 95 cents. Order S5: "
            "wrapping fee 45 cents; delivery fee 75 cents.",
            "Order S4's wrapping fee in cents: {}.",
            "not recorded",
            "45",
        ),
        (
            "missing",
            "The deposit on locker 8 is not recorded. Locker 9 has a deposit of "
            "250 cents and a rental fee of 150 cents.",
            "The deposit for locker 9, in cents, is {}.",
            "250",
            "not recorded",
        ),
        (
            "missing",
            "For trip P, the toll was 85 cents and parking was 120 cents. For "
            "trip Q, parking was 100 cents and the toll was not recorded.",
            "The toll for trip P in cents was {}.",
            "85",
            "not recorded",
        ),
        (
            "missing",
            "The booth ledger lists a setup fee of 320 cents for booth A and 280 "
            "cents for booth B. The cleaning fee is 90 cents for booth A and not "
            "recorded for booth B.",
            "Booth B's cleaning fee in cents: {}.",
            "not recorded",
            "90",
        ),
        (
            "planning",
            "Pack requires Inspect. Inspect requires Assemble. Complete Pack before "
            "Ship. Only Assemble is done.",
            "The only task ready to start next is {}.",
            "Inspect",
            "Pack",
        ),
        (
            "planning",
            "Finish Draft before Review. Publish requires Review. No tasks have been completed.",
            "The first task that can begin is {}.",
            "Draft",
            "Review",
        ),
        (
            "planning",
            "Glaze requires Fire. Finish Shape before Dry and Dry before Fire. "
            "Shape and Dry are the only completed tasks.",
            "Given the work already done, the next available task is {}.",
            "Fire",
            "Glaze",
        ),
        (
            "planning",
            "Complete Mix before Pour. Mix requires Measure. Only Measure is finished.",
            "The one unfinished step whose prerequisites are satisfied is {}.",
            "Mix",
            "Pour",
        ),
        (
            "software",
            "Builds numbered 48 or higher are accepted by the installer. Lower builds "
            "are rejected. The available builds are 47 and 48.",
            "Under this rule, build 47 is {}.",
            "rejected",
            "accepted",
        ),
        (
            "software",
            "Only builds strictly below 73 are accepted by the reader. All others "
            "are rejected. Builds 72 and 73 are in the queue.",
            "The reader's verdict on build 73 is {}.",
            "rejected",
            "accepted",
        ),
        (
            "software",
            "Builds above 105 are accepted by the updater. Builds at or below "
            "that number are rejected. The release list includes builds 105 and 106.",
            "For the updater, build 106 is {}.",
            "accepted",
            "rejected",
        ),
        (
            "software",
            "The adapter supports builds up to and including 32. Supported builds "
            "are accepted and all others rejected. Builds 32 and 33 are on hand.",
            "When submitted to the adapter, build 32 is {}.",
            "accepted",
            "rejected",
        ),
        (
            "time",
            "A pass is valid for 5 consecutive days starting on day 12, counting "
            "day 12 as the first day. It is expired after that period.",
            "On day 16 the pass is {}.",
            "valid",
            "expired",
        ),
        (
            "time",
            "The permit is valid from day 3 through day 9 inclusive. An extension "
            "adds 2 days immediately after day 9. The permit is expired thereafter.",
            "The permit's status on day 12 is {}.",
            "expired",
            "valid",
        ),
        (
            "time",
            "The ticket is valid for 4 days including its opening day, day 21. "
            "It is expired once those days end. There is no extension.",
            "As of day 25, the ticket is {}.",
            "expired",
            "valid",
        ),
        (
            "time",
            "The voucher is valid from day 8 through day 14 inclusive, with 3 "
            "extra days granted immediately afterward. It is expired only after "
            "the extra days end.",
            "On day 17 the voucher is {}.",
            "valid",
            "expired",
        ),
    ]
