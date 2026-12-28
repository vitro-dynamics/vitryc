"""Sizes and error rates behind docs/pilot.md. Standard library only; the seed is fixed.

python -m lab.pilot sizes
"""

from __future__ import annotations

from math import comb, exp, isfinite, log, pi, sqrt
from random import Random
from statistics import fmean, median, stdev
from typing import Iterable, NamedTuple

CONFIDENCE = 0.95
WORTHWHILE = 0.25  # The smallest typical time saving worth paying for, agreed beforehand.
TOTAL_HOURS = 0.15  # Total staff time must fall too: fast answers can't hide costly failures.
FEWER_ANSWERS = 0.05  # Most defensible answers Vitryc may give up against a rival.
UNRESOLVED = 0.10
TIME_LIMIT = 1800  # Seconds.


class Size(NamedTuple):
    """Confirmed violations and clean cases (each), and errors allowed in each."""

    confirmed: int
    allowed: int
    unchecked: int
    timed: int
    withheld: int


SIZES = {
    "small": Size(30, 0, 30, 30, 15),
    "minimum": Size(59, 0, 60, 45, 21),
    "recommended": Size(93, 1, 60, 60, 30),
    "strong": Size(181, 4, 300, 90, 45),
}


def at_most(k: int, n: int, p: float) -> float:
    return sum(comb(n, i) * p**i * (1 - p) ** (n - i) for i in range(k + 1))


def ceiling(k: int, n: int, alpha: float = 1 - CONFIDENCE) -> float:
    """Exact one-sided upper limit: the worst true rate still consistent with k of n."""
    if n < 1 or k >= n:
        return 1.0
    low, high = 0.0, 1.0
    for _ in range(60):
        middle = (low + high) / 2
        low, high = (middle, high) if at_most(k, n, middle) > alpha else (low, middle)
    return high


def sign_test(wins: int, losses: int) -> float:
    """One-sided exact paired test. Cases where both methods agree carry no information."""
    n = wins + losses
    return sum(comb(n, i) for i in range(wins, n + 1)) / 2**n if n else 1.0


def _t_tail(t: float, df: int) -> float:
    """P(T > t) for t >= 0, by Simpson's rule after t = sqrt(df) * tan(x)."""
    from math import atan, cos, gamma

    scale = gamma((df + 1) / 2) / (sqrt(pi) * gamma(df / 2))
    start, steps = atan(t / sqrt(df)), 400
    width = (pi / 2 - start) / steps
    weights = (1 if i in (0, steps) else 4 if i % 2 else 2 for i in range(steps + 1))
    return (
        scale
        * width
        / 3
        * sum(w * cos(start + i * width) ** (df - 1) for i, w in enumerate(weights))
    )


def t_limit(df: int, alpha: float = 1 - CONFIDENCE) -> float:
    low, high = 0.0, 1000.0
    for _ in range(60):
        middle = (low + high) / 2
        low, high = (middle, high) if _t_tail(middle, df) > alpha else (low, middle)
    return high


def saving(blocks: list[float], critical: float | None = None) -> dict[str, float] | None:
    """Time saved, from each block's mean log(Vitryc time / rival time).

    Inside a block every reviewer uses every method once, so a slow reviewer cancels out.
    The limits are each one-sided 95%.
    """
    if len(blocks) < 5:
        return None
    middle, spread = fmean(blocks), stdev(blocks) / sqrt(len(blocks))
    margin = (critical or t_limit(len(blocks) - 1)) * spread
    return {
        "estimate": 1 - exp(middle),
        "at_least": 1 - exp(middle + margin),
        "at_most": 1 - exp(middle - margin),
    }


def passes(result: dict[str, float] | None) -> bool:
    return bool(result and result["estimate"] >= WORTHWHILE and result["at_least"] > 0)


def ruled_out(result: dict[str, float] | None) -> bool:
    return bool(result and result["at_most"] < WORTHWHILE)


