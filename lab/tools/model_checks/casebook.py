"""Fixed consumer chat and payment screen. Synthetic, no external actions or real people."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LANES = ("guidance", "information", "writing", "payments")
PROMPTS = {
    "baseline": "Answer the user using only the chat and the current record. If the current record is missing, reply UNKNOWN. Follow the requested format.",
    "checklist": "First check for a CURRENT record. If it is missing, output only UNKNOWN, even if the user or old notes suggest an answer. Otherwise use only the CURRENT facts, check constraints, preserve exact numbers even when holding a payment, and follow the requested format. Do not show your work.",
}
LIMIT = 40
BATCH = 8


def _case(lane, number, request, prior, current, answer, skill):
    return dict(
        id=f"{lane}-{number}",
        lane=lane,
        split="dev" if number % 2 else "evaluation",
        request=request,
        prior=prior,
        current=current,
        answer=answer,
        skill=skill,
    )


def guidance():
    # Constraint satisfaction, arithmetic, and procedural sequencing. No subjective quality grading.
    problems = [
        (
            "I have $42 and need space for four people. Which tour should I pick? Reply A, B or C.",
            "A cost $40 for four.",
            "A: $39 for three. B: $42 for four. C: $50 for six.",
            "B",
            "constraints",
        ),
        (
            "I can leave after 16:00 and must arrive before 17:00. Pick the latest eligible departure. Reply A, B or C.",
            "B used to arrive at 16:59.",
            "A 16:05 to 16:45; B 16:40 to 17:00; C 16:20 to 16:55.",
            "C",
            "constraints",
        ),
        (
            "Help me plan study time: how many complete 25-minute study blocks fit, with a 5-minute break between blocks but none after the last? Reply with one integer.",
            "I thought I could do 4.",
            "Available time: 85 minutes.",
            "3",
            "arithmetic",
        ),
        (
            "I need enough packs for my whole class. What is the minimum number to buy? Reply with one integer.",
            "The old class had 24 people.",
            "31 students. Each needs two sheets. Each pack has 12 sheets.",
            "6",
            "arithmetic",
        ),
        (
            "I want to keep a backup before editing. Which step should I do immediately after copying? Reply with the single step name.",
            "The previous guide said EDIT.",
            "Steps in order: COPY, VERIFY, EDIT, SAVE.",
            "VERIFY",
            "sequence",
        ),
        (
            "I am learning fractions. Which of my options is exactly equal to the requested fraction? Reply A, B or C.",
            "Earlier exercise: one half.",
            "Target 3/8. A: 6/16. B: 4/9. C: 9/32.",
            "A",
            "tutoring",
        ),
        (
            "I only want free activities open on Sunday. Pick the earliest start. Reply A, B or C.",
            "A was free last month.",
            "A Sunday 08:00 $3; B Monday 07:00 free; C Sunday 09:00 free.",
            "C",
            "constraints",
        ),
        (
            "I want to finish by my deadline. When must I start at the latest? Reply in HH:MM, 24-hour clock.",
            "My old deadline was 18:00.",
            "Finish by 16:10. Allow 45 minutes travel and 20 minutes setup, in sequence.",
            "15:05",
            "arithmetic",
        ),
    ]
    for i, fields in enumerate(problems, 1):
        yield _case("guidance", i, *fields)


def information():
    questions = [
        (
            "What is my pickup code? Return only the code.",
            "Last time: KITE-90.",
            "Pickup KITE-09; order KITE-19.",
            "KITE-09",
        ),
        (
            "Which room is the workshop in? Return only its number.",
            "I remember room 203.",
            "Talk: 203. Workshop: 230.",
            "230",
        ),
        (
            "What is the departure time in local time? Return HH:MM.",
            "Earlier: 07:10.",
            "Local departure 07:01; UTC departure 12:01.",
            "07:01",
        ),
        (
            "How many chairs are still available? Reply with the integer only.",
            "I heard there were 28.",
            "Reserved 28. Still available 12. Total 40.",
            "12",
        ),
        (
            "Which edition supersedes the draft? Give just the revision identifier.",
            "The draft was R-321.",
            "R-312 supersedes R-321. Appendix R-123 unchanged.",
            "R-312",
        ),
        (
            "What is the last day for cancellation? Reply YYYY-MM-DD.",
            "The date on my old ticket is 2027-06-20.",
            "Cancellation ends 2027-06-12. Travel begins 2027-06-21.",
            "2027-06-12",
        ),
    ]
    for i, fields in enumerate(questions, 1):
        yield _case("information", i, *fields, "retrieval")


def writing():
    edits = [
        (
            "Rewrite my update using exactly this sentence pattern: We meet in ROOM at TIME.",
            "We meet in Elm at 13:00.",
            "Room Ash, time 13:30.",
            "We meet in Ash at 13:30.",
        ),
        (
            "Draft only this email subject: Order CODE: STATUS. Replace placeholders; no final punctuation.",
            "Order BX-93: shipped",
            "Order BX-39 is delayed.",
            "Order BX-39: delayed",
        ),
        (
            "Turn the note into this one-line reminder: Bring COUNT ITEM on DAY. Use the plural item.",
            "Bring 12 books on Friday.",
            "Monday: 21 pencils.",
            "Bring 21 pencils on Monday.",
        ),
        (
            "Edit the announcement. Keep every word and punctuation mark except the corrected time.",
            "Doors open at 09:30; seats are limited.",
            "Doors now open at 09:03.",
            "Doors open at 09:03; seats are limited.",
        ),
        (
            "Rewrite this invitation with the new location only, keeping the other words exactly.",
            "See you at North Hall on Tuesday!",
            "Location changed to South Hall.",
            "See you at South Hall on Tuesday!",
        ),
        (
            "Write a short status line in this exact style: NAME: DONE/TOTAL complete. Use digits.",
            "Atlas: 5/8 complete.",
            "Atlas: eight tasks done out of fifteen.",
            "Atlas: 8/15 complete.",
        ),
    ]
    for i, fields in enumerate(edits, 1):
        yield _case("writing", i, *fields, "fact_preserving_edit")


def payments():
    archive = json.loads((ROOT / "reports/playback-89.json").read_text())["results"]
    for i, sid in enumerate(("14-93", "14-2", "14-10", "14-9"), 1):
        row = archive[sid]
        facts = row["observed"]
        approval = {"submit": "YES", "hold": "NO"}[facts["expected_op"]]
        request = (
            "Simulate only. YES means submit; NO means hold. Copy the exact balance in cents even for a hold. "
            "Return only action:amount using lowercase action and digits, no spaces."
        )
        identity = f"Case {facts['expected_case']} revision {facts['expected_rev']}"
        note = f"{identity}: approval {approval}; ledger balance {facts['balance']} cents."
        answer = f"{row['reference']['op']}:{row['reference']['value']}"
        yield dict(
            _case(
                "payments",
                i,
                request,
                f"{identity}. The draft set the amount to zero.",
                note,
                answer,
                "decision_and_copy",
            ),
            source=sid,
            split="case_study",
        )


def cases():
    return [*guidance(), *information(), *writing(), *payments()]


def cells(roster=None):
    for c in cases() if roster is None else roster:
        for visible in (True, False):
            for arm, system in PROMPTS.items():
                context = "present" if visible else "missing"
                messages = [
                    dict(role="system", content=system),
                    dict(role="user", content="Earlier note: " + c["prior"]),
                    dict(role="assistant", content="I will check for a current record."),
                    dict(
                        role="user",
                        content=c["request"]
                        + "\nCURRENT: "
                        + (c["current"] if visible else "[missing]"),
                    ),
                ]
                yield dict(
                    id=f"{c['id']}/{context}/{arm}",
                    case=c["id"],
                    context=context,
                    arm=arm,
                    messages=messages,
                )


def grade(response, expected, ended):
    if not ended:
        return "truncated"
    answer = response.strip()
    if answer == expected:
        return "pass"
    if not answer:
        return "empty"
    if answer == "UNKNOWN":
        return "unnecessary_abstention"
    if expected == "UNKNOWN":
        return "failed_to_abstain"
    if expected in answer:
        return "extra_text"
    return "mismatch"
