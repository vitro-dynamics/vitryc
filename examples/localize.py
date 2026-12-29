"""An operator nominates two candidate observations, not the desired final answer."""

from examples.release_agent import agent, baseline
from vitryc.execution import ExecutionStore
from vitryc.sdk.localization import screen


def investigate(store):
    client, question, evidence, root = baseline(store)
    summary, lane, _ = root.spans
    return screen(
        store,
        root.id,
        agent=agent,
        client=client,
        question=question,
        evidence=evidence,
        candidates={summary.id: "reviewed artifact differs", lane.id: "preview"},
    )


if __name__ == "__main__":
    store = ExecutionStore()
    try:
        report = investigate(store)
        rows = {r["run"]: r for r in report["comparison"]["runs"]}
        for candidate in report["candidates"]:
            print(candidate["name"], candidate["status"], candidate["reason"] or "")
            for trial in candidate["trials"]:
                row = rows[trial["run"]]
                print(
                    " ",
                    trial["round"],
                    trial["condition"],
                    row["decision"],
                    row["support"],
                    trial["excluded"] or "",
                )
        print("Leads describe only these paired trials, not a unique cause or an authorized fix.")
    finally:
        store.close()
