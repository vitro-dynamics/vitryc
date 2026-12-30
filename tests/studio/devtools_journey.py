"""Run the built React bundle against disposable local Studio, not the web API fixture."""

import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from threading import Thread

from examples import registry_agent
from examples.integrations.outcome_review import check
from src.studio.ci_review import record_pair
from src.studio.api.record_review import ReviewDirectory
from src.studio.api.devtools import seed_devtools_runs
from src.studio.api.experiments import Experiments
from src.studio.api.local_store import LocalStore
from src.studio.api.server import Server
from vitryc.execution import RUNNERS, ExecutionStore, tool, trace


def main():
    with TemporaryDirectory() as tmp:
        store = LocalStore(Path(tmp) / "studio.sqlite3")
        store.install()
        project, token = store.create_owned("Synthetic", "DevTools")
        executions = ExecutionStore(Path(tmp) / "runs.sqlite3")
        original, _ = seed_devtools_runs(executions)
        missing = record_pair(
            Path(tmp), "example/project", "a" * 40, 7, 17, {"total_count": 0, "workflow_runs": []}
        )
        recorded = executions.get_run(original).to_dict()

        @tool(effect="read")
        def lookup(value):
            return value

        # No runner: an intervention must target just the second call and must not invent a result.
        with trace("unregistered", store=executions) as other:
            lookup("first")
            lookup("second")
            other.set_decision(lookup("third"))

        registry_agent.record(executions)
        release = executions.list_runs()[0]["id"]
        RUNNERS.register("release-check", registry_agent.run)
        lab = Experiments.configured(project)
        folder = Path(tmp) / "reviews" / other.run.id
        folder.mkdir()
        documents = check(other, "counter", "position", 3, 2, "third", "second")
        for name, doc in documents.items():
            (folder / f"{name}.json").write_text(json.dumps(doc), encoding="utf8")
        lab.reviews = ReviewDirectory(Path(tmp) / "reviews")
        with Server(store, {}, port=0, executions=executions, experiments=lab) as server:
            thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05})
            thread.start()
            try:
                subprocess.run(
                    ["node", "src/studio/web/test/devtools-live.mjs"],
                    input=json.dumps(
                        {
                            "url": server.url,
                            "token": token,
                            "project": project,
                            "original": original,
                            "unregistered": other.run.id,
                            "release": release,
                            "ci": missing["recording"],
                        }
                    ),
                    text=True,
                    check=True,
                    timeout=45,
                )
            finally:
                server.shutdown()
                thread.join()

        assert executions.get_run(original).to_dict() == recorded
        runs = [executions.get_run(row["id"]) for row in executions.list_runs()]
        trials = [r for r in runs if r.parent_run_id == release]
        assert len(trials) == 12 and all(r.mode == "reexecution" for r in trials)
        assert len(runs) == 21, "Expected five fixtures, four single forks and twelve trials"
        controls = {r.forked_from_span_id: r for r in runs if r.parent_run_id == original and not r.overrides}
        fresh = controls[recorded["spans"][0]["id"]]
        assert fresh.mode == "reexecution" and fresh.decision == "rejected"
        assert all(not s.overridden and not s.replayed_from_span_id for s in fresh.spans)
        control = controls[recorded["spans"][1]["id"]]
        assert (control.decision, control.evidence_status) == ("rejected", "violation")
        branch = next(r for r in runs if r.parent_run_id == original and r.status == "blocked")
        assert list(branch.overrides) == [recorded["spans"][1]["id"]]
        assert [s.status for s in branch.spans] == ["replayed", "ok", "ok", "blocked"]
        assert branch.spans[2].context["excerpt"] == branch.spans[1].output["excerpt"]
        assert (branch.decision, branch.evidence_status) == ("approved", "clear")
        simulation = next(r for r in runs if r.parent_run_id == other.run.id)
        assert simulation.forked_from_span_id == other.run.spans[1].id
        assert [s.output for s in simulation.spans] == ["first", "replacement", None]
        assert simulation.decision is None and simulation.evidence_status == "unknown"
        print(
            "DevTools: control, guarded edit, fresh recheck, simulation and original verified."
        )


if __name__ == "__main__":
    main()