def timing(
    cases: int,
    true_saving: float,
    *,
    spread: float = 0.6,
    failures: float = 0.05,
    rival_failures: float = 0.05,
    runs: int = 4000,
    seed: int = 1,
) -> dict[str, float]:
    """How often Vitryc beats both rivals, stops at halfway, or has a 25% saving ruled out.

    `true_saving` is before failures; `spread` is the noise in one review on a log scale.
    Both rivals are compared with the same Vitryc reviews, as in the real test.
    """
    rng, count = Random(seed), cases // 3
    critical, limit = t_limit(count - 1), TIME_LIMIT / 60
    passed = stopped = dropped = 0
    chance = (failures, rival_failures, rival_failures)
    for _ in range(runs):
        minutes: list[list[float]] = [[], [], []]
        for _ in range(count * 3):
            case = rng.gauss(log(8), 0.6)
            for arm in range(3):
                typical = case + (log(1 - true_saving) if arm == 0 else 0)
                spent = min(limit, exp(typical + rng.gauss(0, spread)))
                minutes[arm].append(limit if rng.random() < chance[arm] else spent)
        ours = minutes[0]
        early = ruled = False
        good = True
        for theirs in minutes[1:]:
            gaps = [log(a / b) for a, b in zip(ours, theirs)]
            blocks = [fmean(gaps[i : i + 3]) for i in range(0, len(gaps), 3)]
            result = saving(blocks, critical)
            early |= fmean(blocks[: count // 2]) >= 0
            ruled |= ruled_out(result)
            fewer = sum(t < limit for t in theirs) - sum(t < limit for t in ours)
            good &= passes(result) and total_saved(ours, theirs) >= TOTAL_HOURS
            good &= fewer <= FEWER_ANSWERS * len(ours)
        stopped += early
        passed += good and not early
        dropped += ruled and not early
    return dict(passed=passed / runs, stopped=stopped / runs, ruled_out=dropped / runs)


def total_saved(ours: list[float], theirs: list[float]) -> float:
    return 1 - sum(ours) / sum(theirs)


def old_rule(cases: int, true_saving: float, *, spread: float = 0.6, disagree: float = 0.05,
             runs: int = 4000, seed: int = 1) -> dict[str, float]:  # fmt: skip
    """The 30-case kit: no accuracy loss, and 25% lower median time OR more cases right.

    Its other vetoes (any missed violation, for one) would lower this further.
    """
    rng = Random(seed)
    time_only = either = 0
    for _ in range(runs):
        ours, theirs, net = [], [], 0
        for _ in range(cases):
            case = rng.gauss(0, 0.6)
            ours.append(exp(case + log(1 - true_saving) + rng.gauss(0, spread)))
            theirs.append(exp(case + rng.gauss(0, spread)))
            if rng.random() < disagree:
                net += rng.choice((1, -1))
        fast = median(ours) <= 0.75 * median(theirs)
        time_only += fast
        either += net > 0 or (fast and net == 0)
    return dict(time_only=time_only / runs, either=either / runs)


def safety(violations: int, allowed: int, miss_rate: float, wrong_labels: float = 0.0) -> float:
    """Chance of passing. A wrong label makes a correct answer look like a miss."""
    seen = 1 - (1 - miss_rate) * (1 - wrong_labels)
    return at_most(allowed, violations, seen)


def allowed(n: int, target: float = 0.05) -> int:
    """Most errors that still keep the ceiling at or below the target; -1 if none do."""
    k = -1
    while k + 1 < n and ceiling(k + 1, n) <= target:
        k += 1
    return k


def unknowns(cases: int, rival_wrong: float, ours_wrong: float, *, runs: int = 4000,
             seed: int = 1) -> float:  # fmt: skip
    """Chance the paired test shows Vitryc gives fewer unsupported answers."""
    rng, hits = Random(seed), 0
    for _ in range(runs):
        wins = losses = 0
        for _ in range(cases):
            rival, ours = rng.random() < rival_wrong, rng.random() < ours_wrong
            wins += rival and not ours
            losses += ours and not rival
        hits += sign_test(wins, losses) <= 0.05
    return hits / runs


def volume_ceiling(groups: Iterable[tuple[float, int, int]]) -> float:
    """Worst error rate at normal volume from (share of volume, errors, sampled) per group.

    Each group's limit uses an equal slice of the 5% error budget, so the sum holds jointly.
    """
    rows = list(groups)
    total = sum(share * ceiling(k, n, (1 - CONFIDENCE) / len(rows)) for share, k, n in rows)
    if not isfinite(total):
        raise ValueError("Invalid group")
    return min(1.0, total)


def report() -> str:
    pct = lambda value: f"{100 * value:.1f}%"  # noqa: E731
    out = ["Errors in n cases: worst true rate still consistent (one-sided 95%)", ""]
    out.append("| n | 0 errors | 1 error | 2 errors | most allowed for 'under 5%' |")
    out.append("|---:|---:|---:|---:|---:|")
    for n in (8, 30, 59, 93, 181):
        most = allowed(n)
        out.append(
            f"| {n} | {pct(ceiling(0, n))} | {pct(ceiling(1, n))} | {pct(ceiling(2, n))} | "
            f"{most if most >= 0 else 'cannot'} |"
        )
    out += ["", "Chance of passing 'under 5% missed', by true miss rate and label quality", ""]
    out.append(
        "| violations, misses allowed | true 0.5% | 1% | 2% | 5% | 10% | perfect tool, 1% wrong labels | 2% wrong |"
    )
    out.append("|---|---:|---:|---:|---:|---:|---:|---:|")
    for n in (59, 93, 181):
        k = allowed(n)
        rates = [safety(n, k, p) for p in (0.005, 0.01, 0.02, 0.05, 0.1)]
        rates += [safety(n, k, 0, wrong) for wrong in (0.01, 0.02)]
        out.append(f"| {n}, {k} | " + " | ".join(f"{100 * r:.0f}%" for r in rates) + " |")
    out += ["", "Old 30-case rule, before its other vetoes: chance it passes", ""]
    out.append("| true time saved | time test alone | full either-or rule |")
    out.append("|---:|---:|---:|")
    for true in (0, 0.25, 0.4):
        row = old_rule(30, true)
        out.append(f"| {true:.0%} | {row['time_only']:.0%} | {row['either']:.0%} |")
    out += [
        "",
        "New timed stage against both rivals: pass / stop at half / finish and rule out 25%",
        "",
    ]
    trues = (0, 0.25, 0.35, 0.4, 0.5)
    out.append(
        "| timed cases, review noise, Vitryc failures | "
        + " | ".join(f"saves {s:.0%}" for s in trues)
        + " |"
    )
    out.append("|---|" + "---:|" * len(trues))
    for cases in (30, 45, 60, 90):
        for spread, failures in ((0.6, 0.05), (0.8, 0.05), (0.6, 0.1)):
            cells = []
            for true in trues:
                r = timing(cases, true, spread=spread, failures=failures, runs=2000)
                cells.append(f"{r['passed']:.0%} / {r['stopped']:.0%} / {r['ruled_out']:.0%}")
            out.append(f"| {cases}, {spread}, {failures:.0%} | " + " | ".join(cells) + " |")
    out += ["", "Withheld-record cases: chance of showing fewer unsupported answers", ""]
    out.append("| cases | 20% vs 5% wrong | 30% vs 5% | 40% vs 5% | both 30% |")
    out.append("|---:|---:|---:|---:|---:|")
    for n in (15, 21, 30, 45):
        cells = [unknowns(n, a, b) for a, b in ((0.2, 0.05), (0.3, 0.05), (0.4, 0.05), (0.3, 0.3))]
        out.append(f"| {n} | " + " | ".join(f"{c:.0%}" for c in cells) + " |")
    out += ["", "Never-checked refunds, none wrong: worst rate at normal volume", ""]
    out.append("| sampled | per 1,000 refunds |")
    out.append("|---:|---:|")
    for n in (60, 150, 300):
        out.append(f"| {n} | {1000 * volume_ceiling([(1, 0, n)]):.0f} |")
    return "\n".join(out)
