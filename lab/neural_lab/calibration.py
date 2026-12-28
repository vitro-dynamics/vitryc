"""A deterministic scorer calibration with known threshold-network wiring, not an LLM eval."""

from random import Random

from lab.studies.localization import localize

SITES = tuple(f"channel-{j}" for j in range(8))
FAMILIES = ("selective", "distributed", "clean", "collateral")


def _panel(weights, control_gain, split):
    def measure(target, orientation, margin):
        # Paired nuisance inputs, scalar ReLU units and a fixed threshold. The scorer
        # receives only labels, never these weights, margins or site assignments.
        def pair(swap):
            answers = []
            for side in (0, 1):
                units = [max(0, (side ^ orientation ^ (s in swap)) * w) for s, w in weights.items()]
                score = margin - (1 if target else control_gain) * sum(units)
                answers.append("A" if score > 0 else "B")
            return answers

        data = dict(native=pair(set()), identity=pair(set()), full=pair(set(SITES)))
        for site in SITES:
            data[site] = pair({site})
            data["except-" + site] = pair(set(SITES) - {site})
        return data

    rows = []
    for j in range(4):
        target = j < 2
        pattern = (["B", "A"] if j % 2 else ["A", "B"]) if target else ["A", "A"]
        rows.append(
            dict(
                id=f"{split}-{j}",
                role="target" if target else "control",
                expected="A",
                pattern=pattern,
                decisions=measure(
                    target, j % 2, 0.44 + 0.02 * j + (0.03 if split == "fresh" else 0)
                ),
            )
        )
    return rows


def challenge():
    rng = Random(102)
    for family in FAMILIES:
        locations = list(SITES) * 2
        rng.shuffle(locations)
        for location in locations:
            hidden = [location]
            if family == "distributed":
                hidden += rng.sample([s for s in SITES if s != location], 2)
            weights = {s: float(s in hidden and family != "clean") / len(hidden) for s in SITES}
            gain = 1 if family == "collateral" else 0
            expected = {location} if family == "selective" else set()
            yield (
                family,
                expected,
                dict(
                    format="vitryc-exchange-v1",
                    model="synthetic",
                    revision="1",
                    contrast="nuisance bit",
                    sites=list(SITES),
                    discovery=_panel(weights, gain, "seed"),
                    replication=_panel(weights, gain, "fresh"),
                ),
            )


def calibrate():
    exact = {family: 0 for family in FAMILIES}
    fixed = abstain = calls = hits = false_calls = positive = 0
    for family, expected, study in challenge():
        findings = localize(study)["sites"]
        selected = {k for k, v in findings.items() if v["status"] == "replicated_exchange"}
        exact[family] += selected == expected
        calls += bool(selected)
        positive += len(expected)
        hits += len(expected & selected)
        false_calls += len(selected - expected)
        fixed += expected == {SITES[0]}
        abstain += not expected
    return dict(
        scope="Synthetic threshold scorer wiring only; not LLM diagnostic accuracy",
        trials=64,
        exact_by_family=exact,
        fixed_guess_exact=fixed,
        abstain_exact=abstain,
        coverage=calls / 64,
        precision=hits / (hits + false_calls) if hits + false_calls else None,
        recall=hits / positive,
        spurious_calls=false_calls,
        passed=hits == 16 and not false_calls and sum(exact.values()) == 64,
    )
