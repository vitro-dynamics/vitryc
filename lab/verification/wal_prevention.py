"""Offline controls for Studio fix 60941e2, not a unique-cause or production claim."""

import argparse
from contextlib import closing
from hashlib import sha256
from inspect import getsource
import json
from pathlib import Path
from shutil import copy2
import sqlite3
from tempfile import TemporaryDirectory

from src.studio.api import app
from src.studio.api.local_store import LocalStore
from vitryc.execution import ExecutionStore, trace
from vitryc.sdk.claims import FORMAT, review_claim
from vitryc.sdk.prevention import ARMS, assess_prevention


def _main_only(root: Path, destination: Path) -> None:
    """Reproduce the pre-60941e2 snapshot, including staging and profile handling."""
    app.private(root)
    profile = app.Profile.load(root)
    if profile.external or destination.resolve().is_relative_to(root.resolve()):
        raise ValueError("Choose a separate destination for a managed installation")
    with app.staged(destination, root) as dest:
        copy2(root / "studio.sqlite3", dest / "studio.sqlite3")
        profile.save(dest)


def _role(root: Path, project: str, actor: str) -> str:
    uri = (root / "studio.sqlite3").absolute().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        row = db.execute(
            "SELECT role FROM memberships WHERE project_id = ? AND actor = ?", (project, actor)
        ).fetchone()
    return row[0] if row else "absent"


def _evidence(run_id: str, pin: str, committed: str, restored: str) -> tuple[dict, dict]:
    ref = dict(source="studio-sqlite", subject=run_id, revision=pin)
    request = dict(
        expected=ref,
        at=1,
        known=1,
        claim=committed,
        op="eq",
        field="role",
        positive="restored",
        negative="lost",
        proposal="restored",
    )
    # One logical observation cut per disposable restore, not wall-clock freshness.
    record = dict(ref=ref.copy(), valid_from=1, valid_until=2, seen=1, revocation=None)
    return request, dict(format=FORMAT, known=1, record=record, fields={"role": restored})


def _workload(case):
    grant = {"actor": case, "role": "viewer"}
    return dict(grant=grant, checkpoint=case == "clean", expected_role=grant["role"])


def _input(case):
    return sha256(json.dumps(_workload(case), sort_keys=True).encode()).hexdigest()


def _treatment(fn):
    return sha256(getsource(fn).encode()).hexdigest()


def plan():
    return dict(
        baseline=_treatment(_main_only),
        change=_treatment(app.snapshot),
        cases={
            case: dict(
                affected=case != "clean",
                input_pin=_input(case),
                question=dict(
                    source="studio-sqlite",
                    at=1,
                    known=1,
                    claim="viewer",
                    op="eq",
                    field="role",
                    positive="restored",
                    negative="lost",
                    proposal="restored",
                ),
            )
            for case in ("wal-1", "wal-2", "clean")
        },
    )


def _trial(case: str, arm: str, traces: ExecutionStore) -> dict:
    # Sham only changes the arm label. Reversion selects the original code again.
    backup = app.snapshot if arm == "change" else _main_only
    workload = _workload(case)
    grant, clean = workload["grant"], workload["checkpoint"]
    row = dict(case=case, arm=arm, input_pin=_input(case), change_pin=_treatment(backup))
    with (
        TemporaryDirectory() as tmp,
        trace(f"studio-backup/{case}/{arm}", store=traces, metadata=row) as run,
    ):
        source, saved, target = (Path(tmp) / name for name in ("source", "saved", "target"))
        source.mkdir(mode=0o700)
        path = source / "studio.sqlite3"
        store = LocalStore(path)
        owner = app.initialize(source, store, demo=False)
        # Hold a connection across the independent writer's commit and the backup.
        with closing(sqlite3.connect(path)) as keeper:
            keeper.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()
            store.manage(owner.token, owner.project, grant)
            if clean:
                keeper.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()
            committed = run.step(
                "committed-role", lambda: _role(source, owner.project, case), effect="read"
            )
            if committed != grant["role"] or (Path(f"{path}-wal").stat().st_size == 0) != clean:
                raise RuntimeError("Unexpected Studio fixture or WAL state")
            run.step("snapshot", lambda: backup(source, saved), effect="write")
        run.step("recover", lambda: app.recover(target, saved), effect="write")
        restored = run.step(
            "restored-role", lambda: _role(target, owner.project, case), effect="read"
        )
        request, snapshot = _evidence(run.run.id, row["input_pin"], committed, restored)
        receipt = run.step("review-claim", review_claim, fn_args=(request, snapshot), effect="read")
        run.set_decision(request["proposal"])
    return dict(row, run_id=run.run.id, request=request, snapshot=snapshot, receipt=receipt)


def trials(database=":memory:") -> list[dict]:
    """Fresh installation per arm; counterbalance order, then checkpoint as a control."""
    with closing(ExecutionStore(database)) as traces:
        return [
            _trial(case, arm, traces)
            for case, order in (("wal-1", ARMS), ("wal-2", ARMS[::-1]), ("clean", ARMS))
            for arm in order
        ]


def sql_baseline(rows):
    """Independent SQL for this one equality contract. No Vitryc decisions as inputs."""
    with closing(sqlite3.connect(":memory:")) as db:
        db.execute("CREATE TABLE observations(run TEXT PRIMARY KEY, expected TEXT, restored TEXT)")
        db.executemany(
            "INSERT INTO observations VALUES (?,?,?)",
            [
                (r["run_id"], r["request"]["claim"], r["snapshot"]["fields"].get("role"))
                for r in rows
            ],
        )
        return dict(
            db.execute("""
            SELECT run, CASE WHEN restored IS NULL THEN 'missing_field'
                         WHEN restored = expected THEN 'supported'
                         ELSE 'contradicted' END
            FROM observations
        """)
        )


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="New private directory for Studio replay")
    out = parser.parse_args(argv).output
    spec = plan()

    def save(path, data):
        path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf8")

    if out:
        out.mkdir(mode=0o700)
        save(out / "plan.json", spec)
    rows = trials(out / "runs.sqlite3" if out else ":memory:")
    sql = sql_baseline(rows)
    result = assess_prevention(spec, rows)
    matches = sum(sql[r["run_id"]] == r["receipt"]["reason"] for r in rows)
    result["sql_matches"] = matches
    result["total"] = len(rows)
    if out:
        for r in rows:
            folder = out / "reviews" / r["run_id"]
            folder.mkdir(parents=True)
            for filename, key in (
                ("review", "receipt"),
                ("request", "request"),
                ("snapshot", "snapshot"),
            ):
                save(folder / f"{filename}.json", r[key])
        save(out / "trials.json", rows)
        save(out / "sql.json", sql)
        save(out / "assessment.json", result)
    print(json.dumps(result, indent=2))
    return 0 if result["status"] == "prevented_on_panel" and matches == len(rows) else 1


if __name__ == "__main__":
    raise SystemExit(main())
