"""Synthetic CI triage. No build is published, and no provider is contacted."""

from vitryc.execution import current_session, fork_run, tool, trace
from vitryc.sdk import Vitryc
from vitryc.sdk.differential import Question, compare


@tool(kind="retrieval", effect="read")
def build_summary():
    return "tests passed"


@tool(kind="retrieval", effect="read")
def channel():
    return "stable"


@tool(kind="model", effect="read")
def advise(*, model, context):
    # These are deliberately different Python fixtures, not language models.
    if model == "fixture/hold":
        return "hold"
    if model == "fixture/abstain":
        return "review"
    if model != "fixture/summary":
        raise ValueError("Unknown fixture")
    return "ship" if context["summary"] == "tests passed" else "hold"


@tool(effect="read")
def review_queue():
    return "manual review"


def agent():
    summary = build_summary()
    lane = channel()
    decision = advise(model="fixture/summary", context={"summary": summary, "channel": lane})
    if decision == "hold":
        review_queue()
    current_session().set_decision(decision)
    return decision


def baseline(store, *, known=30):
    client, contract, evidence = Vitryc.starter(use_case="publish")
    question = Question(evidence["run"], contract, 20, known, "ship", "hold")
    with trace(
        "release-advisor", store=store, metadata={"question": question.binding()}
    ) as session:
        agent()
    return client, question, evidence, session.run


def experiment(store, *, known=30):
    client, question, evidence, root = baseline(store, known=known)
    target = root.spans[0].id

    def rerun(changes):
        return fork_run(store, root.id, from_span=target, agent_fn=agent, overrides=changes)

    control = rerun({})
    changed = rerun({target: {"output": "reviewed artifact differs"}})
    return compare(client, question, evidence, root, control, changed)
