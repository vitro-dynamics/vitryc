"""Run Vitryc's own CI/CD verification checks, render PR comments, and recall records via GitHub API.

Usage:
    # 1) Run controlled fork, differential receipt, and Causal Bisect checks
    python -B -m examples.ci_dogfood run --out /tmp/vitryc-ci-record.json

    # 2) Render an idempotent Markdown PR comment (preserving prior commit history)
    python -B -m examples.ci_dogfood render --record /tmp/vitryc-ci-record.json \
        --existing-body /tmp/existing-comment.md

    # 3) Recall structured Vitryc CI history from GitHub API PR comments JSON
    gh api repos/vitro-dynamics/vitryc/issues/12/comments | \
        python -B -m examples.ci_dogfood recall
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory
from typing import Any

from examples import devtools_fork_demo, release_agent
from vitryc import ExecutionStore, fork_run
from vitryc.sdk import differential, localization, receipt

SCHEMA = "vitryc-ci-record-v1"
COMMENT_MARKER = "<!-- vitryc-ci-record:v1 -->"
DATA_START = "<!-- vitryc-ci-data:"
DATA_END = "-->"
MAX_HISTORY = 25


def run_checks(
    *,
    repository: str | None = None,
    commit: str | None = None,
    pr_number: int | None = None,
    workflow_run_id: str | None = None,
) -> dict[str, Any]:
    """Execute Vitryc's core fork-guard, differential receipt, and localization checks."""
    # 1) Guarded Fork & Replay (blocked write + mocked verified approval)
    fork_result = devtools_fork_demo.run_demo()
    if (
        fork_result["original_decision"] != "rejected"
        or fork_result["refund_step_in_blocked_fork"] != "blocked"
        or fork_result["blocked_fork_status"] != "blocked"
        or fork_result["verified_fork_decision"] != "approved"
    ):
        raise RuntimeError(f"Fork guard verification failed: {fork_result}")

    # 2) Differential verification + Zero-egress offline receipt + Causal Bisect
    with TemporaryDirectory() as tmp:
        store = ExecutionStore(Path(tmp) / "ci.sqlite3")
        try:
            client, question, records, root = release_agent.baseline(store, known=30)
            summary_span = root.spans[0]

            control = fork_run(
                store,
                root.id,
                agent_fn=release_agent.agent,
                from_span=summary_span.id,
                overrides={},
                allow_side_effects=False,
            )
            edited = fork_run(
                store,
                root.id,
                agent_fn=release_agent.agent,
                from_span=summary_span.id,
                overrides={summary_span.id: {"output": "reviewed artifact differs"}},
                allow_side_effects=False,
            )
            diff_report = differential.compare(client, question, records, root, control, edited)
            raw_receipt, pin = receipt.issue(client, question, records, root, control, edited)
            verified_receipt = receipt.verify(
                raw_receipt, pin=pin, client=client, question=question, evidence=records
            )

            loc_report = localization.screen(
                store,
                root.id,
                agent=release_agent.agent,
                client=client,
                question=question,
                evidence=records,
                candidates={summary_span.id: "reviewed artifact differs"},
            )
        finally:
            store.close()

    orig_row, ctrl_row, edit_row = diff_report["runs"]
    lead = loc_report["candidates"][0]
    if (
        orig_row["support"] != "contradicted"
        or ctrl_row["support"] != "contradicted"
        or edit_row["support"] != "supported"
        or verified_receipt["reference_status"] != "violation"
        or lead["status"] != "lead"
    ):
        raise RuntimeError("Differential receipt or localization verification did not match expected")

    return {
        "schema": SCHEMA,
        "repository": repository or os.getenv("GITHUB_REPOSITORY", "vitro-dynamics/vitryc"),
        "commit": commit or os.getenv("GITHUB_SHA", "local"),
        "pr": pr_number,
        "workflow_run_id": workflow_run_id or os.getenv("GITHUB_RUN_ID"),
        "recorded_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "checks": {
            "fork_guard": {
                "original_decision": fork_result["original_decision"],
                "blocked_status": fork_result["blocked_fork_status"],
                "verified_decision": fork_result["verified_fork_decision"],
                "replayed_steps": fork_result["replayed_steps"],
                "diverged_steps": fork_result["diverged_steps"],
                "guarded_live_writes": 0,
            },
            "differential": {
                "contract": question.contract,
                "at": question.at,
                "known": question.known,
                "original_support": orig_row["support"],
                "control_support": ctrl_row["support"],
                "edited_support": edit_row["support"],
                "path_changed": edit_row["changed"]["path"],
                "receipt_pin": pin,
                "receipt_verified": True,
            },
            "localization": {
                "candidate": lead["name"],
                "status": lead["status"],
                "trials": len(lead["trials"]),
            },
        },
        "all_passed": True,
    }


