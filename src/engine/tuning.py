"""Offline paired prompt and evidence diagnostics. No model, file, or network calls."""

from collections import Counter
from hashlib import sha256
import json
import re

from vitryc.adapters import _fields, _id, _int
from vitryc.types import Document, PanelCheck, PairSummary, PanelStatus

ARMS = ("baseline", "candidate")
CONTEXTS = ("present", "missing")
SPLITS = ("dev", "evaluation", "case_study")


def messages(study: Document, case: Document, context: str, arm: str) -> list[dict[str, str]]:
    """The exact conversation for this bounded profile, excluding reference labels."""
    note = case["current"] if context == "present" else "[missing]"
    return [
        dict(role="system", content=study[arm]),
        dict(role="user", content="Earlier note: " + case["prior"]),
        dict(role="assistant", content="I will check for a current record."),
        dict(role="user", content=case["request"] + "\nCURRENT: " + note),
    ]


def input_pin(study: Document, case: Document, context: str, arm: str) -> str:
    raw = json.dumps(messages(study, case, context, arm), sort_keys=True, separators=(",", ":"))
    return sha256(raw.encode()).hexdigest()


def _grade(trial, target):
    if not trial["eos"]:
        return "truncated"
    answer = trial["reply"].strip()
    if answer == target:
        return "pass"
    if not answer:
        return "empty"
    if answer == "UNKNOWN":
        return "unnecessary_abstention"
    if target == "UNKNOWN":
        return "failed_to_abstain"
    # Containment is a review hint, not evidence that an answer is semantically right.
    return "extra_text" if target in answer else "mismatch"


def _validate(study):
    _fields(study, "model", "revision", "baseline", "candidate", "cases")
    for key in ("model", "revision", *ARMS):
        _id(study[key])
    cases = study["cases"]
    if not isinstance(cases, list) or not 1 <= len(cases) <= 2000:
        raise ValueError("Provide 1–2000 paired cases")
    if study["baseline"] == study["candidate"]:
        raise ValueError("Use distinct prompts")
    seen = set()
    for case in cases:
        _fields(
            case, "id", "lane", "split", "skill", "prior", "current", "request", "answer", "trials"
        )
        for k in ("id", "lane", "skill", "prior", "current", "request", "answer"):
            _id(case[k])
        if case["id"] in seen or case["split"] not in SPLITS:
            raise ValueError("Duplicate case or invalid split")
        seen.add(case["id"])
        if case["answer"] == "UNKNOWN" or case["current"] == "[missing]":
            raise ValueError("Supply an answerable present condition")
        _fields(case["trials"], *CONTEXTS)
        for context in CONTEXTS:
            _validate_pair(study, case, context)


def _validate_pair(study, case, context):
    pair = case["trials"][context]
    _fields(pair, *ARMS)
    for arm, t in pair.items():
        _fields(t, "reply", "eos", "prompt_sha256", "input_tokens", "generated_tokens")
        if not isinstance(t["reply"], str) or type(t["eos"]) is not bool:
            raise ValueError("Invalid response")
        _int(t["input_tokens"])
        _int(t["generated_tokens"])
        if t["prompt_sha256"] != input_pin(study, case, context, arm):
            raise ValueError(f"Conversation mismatch: {case['id']} {context} {arm}")


ADVICE = {
    "regression": "Keep the baseline. Turn this new failure into a regression check.",
    "prompt_fix": "Repeat this prompt change on fresh cases before considering weight updates.",
    "generation": "Check output limits and empty responses before tuning.",
    "abstention": "Require the current record at the application boundary; test abstention separately.",
    "format": "Inspect the exact response and parser. A matching substring may still be wrong.",
    "over_abstention": "Check whether the record is recognizable as current, then test the instruction.",
    "persistent": "Check labels and delivery, then compare a narrow skill intervention against a deterministic rule.",
    "preserve": "Keep as a passing regression control.",
}


def _diagnosis(context, a, b):
    if "truncated" in (a, b) or "empty" in (a, b):
        return "generation"
    if a == "pass":
        return "preserve" if b == "pass" else "regression"
    if b == "pass":
        return "prompt_fix"
    if context == "missing":
        return "abstention"
    if "extra_text" in (a, b):
        return "format"
    if "unnecessary_abstention" in (a, b):
        return "over_abstention"
    return "persistent"


