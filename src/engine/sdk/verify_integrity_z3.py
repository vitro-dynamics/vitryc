"""Machine-check the abstract integrity formulas. No production dependency on Z3.

python -m pip install -e ".[verify]" && python -B -m lab.verification.prove_integrity
"""

import z3 as z


def check(name, condition, expected=z.unsat):
    solver = z.Solver()
    solver.add(condition)
    answer = solver.check()
    print(name, answer)
    if answer != expected:
        raise SystemExit(f"Unexpected result: {answer}, expected {expected}")


def runtime_invariants():
    # Inductive step over arbitrary nonnegative counts. Each accepted transition
    # starts a call, closes a pending call, or leaves accounting unchanged.
    calls, pending, ok, failed = z.Ints("calls pending ok failed")
    start, result, error = z.Bools("start result error")

    def invariant(c, p, s, f):
        return z.And(c >= 0, p >= 0, s >= 0, f >= 0, c == p + s + f)

    check("tool counts: base", z.Not(invariant(0, 0, 0, 0)))
    valid = z.And(
        invariant(calls, pending, ok, failed),
        z.Not(z.And(start, result)),
        z.Implies(result, pending > 0),
    )
    c = calls + z.If(start, 1, 0)
    p = pending + z.If(start, 1, 0) - z.If(result, 1, 0)
    s = ok + z.If(z.And(result, z.Not(error)), 1, 0)
    f = failed + z.If(z.And(result, error), 1, 0)
    check("tool counts: induction", z.And(valid, z.Not(invariant(c, p, s, f))))
    check(
        "tool counts: missing decrement control",
        z.And(valid, result, z.Not(invariant(c, pending, s, f))),
        z.sat,
    )

    # In the abstract model outstanding IDs are exactly starts minus terminals.
    k = z.Int("attempt")
    seen, done = (z.Const(name, z.SetSort(z.IntSort())) for name in ("seen", "done"))
    before = z.SetDifference(seen, done)
    well_formed = z.And(
        z.IsSubset(done, seen),
        z.Not(z.And(start, result)),
        z.Implies(start, z.Not(z.IsMember(k, seen))),
        z.Implies(result, z.IsMember(k, before)),
    )
    seen_next = z.If(start, z.SetAdd(seen, k), seen)
    done_next = z.If(result, z.SetAdd(done, k), done)
    incremental = z.If(start, z.SetAdd(before, k), z.If(result, z.SetDel(before, k), before))
    check(
        "pending IDs: incremental vs batch induction",
        z.And(
            well_formed,
            z.Or(
                z.Not(z.IsSubset(done_next, seen_next)),
                incremental != z.SetDifference(seen_next, done_next),
            ),
        ),
    )


def replay_invariants():
    """Fork & Replay rules for any nesting depth and any number of steps.

    These are statements about the rules. check_replay_math ties them to the engine.
    """
    # Nested forks: effective permission is the conjunction of every enclosing opt-in.
    # "ok" is the inductive claim that permission implies all enclosing forks opted in.
    allowed, all_opted_in, asks = z.Bools("allowed all_opted_in asks")
    claim = z.Implies(allowed, all_opted_in)
    step = z.And(asks, all_opted_in)
    check("fork nesting: base", z.Not(z.Implies(asks, asks)))
    check(
        "fork nesting: induction",
        z.And(claim, z.Not(z.Implies(z.And(asks, allowed), step))),
    )
    check(
        "fork nesting: inner fork grants itself control",
        z.And(claim, z.Not(z.Implies(asks, step))),
        z.sat,
    )

    # One step takes exactly one path. A write reaches the live path only by opt-in.
    seq, fork = z.Ints("seq fork")
    recorded, encloses, mocked, write = z.Bools("recorded encloses mocked write")
    replay = z.And(seq < fork, recorded, z.Not(encloses))
    override = z.And(z.Not(replay), seq >= fork, mocked)
    block = z.And(z.Not(replay), z.Not(override), write, z.Not(allowed))
    live = z.Not(z.Or(replay, override, block))
    check("step: live write without opt-in", z.And(live, write, z.Not(allowed)))
    check("step: fork point replayed", z.And(replay, seq >= fork))
    check("step: enclosing step replayed", z.And(replay, encloses))

    # Numbering: a recorded subtree of size n occupies [seq, seq + n). Running it live
    # advances 1 + the sizes of its children; skipping it must land on the same number.
    size, before, child = z.Ints("size before child")
    aligned = z.And(size >= 1, before >= 0, child >= 1)
    check(
        "numbering: live children induction",
        z.And(aligned, (seq + 1 + before) + child != seq + 1 + (before + child)),
    )
    skipped = z.If(seq + size > seq + 1, seq + size, seq + 1)
    check("numbering: skipped step", z.And(aligned, skipped != seq + size))
    check(
        "numbering: nested steps not counted control",
        z.And(aligned, seq + 1 != seq + size),
        z.sat,
    )


def main():
    runtime_invariants()
    replay_invariants()
    # Each independent Boolean premise has a known bit and a truth bit.
    # A world agrees on known bits, and is otherwise unrestricted.
    for n in (2, 6, 7):
        known = z.BoolVector("known", n)
        value = z.BoolVector("value", n)
        world = z.BoolVector("world", n)
        compatible = z.And([z.Implies(k, w == v) for k, v, w in zip(known, value, world)])
        exists_true = z.Exists(world, z.And(compatible, z.And(world)))
        exists_false = z.Exists(world, z.And(compatible, z.Not(z.And(world))))
        established = z.And([z.And(k, v) for k, v in zip(known, value)])
        refuted = z.Or([z.And(k, z.Not(v)) for k, v in zip(known, value)])
        check(
            f"{n} premises: counterexample to exact classification",
            z.Or(
                established != z.Not(exists_false),
                refuted != z.Not(exists_true),
                z.Not(z.Or(established, refuted)) != z.And(exists_true, exists_false),
            ),
        )
        if n == 2:
            live, spent_id, spent_challenge = z.Bools("live spent_id spent_challenge")
            eligible = z.And(live, z.Not(spent_id), z.Not(spent_challenge))
            permit = z.And(eligible, established)
            check("gate: counterexample", permit != z.And(eligible, z.Not(exists_false)))
            check(
                "weakened gate can approve ambiguous evidence",
                z.And(eligible, z.Not(refuted), exists_true, exists_false),
                z.sat,
            )
            # A committed transition consumes both keys. Subsequent requests can
            # have different witnesses, but cannot reuse either consumed key.
            same_id, same_challenge, fresh_eligible = z.Bools(
                "same_id same_challenge fresh_eligible"
            )
            next_id = z.And(permit, same_id)
            next_challenge = z.And(permit, same_challenge)
            second = z.And(fresh_eligible, z.Not(next_id), z.Not(next_challenge))
            check(
                "two grants sharing a consumed key",
                z.And(permit, z.Or(same_id, same_challenge), second),
            )
    # Same observable reply; distinct hidden approvals. Every deterministic
    # function of only that reply must give the same answer in these worlds.
    r = z.Int("reply")
    f = z.Function("from_reply", z.IntSort(), z.BoolSort())
    left, right = z.Bools("approval_left approval_right")
    check("two compatible histories disagree", left != right, z.sat)
    check(
        "one reply-only classifier correct on both",
        z.And(left != right, f(r) == left, f(r) == right),
    )


if __name__ == "__main__":
    main()