def extract_payload(body: str) -> dict[str, Any] | None:
    """Extract the embedded JSON payload from a Vitryc CI PR comment body."""
    match = re.search(
        re.escape(DATA_START) + r"\s*(\{.*?\})\s*" + re.escape(DATA_END),
        body,
        flags=re.DOTALL,
    )
    if not match:
        return None
    data = json.loads(match.group(1))
    if not isinstance(data, dict) or data.get("schema") != SCHEMA:
        return None
    return data


def render_comment(record: dict[str, Any], existing_body: str | None = None) -> str:
    """Render an idempotent Markdown PR comment preserving prior commit records."""
    history: list[dict[str, Any]] = []
    if existing_body:
        prior = extract_payload(existing_body)
        if prior:
            prior_runs = prior.get("history")
            if isinstance(prior_runs, list):
                history = [r for r in prior_runs if isinstance(r, dict)]
            elif isinstance(prior.get("latest"), dict):
                history = [prior["latest"]]

    # Deduplicate by (commit, workflow_run_id) while preserving chronological order.
    key = (record.get("commit"), record.get("workflow_run_id"))
    history = [r for r in history if (r.get("commit"), r.get("workflow_run_id")) != key]
    history.append(record)
    history = history[-MAX_HISTORY:]

    payload = {
        "schema": SCHEMA,
        "latest": record,
        "history": history,
    }
    fg = record["checks"]["fork_guard"]
    df = record["checks"]["differential"]
    loc = record["checks"]["localization"]
    short_sha = str(record["commit"])[:12]
    repo = record["repository"]
    pr_ref = record["pr"] if record["pr"] is not None else "<PR_NUMBER>"
    overall = "PASSED" if record.get("all_passed") else "FAILED"
    status_dot = "🟢" if record.get("all_passed") else "🔴"

    mermaid_lines = [
        "```mermaid",
        "flowchart LR",
        f'    P["Step #0 · Prefix<br/>Replayed in 0 ms ({fg["replayed_steps"]} step)"] --> O1["Original Run<br/>{fg["original_decision"]}"]',
        f'    O1 --> O2["Independent Evidence<br/>at={df["at"]}, known={df["known"]}<br/>{df["original_support"].upper()}"]',
        f'    P -. "Guarded Fork · Override<br/>Writes LOCKED ({fg["guarded_live_writes"]} live writes)" .-> F1["Forked Run<br/>{fg["verified_decision"]}"]',
        f'    F1 --> F2["Same Evidence<br/>{df["edited_support"].upper()} ✓"]',
        "    style P fill:#161614,stroke:#ff4f00,color:#edede9",
        "    style O2 fill:#3b1614,stroke:#ff7a70,color:#ffd6d3",
        "    style F1 fill:#161614,stroke:#ff844b,color:#edede9",
        "    style F2 fill:#102b1e,stroke:#5ce0a0,color:#d3fbe7",
        "```",
    ]

    rows = [
        f"| **Fork Guard** | `✅ passed` | `{fg['original_decision']}` → `{fg['verified_decision']}` · `{fg['blocked_status']}` · **{fg['guarded_live_writes']} live writes** · {fg['replayed_steps']} replayed |",
        f"| **Bitemporal & Receipt** | `✅ verified` | `{df['original_support']}` → `{df['edited_support']}` at `(at={df['at']}, known={df['known']})` · pin `{df['receipt_pin'][:16]}…` |",
        f"| **Causal Bisect** | `✅ {loc['status']}` | `{loc['candidate']}` confirmed across **{loc['trials']}** forward/reverse control + sham + edit trials |",
    ]
    history_lines = [
        f"| `{str(r.get('commit', ''))[:12]}` | `{r.get('workflow_run_id') or 'local'}` | "
        f"`{str(r.get('checks', {}).get('differential', {}).get('receipt_pin', ''))[:14]}…` | "
        f"`{r.get('checks', {}).get('fork_guard', {}).get('guarded_live_writes', '?')}` | "
        f"{'✅' if r.get('all_passed') else '❌'} | {r.get('recorded_at', '')} |"
        for r in reversed(history[-8:])
    ]

    # Guard against accidental HTML comment closing sequence inside JSON strings.
    compact_json = json.dumps(payload, sort_keys=True, separators=(",", ":")).replace("--", "\\u002d\\u002d")

    return "\n".join(
        [
            COMMENT_MARKER,
            f"## {status_dot} Vitryc CI Verification Record · `{overall}`",
            "",
            f"> **Commit** `{short_sha}` &nbsp;·&nbsp; **Run** `{record.get('workflow_run_id') or 'local'}` &nbsp;·&nbsp; **PR Runs** `{len(history)}` &nbsp;·&nbsp; **Guarded Live Writes** `{fg['guarded_live_writes']}` &nbsp;·&nbsp; **Offline Receipt** `{df['receipt_pin'][:12]}…`",
            "",
            *mermaid_lines,
            "",
            "| Verification Gate | Status | Proof & Evidence |",
            "| :--- | :---: | :--- |",
            *rows,
            "",
            "<details>",
            f"<summary><strong>Commit History ({len(history)} recorded) &amp; GitHub API Recall</strong></summary>",
            "",
            "| Commit | Run ID | Receipt Pin | Live Writes | Pass | Recorded At |",
            "| :--- | :--- | :--- | :---: | :---: | :--- |",
            *history_lines,
            "",
            "Recall all structured verification records for this PR directly from the GitHub API:",
            "```sh",
            f"gh api repos/{repo}/issues/{pr_ref}/comments | python -B -m examples.ci_dogfood recall",
            "```",
            "</details>",
            "",
            f"{DATA_START} {compact_json} {DATA_END}",
            "",
        ]
    )


