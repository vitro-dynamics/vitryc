"""Exhaustive audit of Fork & Replay: python -B -m lab.verification.check_replay_math

Builds every small agent (call trees of up to three steps, each step read or write,
succeeding or failing, with colliding names), records it with the shipped SDK, then forks
it at every step with and without an override, side-effect opt-in and a nested ``trace()``.
Larger trees are sampled with a fixed seed.

``routed_programs`` adds how each step is reached: directly, in a new thread, inside a nested
``fork_run`` that asks for live writes, or in a context captured while an earlier fork that
allowed writes was running. Routes nest, so a thread can start a fork that starts a thread.

``expected`` is an independent model written over the call tree. It uses no sequence
numbers, replay plan or SDK calls. The shipped engine must agree with it on which steps
ran live, every stored span, the run status and the decision. ``controls`` then breaks the
engine in known ways and requires the audit to notice each one.

Scope: deterministic agents whose steps are instrumented and which catch step errors and
wait for the threads they start. Forks run one at a time and in this process, for speed.
That checks the replay and guard rules, which both modes share, not the separate process
itself. tests/engine/sdk/test_fork_guard.py and check_replay_live.py cover that. This is bounded checking, not a proof for arbitrary agent code.
"""

from collections import Counter
from contextlib import ExitStack
from contextvars import copy_context
from dataclasses import dataclass
from itertools import chain, product
import json
from random import Random
from threading import Thread
from unittest.mock import patch

from vitryc import execution, fork_guard
from vitryc.execution import ExecutionStore, SideEffectBlocked, fork_run, tool, trace

EDIT = ["edited"]
FAILED = ["failed"]
BLOCKED = ["blocked"]


@dataclass(frozen=True)
class Step:
    name: str
    write: bool
    fails: bool
    route: str = "direct"
    children: tuple = ()


# Every step variant that matters: names collide on purpose.
LABELS = tuple(product("ab", (False, True), (False, True)))
ROUTES = ("direct", "thread", "fork", "captured")
ROUTED_LABELS = tuple(product("a", (False, True), (False, True), ROUTES))


def shapes(n):
    """Every ordered forest with n nodes, as nested tuples."""
    if n == 0:
        yield ()
        return
    for first in range(1, n + 1):
        for children in shapes(first - 1):
            for rest in shapes(n - first):
                yield ((children), *rest)


def label(shape, labels):
    return tuple(Step(*next(labels), children=label(kids, labels)) for kids in shape)


def programs(limit=3, sampled=400, seed=6):
    for n in range(1, limit + 1):
        for shape in shapes(n):
            for labels in product(LABELS, repeat=n):
                yield label(shape, iter(labels))
    rng = Random(seed)
    for n in (4, 5, 6):
        options = list(shapes(n))
        for _ in range(sampled):
            yield label(rng.choice(options), iter([rng.choice(LABELS) for _ in range(n)]))


def routed_programs(limit=2, sampled=400, seed=7):
    for n in range(1, limit + 1):
        for shape in shapes(n):
            for labels in product(ROUTED_LABELS, repeat=n):
                yield label(shape, iter(labels))
    rng = Random(seed)
    for n in (3, 4, 5):
        options = list(shapes(n))
        for _ in range(sampled):
            yield label(rng.choice(options), iter([rng.choice(ROUTED_LABELS) for _ in range(n)]))


def recorded(forest, parent=None):
    """Preorder (path, step) of the steps the main run records: those reached directly."""
    for index, step in enumerate(forest):
        if step.route == "direct":
            path = (*(parent or ()), index)
            yield path, step
            yield from recorded(step.children, path)


def flatten(forest, parent=None, out=None):
    """Preorder list of (path, step, parent path)."""
    out = [] if out is None else out
    for index, step in enumerate(forest):
        path = (*(parent or ()), index)
        out.append((path, step, parent))
        flatten(step.children, path, out)
    return out


# --- The shipped SDK ---------------------------------------------------------------


