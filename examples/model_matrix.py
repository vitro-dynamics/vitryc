"""Compare offline model fixtures, never vendor performance."""

from examples.release_agent import agent, baseline
from vitryc.execution import ExecutionStore
from vitryc.sdk.experiments import model_matrix


def run(store):
    client, q, evidence, root = baseline(store)
    return model_matrix(
        store,
        root.id,
        agent=agent,
        span_id=root.spans[2].id,
        models=["fixture/hold", "fixture/abstain"],
        repeats=2,
        client=client,
        question=q,
        evidence=evidence,
    )


if __name__ == "__main__":
    store = ExecutionStore()
    try:
        result = run(store)
        print("Round | Requested model | Decision | Support | Calls | Exclusion")
        for trial, row in zip(result["trials"], result["comparison"]["runs"][1:], strict=True):
            print(
                trial["round"],
                trial["requested"],
                row["decision"],
                row["support"],
                len(row["path"]),
                trial["excluded"] or "—",
                sep=" | ",
            )
    finally:
        store.close()