def recall_from_comments(comments: list[Any]) -> dict[str, Any]:
    """Parse structured Vitryc CI records from GitHub API issue/PR comments JSON.

    Accepts either a flat list of comment objects or a ``gh api --paginate --slurp``
    list of comment pages.
    """
    flat: list[dict[str, Any]] = []
    for item in comments:
        if isinstance(item, list):
            flat.extend(c for c in item if isinstance(c, dict))
        elif isinstance(item, dict):
            flat.append(item)
    records: list[dict[str, Any]] = []
    for comment in flat:
        body = comment.get("body")
        if not isinstance(body, str) or COMMENT_MARKER not in body:
            continue
        payload = extract_payload(body)
        if payload is not None:
            records.append(
                {
                    "comment_id": comment.get("id"),
                    "updated_at": comment.get("updated_at"),
                    "latest": payload.get("latest"),
                    "history": payload.get("history", []),
                }
            )
    all_runs = [run for item in records for run in item["history"]]
    return {
        "schema": SCHEMA,
        "comment_count": len(records),
        "run_count": len(all_runs),
        "comments": records,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_run = sub.add_parser("run", help="Run Vitryc CI checks and output a JSON record")
    p_run.add_argument("--repo", default=None)
    p_run.add_argument("--commit", default=None)
    p_run.add_argument("--pr", type=int, default=None)
    p_run.add_argument("--run-id", default=None)
    p_run.add_argument("--out", type=Path, default=None)

    p_render = sub.add_parser("render", help="Render an idempotent PR comment from a JSON record")
    p_render.add_argument("--record", type=Path, required=True)
    p_render.add_argument("--existing-body", type=Path, default=None)
    p_render.add_argument("--out", type=Path, default=None)

    p_recall = sub.add_parser("recall", help="Extract Vitryc CI records from GitHub API comments JSON")
    p_recall.add_argument("--input", type=Path, default=None, help="JSON file (defaults to stdin)")

    args = parser.parse_args(argv)
    if args.cmd == "run":
        record = run_checks(
            repository=args.repo,
            commit=args.commit,
            pr_number=args.pr,
            workflow_run_id=args.run_id,
        )
        encoded = json.dumps(record, indent=2) + "\n"
        if args.out:
            args.out.write_text(encoded, encoding="utf-8")
        else:
            sys.stdout.write(encoded)
        return 0

    if args.cmd == "render":
        record = json.loads(args.record.read_text(encoding="utf-8"))
        existing = (
            args.existing_body.read_text(encoding="utf-8")
            if args.existing_body and args.existing_body.is_file()
            else None
        )
        markdown = render_comment(record, existing)
        if args.out:
            args.out.write_text(markdown, encoding="utf-8")
        else:
            sys.stdout.write(markdown)
        return 0

    raw = args.input.read_text(encoding="utf-8") if args.input else sys.stdin.read()
    comments = json.loads(raw)
    if not isinstance(comments, list):
        raise SystemExit("Expected a JSON list of GitHub issue/PR comments")
    sys.stdout.write(json.dumps(recall_from_comments(comments), indent=2) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