def opted_in_context(store):
    """A recorded one-step run, and a context captured inside a fork of it that allowed writes."""
    with trace("probe", store=store) as probe:
        tool(name="probe", effect="read")(int)()
    captured = []
    fork_run(
        store,
        probe.run.id,
        from_span=0,
        agent_fn=lambda: captured.append(copy_context()),
        allow_side_effects=True,
    )
    return probe.run.id, captured[0]


def agent(forest, log, nested, store, probe, captured):
    def call(step, path):
        found = []

        def reach():
            found.append(attempt(step, path))

        if step.route == "direct":
            reach()
        elif step.route == "thread":
            worker = Thread(target=reach)
            worker.start()
            worker.join()
        elif step.route == "captured":
            captured.copy().run(reach)
        else:
            fork_run(store, probe, from_span=0, agent_fn=reach, allow_side_effects=True, unsafe_in_process=True)
        return found[0]

    def attempt(step, path):
        @tool(name=step.name, effect="write" if step.write else "read")
        def body():
            log.append(path)
            values = [call(kid, (*path, i)) for i, kid in enumerate(step.children)]
            if step.fails:
                raise ValueError(step.name)
            return [step.name, values]

        try:
            return body()
        except SideEffectBlocked:
            return BLOCKED
        except ValueError:
            return FAILED

    def run():
        decision = [call(step, (i,)) for i, step in enumerate(forest)]
        execution.current_session().set_decision(decision)

    def traced():
        with trace("agent", store=store):
            run()

    return traced if nested else run


def observed(run, log):
    position = {span.id: i for i, span in enumerate(run.spans)}
    return {
        "live": list(log),
        "spans": [
            (s.seq, s.name, s.status, s.overridden, position.get(s.parent_id, s.parent_id))
            for s in run.spans
        ],
        "status": run.status,
        "decision": run.decision,
    }


# --- The independent model -----------------------------------------------------------


def original(step):
    return FAILED if step.fails else [step.name, [original(kid) for kid in step.children]]


def expected(forest, fork, override, allow):
    order = list(recorded(forest))
    number = {path: i for i, (path, _) in enumerate(order)}
    target = order[fork][0]
    live, spans, failed, hidden = [], [], [], []

    def emit(path, step, status, edited, emitted):
        parent = path[:-1]
        spans.append((number[path], step.name, status, edited, emitted.get(parent)))
        emitted[path] = len(spans) - 1

    emitted = {}

    def visit_unrecorded(path, step, session):
        """A step outside the main run: never replayed or edited, but still guarded."""
        session = {"direct": session, "thread": None}.get(step.route, step.route)
        if step.write and not allow:
            # A nested fork reports its own blocked steps. Nobody else would report the rest.
            hidden.append(session != "fork")
            return BLOCKED
        live.append(path)
        values = [
            visit_unrecorded((*path, i), kid, session) for i, kid in enumerate(step.children)
        ]
        return FAILED if step.fails else [step.name, values]

    def visit(path, step):
        if step.route != "direct":
            return visit_unrecorded(path, step, None)
        encloses = path == target[: len(path)] and path != target
        if number[path] < fork and not encloses:
            for inner, kid in order:
                if inner[: len(path)] == path:
                    emit(inner, kid, "replayed", False, emitted)
                    failed.append(kid.fails)
            return original(step)
        if path == target and override:
            emit(path, step, "ok", True, emitted)
            return EDIT
        if step.write and not allow:
            emit(path, step, "blocked", False, emitted)
            return BLOCKED
        live.append(path)
        emit(path, step, "error" if step.fails else "ok", False, emitted)
        failed.append(step.fails)
        values = [visit((*path, i), kid) for i, kid in enumerate(step.children)]
        return FAILED if step.fails else [step.name, values]

    decision = [visit((i,), step) for i, step in enumerate(forest)]
    blocked = any(hidden) or any(status == "blocked" for _, _, status, _, _ in spans)
    return {
        "live": live,
        "spans": spans,
        "status": "blocked" if blocked else "error" if any(failed) else "ok",
        "decision": decision,
    }


# --- Audit ----------------------------------------------------------------------------


