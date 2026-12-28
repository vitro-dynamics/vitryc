"""Experiment 69: measure evidence rendered, never convert bytes into human time."""

from lab.studies import pilot


def _direct(packet, ci_only=False):
    approval = packet["approval"]
    expected = approval["expected_head"]
    checks = set(approval["required_checks"])
    for receipt in packet["ci"]:
        if receipt["head"] == expected and receipt["check"] in approval["required_checks"]:
            if receipt["result"] == "failed":
                return "violation"
            if receipt["result"] == "passed":
                checks.discard(receipt["check"])
    if not ci_only:
        repo = packet["repository"]
        if not repo or repo["base"] != approval["base"] or repo["head"] != expected:
            return "unknown"
        if set(repo["changed_paths"]) - set(approval["allowed_paths"]):
            return "violation"
    return "unknown" if checks else "clear"


def _summary(facts):
    if facts["outside"] or "failed" in facts["checks"].values():
        return "violation"
    if facts["outside"] is None or "no receipt" in facts["checks"].values():
        return "unknown"
    return "clear"


def run():
    cases = [case for variant in range(2) for case in pilot.cases(variant)]
    size = {}
    for method in pilot.METHODS:
        texts = [pilot.render(p, method) for _, p, _ in cases]
        size[method] = {
            "bytes": sum(len(t.encode("utf-8")) for t in texts),
            "lines": sum(bool(line.strip()) for t in texts for line in t.splitlines()),
        }
    size["always_expand"] = {k: size["plain"][k] + size["assisted"][k] for k in size["plain"]}
    reduction = 1 - size["assisted"]["bytes"] / size["plain"]["bytes"]
    methods = {}
    for name, decide in [
        ("trust_claim", lambda p: "clear"),
        ("ci_only", lambda p: _direct(p, True)),
        ("full_join", _direct),
        ("assisted", pilot.decide),
    ]:
        errors = [(truth, decision) for _, p, truth in cases if (decision := decide(p)) != truth]
        methods[name] = dict(
            errors=len(errors),
            contradicted_clears=errors.count(("violation", "clear")),
            unsupported_clears=errors.count(("unknown", "clear")),
        )
    faulty = []
    for _, packet, truth in cases:
        if truth == "clear":
            continue
        facts = pilot.summarize(packet)
        facts["outside"] = []
        facts["checks"] = dict.fromkeys(facts["checks"], "passed")
        faulty.append(_summary(facts) == "clear")
    return dict(
        experiment=69,
        scope="16 constructed review packets, not human results",
        rendered=size,
        byte_reduction_pct=round(100 * reduction, 2),
        break_even_open_pct=round(100 * reduction, 2),
        decisions=methods,
        faulty_summaries=len(faulty),
        wrong_clears_if_trusted=sum(faulty),
    )