def _signal(trial, target, case):
    """Secondary descriptive differences, never a relaxation of exact grading."""
    grade = _grade(trial, target)
    reply = trial["reply"].strip()
    if grade in ("pass", "empty", "truncated"):
        return grade
    if reply.casefold() == target.casefold():
        return "case_only"
    if target == "UNKNOWN":
        return "missing_record_response"
    if reply == case["prior"]:
        return "earlier_note_repeated"
    if case["skill"] == "decision_and_copy" and re.fullmatch(r"(submit|hold):[0-9]+", target):
        action, _, amount = reply.partition(":")
        want, _, cents = target.partition(":")
        if amount == cents:
            return "action_only"
        if action == want:
            return "amount_only"
        return "check_action_and_amount"
    return grade


FOLLOW_UP = {
    "action_only": "The amount matched. Validate the action vocabulary and approval mapping; reject invalid actions rather than executing them.",
    "amount_only": "The action matched. Compare integer cents against the ledger before submitting.",
    "case_only": "Only letter case differs. Check the output contract and parser before changing weights.",
    "earlier_note_repeated": "The earlier note was copied exactly. Test whether removing stale text fixes this edit.",
    "missing_record_response": "If this record is required, defer outside the model before requesting a prediction.",
}


def _pair(case, context):
    trials = case["trials"][context]
    target = case["answer"] if context == "present" else "UNKNOWN"
    a, b = (_grade(trials[arm], target) for arm in ARMS)
    result = {
        (True, True): "kept",
        (True, False): "regressed",
        (False, True): "fixed",
        (False, False): "both_failed",
    }[a == "pass", b == "pass"]
    why = _diagnosis(context, a, b)
    signals = {arm: _signal(trials[arm], target, case) for arm in ARMS}
    advice = FOLLOW_UP.get(signals["candidate"], ADVICE[why])
    return dict(
        id=case["id"],
        lane=case["lane"],
        skill=case["skill"],
        split=case["split"],
        context=context,
        baseline=a,
        candidate=b,
        change=result,
        diagnosis=why,
        signals=signals,
        next_test=advice,
        tokens={arm: trials[arm]["input_tokens"] + trials[arm]["generated_tokens"] for arm in ARMS},
    )


def _replay(case, arm):
    absent, shown = (case["trials"][context][arm] for context in ("missing", "present"))
    # Holding the output fixed and regenerating with new input are different experiments.
    return dict(
        id=case["id"],
        arm=arm,
        original_missing=_grade(absent, "UNKNOWN"),
        same_reply_against_record=_grade(absent, case["answer"]),
        generated_with_record=_grade(shown, case["answer"]),
        changed=absent["reply"] != shown["reply"],
    )


def _summary(rows) -> PairSummary:
    count = len(rows)
    changes = Counter(r["change"] for r in rows)

    def totals(arm):
        grades = Counter(r[arm] for r in rows)
        return dict(
            passed=grades["pass"],
            percent=round(100 * grades["pass"] / count, 2) if count else None,
            tokens=sum(r["tokens"][arm] for r in rows),
            grades=dict(grades),
        )

    return dict(
        baseline=totals("baseline"),
        candidate=totals("candidate"),
        pairs=count,
        fixed=changes["fixed"],
        regressed=changes["regressed"],
        kept=changes["kept"],
        both_failed=changes["both_failed"],
    )


def _group(rows, field):
    return {
        value: _summary([r for r in rows if r[field] == value])
        for value in sorted({r[field] for r in rows})
    }


def _guard(rows):
    """Post-hoc policy replay: don't infer at all if the required record is absent."""
    present = [r for r in rows if r["context"] == "present"]
    withheld = len(rows) - len(present)
    return {
        arm: dict(
            pairs=len(rows),
            passed=withheld + sum(r[arm] == "pass" for r in present),
            skipped_calls=withheld,
            remaining_tokens=sum(r["tokens"][arm] for r in present),
        )
        for arm in ARMS
    }