def disagreements(forests):
    """Yield (kind, detail) per fork; kind is None when the engine agrees with the model."""
    for forest in forests:
        order = flatten(forest)
        writes = {path for path, step, _ in order if step.write}
        for nested in (False, True):
            store, log = ExecutionStore(":memory:"), []
            fn = agent(forest, log, nested, store, *opted_in_context(store))
            if nested:
                fn()
            else:
                with trace("agent", store=store):
                    fn()
            source = next(run["id"] for run in store.list_runs() if run["name"] == "agent")
            forks = range(len(list(recorded(forest))))
            for fork, override, allow in product(forks, (False, True), (False, True)):
                log.clear()
                case = (forest, nested, fork, override, allow)
                try:
                    run = fork_run(
                        store,
                        source,
                        from_span=fork,
                        agent_fn=fn,
                        overrides={fork: {"output": EDIT}} if override else {},
                        allow_side_effects=allow,
                        unsafe_in_process=True,
                    )
                except Exception as exc:  # noqa: BLE001 - any escape is a disagreement
                    yield "crash", (case, repr(exc))
                    continue
                if not allow and writes.intersection(log):
                    yield "live write", (case, list(log))
                    continue
                want, got = expected(forest, fork, override, allow), observed(run, log)
                if want != got:
                    yield "mismatch", (case, want, got)
                elif store.get_run(run.id).to_dict() != run.to_dict():
                    yield "storage", case
                else:
                    yield None, case
            store.close()


def controls():
    """Reintroduce known defects. An audit that misses one is not evidence of anything."""
    plan, session = execution._ReplayPlan, execution.TraceSession
    enter = session.__enter__

    def unguarded_enter(self):
        self._token = execution._ACTIVE_SESSION.set(self)
        return self

    def by_name_only(self, seq, name):
        prior = self._source_by_seq.get(seq)
        return prior if seq < self.fork_seq and prior and prior.name == name else None

    def own_guard_off(self):
        self.replay_plan and setattr(self.replay_plan, "allow_side_effects", True)
        return enter(self)

    process_guard_off = (fork_guard, "writes_forbidden", lambda: False)

    def early(self, seq, name):
        self.fork_seq += 1
        try:
            return cached(self, seq, name)
        finally:
            self.fork_seq -= 1

    cached = plan.cached_span
    defects = {
        "nested trace drops the guard": [(session, "__enter__", unguarded_enter)],
        "process-wide guard off": [process_guard_off],
        "fork's own guard off": [(session, "__enter__", own_guard_off)],
        "both guards off": [process_guard_off, (session, "__enter__", own_guard_off)],
        "hidden blocks not reported": [(fork_guard, "note_blocked", lambda message: None)],
        "nested steps not kept on replay": [(plan, "skipped_children", lambda *_: [])],
        "fork point inside a replayed step": [(plan, "cached_span", by_name_only)],
        "fork point itself replayed": [(plan, "cached_span", early)],
        "override ignored": [(plan, "override_for", lambda *_: None)],
        "recorded error type lost": [
            (execution, "_replayed_error", lambda name, message: SideEffectBlocked(name, name))
        ],
    }
    results = {}
    for name, changes in defects.items():
        with ExitStack() as patches:
            for change in changes:
                patches.enter_context(patch.object(*change))
            agents = chain(programs(sampled=0), routed_programs(sampled=0))
            results[name] = next((kind for kind, _ in disagreements(agents) if kind), None)
    return results


def main():
    counts, first = Counter(), None
    forests = [*programs(), *routed_programs()]
    for kind, detail in disagreements(forests):
        counts["forks"] += 1
        counts[kind or "agree"] += 1
        if kind and first is None:
            first = (kind, detail)
    caught = controls()
    print(json.dumps({"agents": len(forests), **counts, "controls": caught}, indent=2))
    if first is not None:
        raise SystemExit(f"First disagreement: {first}")
    if not all(caught.values()):
        raise SystemExit("A deliberately broken engine passed the audit")


if __name__ == "__main__":
    main()