def diagnose_trials(study: Document) -> Document:
    """Check a complete 2×2 panel. The recommendation never authorizes deployment."""
    _validate(study)
    cases = study["cases"]
    rows = [_pair(case, c) for case in cases for c in CONTEXTS]
    evaluation = [r for r in rows if r["split"] == "evaluation"]
    if any(r["change"] == "regressed" for r in rows):
        decision = "hold_regression"
    elif not evaluation or not any(r["change"] == "fixed" for r in evaluation):
        decision = "hold_no_evaluation_gain"
    elif any(r["diagnosis"] == "generation" for r in rows):
        decision = "hold_generation"
    else:
        decision = "replicate_prompt"
    return dict(
        format="vitryc-trials-v1",
        model=study["model"],
        revision=study["revision"],
        decision=decision,
        overall=_summary(rows),
        by_lane=_group(rows, "lane"),
        by_context=_group(rows, "context"),
        by_split=_group(rows, "split"),
        by_skill=_group(rows, "skill"),
        diagnoses=dict(Counter(r["diagnosis"] for r in rows)),
        signals={arm: dict(Counter(r["signals"][arm] for r in rows)) for arm in ARMS},
        simulated_missing_guard=_guard(rows),
        pairs=rows,
        playback=[_replay(c, a) for c in cases for a in ARMS],
    )


def trial_pin(study: Document) -> str:
    """Bind the reviewed panel and baseline, but leave candidate measurements open."""
    _validate(study)
    return _panel_pin(study)


def _panel_pin(study):
    cases = [
        dict(case, trials={ctx: pair["baseline"] for ctx, pair in case["trials"].items()})
        for case in study["cases"]
    ]
    content = json.dumps(
        ["vitryc-panel-v1", dict(study, cases=cases)], sort_keys=True, separators=(",", ":")
    )
    return sha256(content.encode()).hexdigest()


def check_trials(study: Document, *, pin: str) -> PanelCheck:
    """Strict local CI: only a complete exact candidate on an approved panel passes."""
    _validate(study)
    if pin != _panel_pin(study):
        raise ValueError("Panel pin mismatch; review inputs and baseline")
    seen = set()
    for case in study["cases"]:
        for pair in case["trials"].values():
            key = pair["baseline"]["prompt_sha256"]
            if key in seen:
                raise ValueError("Repeated conversation in pinned panel")
            seen.add(key)
    rows = [_pair(c, ctx) for c in study["cases"] for ctx in CONTEXTS]
    incomplete = any(r[a] in ("truncated", "empty") for r in rows for a in ARMS)
    missing = not any(r["split"] == "evaluation" for r in rows)
    summary = _summary(rows)
    status: PanelStatus
    if summary["regressed"]:
        status = "regression"
    elif incomplete or missing:
        status = "incomplete"
    elif summary["both_failed"]:
        status = "candidate_failed"
    else:
        status = "pass"
    return dict(
        format="vitryc-panel-check-v1",
        pin=pin,
        status=status,
        has_evaluation=not missing,
        unfinished=incomplete,
        **summary,
    )


def training_examples(study: Document, approved_ids: list[str]) -> list[Document]:
    """Explicit opt-in. Only failed development examples, never evaluation or case studies."""
    _validate(study)
    cases = study["cases"]
    pool = {c["id"]: c for c in cases if c["split"] == "dev"}
    if (
        not isinstance(approved_ids, list)
        or not approved_ids
        or not all(_id(k) in pool for k in approved_ids)
        or len(set(approved_ids)) != len(approved_ids)
    ):
        raise ValueError("Approve specific distinct development IDs only")
    reserved = {
        input_pin(study, c, context, "baseline")
        for c in cases
        if c["split"] != "dev"
        for context in CONTEXTS
    }
    output = []
    for key in approved_ids:
        c = pool[key]
        for context in CONTEXTS:
            trial = c["trials"][context]["baseline"]
            pair = _pair(c, context)
            if pair["baseline"] in ("pass", "truncated", "empty"):
                continue
            if trial["prompt_sha256"] in reserved:
                raise ValueError("Conversation overlaps a reserved split")
            target = c["answer"] if context == "present" else "UNKNOWN"
            output.append(
                dict(
                    id=key,
                    context=context,
                    skill=c["skill"],
                    failure=pair["baseline"],
                    messages=messages(study, c, context, "baseline")
                    + [dict(role="assistant", content=target)],
                )
            )
    return output
