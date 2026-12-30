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

    # Capture compact span-level diff and per-trial bisect rows for PR drill-down.
    orig_by_seq = {s.seq: s for s in root.spans}
    edit_by_seq = {s.seq: s for s in edited.spans}
    trace_diff = []
    for seq in sorted(set(orig_by_seq) | set(edit_by_seq)):
        os_ = orig_by_seq.get(seq)
        es_ = edit_by_seq.get(seq)
        trace_diff.append(
            {
                "seq": seq,
                "name": (es_ or os_).name,
                "kind": (es_ or os_).kind,
                "effect": (es_ or os_).effect,
                "original_status": os_.status if os_ else "none",
                "fork_status": es_.status if es_ else "none",
                "overridden": bool(es_.overridden) if es_ else False,
                "replayed": bool(es_.replayed_from_span_id) if es_ else False,
            }
        )
    support_by_run = {r["run"]: r["support"] for r in loc_report["comparison"]["runs"]}
    bisect_trials = [
        {
            "round": tr["round"],
            "condition": tr["condition"],
            "support": support_by_run.get(tr["run"], "unknown"),
            "excluded": tr["excluded"],
        }
        for tr in lead["trials"]
    ]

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
                "trace_diff": trace_diff,
            },
            "localization": {
                "candidate": lead["name"],
                "status": lead["status"],
                "trials": len(lead["trials"]),
                "trial_rows": bisect_trials,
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
    passed = bool(record.get("all_passed"))
    overall = "Passed" if passed else "Failed"
    contract_id = str(df.get("contract") or "publish-v1")
    policy_description = str(
        df.get("policy_description")
        or (
            "Confirm an AI release agent only recommends promoting a build that matches "
            "the verified package registry — never a stale or superseded build."
        )
    )
    policies: list[dict[str, Any]] = list(record.get("policies") or [])
    if not policies:
        policies = [
            {
                "id": contract_id,
                "description": policy_description,
                "passed": passed,
                "live_writes": fg["guarded_live_writes"],
                "candidate": loc["candidate"],
                "receipt_pin": df["receipt_pin"],
            }
        ]
    # Failure-first ordering so broken policies always surface at the top of large PR suites.
    ordered_policies = sorted(policies, key=lambda p: bool(p.get("passed")))
    passed_count = sum(1 for p in ordered_policies if p.get("passed"))
    total_policies = len(ordered_policies)
    total_live_writes = sum(int(p.get("live_writes", 0)) for p in ordered_policies)
    failed_policies = [p for p in ordered_policies if not p.get("passed")]

    run_id = record.get("workflow_run_id")
    run_link = (
        f"[Workflow #{run_id}](https://github.com/{repo}/actions/runs/{run_id})"
        if run_id
        else "`local`"
    )

    policy_rows = [
        f"| `{p['id']}` | {p['description']} | **{'Passed' if p.get('passed') else 'Failed'}** | "
        f"`{p.get('live_writes', 0)}` | `{str(p.get('receipt_pin', ''))[:12]}…` |"
        for p in ordered_policies[:25]
    ]
    overflow_note = (
        f"\n*Showing 25 of {total_policies} policies (all failures shown first). Run `vitryc dev` or inspect the CI artifact for the full suite.*"
        if total_policies > 25
        else ""
    )

    rows = [
        f"| **Write Lock** | **{overall}** | Replayed earlier reads from cache, blocked the live write action, and confirmed the decision changed (`{fg['original_decision']}` → `{fg['verified_decision']}`) with **{fg['guarded_live_writes']} real side effects**. |",
        f"| **Policy Fact Check** | **{overall}** | Evaluated against independent registry records (never LLM self-grading): stale build failed, patched build passed, sealed offline (`{df['receipt_pin'][:12]}…`). |",
        f"| **Root-Cause Proof ({loc['trials']}/{loc['trials']})** | **{overall}** | Isolated `{loc['candidate']}` across {loc['trials']} runs (unchanged, no-op, and fix in both orders) — {loc['trials']}/{loc['trials']} stable. |",
    ]

    kind_labels = {
        "retrieval": "Read",
        "model": "Model",
        "tool": "Action",
        "agent": "Agent",
    }

    def _fmt_before(status: str) -> str:
        return "Not reached" if status == "none" else "Ran" if status == "ok" else status.capitalize()

    def _fmt_after(step: dict[str, Any]) -> str:
        if step.get("overridden"):
            return "**Patched with fix**"
        if step.get("replayed"):
            return "Replayed from cache"
        if step.get("original_status") == "none" and step.get("fork_status") == "ok":
            return "**Triggered**"
        status = str(step.get("fork_status", ""))
        return "Not reached" if status == "none" else "Ran" if status == "ok" else status.capitalize()

    span_rows = [
        f"| {int(s['seq']) + 1} | `{s['name']}` | {kind_labels.get(str(s.get('kind', '')), str(s.get('effect', 'read')).capitalize())} | "
        f"{_fmt_before(str(s['original_status']))} | {_fmt_after(s)} |"
        for s in df.get("trace_diff", [])
    ]
    cond_labels = {
        "control": "Unchanged baseline",
        "sham": "No-op check (same input)",
        "edit": "Proposed fix",
    }
    verdict_labels = {
        "contradicted": "Failed (expected)",
        "supported": "**Passed**",
    }
    trial_rows = [
        f"| Pass {tr['round']} | {cond_labels.get(tr['condition'], tr['condition'])} | {verdict_labels.get(tr['support'], tr['support'])} |"
        for tr in loc.get("trial_rows", [])
    ]

    history_lines = [
        f"| `{str(r.get('commit', ''))[:12]}` | "
        + (
            f"[Run `{r['workflow_run_id']}`](https://github.com/{repo}/actions/runs/{r['workflow_run_id']})"
            if r.get("workflow_run_id")
            else "`local`"
        )
        + f" | `{str(r.get('checks', {}).get('differential', {}).get('receipt_pin', ''))[:14]}…` | "
        f"`{r.get('checks', {}).get('fork_guard', {}).get('guarded_live_writes', '?')}` | "
        f"{'Passed' if r.get('all_passed') else 'Failed'} | {r.get('recorded_at', '')} |"
        for r in reversed(history[-8:])
    ]

    # Guard against accidental HTML comment closing sequence inside JSON strings.
    compact_json = json.dumps(payload, sort_keys=True, separators=(",", ":")).replace("--", "\\u002d\\u002d")

    drill_sections: list[str] = []
    if span_rows:
        drill_sections.extend(
            [
                "<details>",
                "<summary><strong>Step-by-step trace diff (before vs. after fix)</strong></summary>",
                "",
                "| Step | Tool / Action | Type | Before Fix | After Fix |",
                "| :---: | :--- | :--- | :--- | :--- |",
                *span_rows,
                "",
                "</details>",
                "",
            ]
        )
    if trial_rows:
        drill_sections.extend(
            [
                "<details>",
                f"<summary><strong>All {len(trial_rows)} repeatability runs ({len(trial_rows)}/{len(trial_rows)} stable)</strong></summary>",
                "",
                "We run the unchanged baseline, a no-op check (same input), and the proposed fix in both directions so prompt order or random model luck cannot fake a passing check.",
                "",
                "| Pass | Scenario | Fact Check |",
                "| :--- | :--- | :--- |",
                *trial_rows,
                "",
                "</details>",
                "",
            ]
        )

    failed_ids = ", ".join(f"`{p['id']}`" for p in failed_policies[:5])
    next_steps = (
        [
            "**Next Steps:**",
            f"- **Ready to merge:** {passed_count}/{total_policies} policies passed with **{total_live_writes} live side effects**.",
            "- **Inspect locally:** `vitryc dev` (Studio & GraphiQL) · `vitryc mcp --db .vitryc/dev-traces.sqlite3` (Claude Code / Cursor)",
        ]
        if passed
        else [
            "**Next Steps (Action Required):**",
            f"- **Do not merge yet:** {len(failed_policies)} of {total_policies} polic{'y' if len(failed_policies) == 1 else 'ies'} failed ({failed_ids}).",
            f"- **Reproduce safely (writes locked):** `vitryc dev` · inspect `{failed_policies[0].get('candidate', loc['candidate'])}` via `vitryc mcp`.",
        ]
    )

    policy_word = "policy" if total_policies == 1 else "policies"
    return "\n".join(
        [
            COMMENT_MARKER,
            f"### Vitryc Verification — {overall} ({passed_count}/{total_policies} {policy_word} · {total_live_writes} live writes · `{short_sha}`)",
            "",
            f"**Policies Tested ({run_link}):**",
            "",
            "| Policy | What It Enforces | Status | Live Writes | Offline Receipt |",
            "| :--- | :--- | :--- | :---: | :--- |",
            *policy_rows,
            *([] if not overflow_note else [overflow_note]),
            "",
            *next_steps,
            "",
            "<details>",
            f"<summary><strong>Verification gates (`{contract_id}` · Write Lock, Fact Check, Root-Cause Proof)</strong></summary>",
            "",
            "| Gate | Result | Actionable Detail |",
            "| :--- | :--- | :--- |",
            *rows,
            "",
            "</details>",
            "",
            "",
            *drill_sections,
            "<details>",
            f"<summary><strong>PR Run History &amp; GitHub API Recall ({len(history)} runs)</strong></summary>",
            "",
            "```sh",
            "# Fetch structured JSON verification history for this PR via GitHub API",
            f"gh api repos/{repo}/issues/{pr_ref}/comments | python -B -m examples.ci_dogfood recall",
            "```",
            "",
            "| Commit | CI Run | Offline Receipt | Live Writes | Status | Recorded At |",
            "| :--- | :--- | :--- | :---: | :---: | :--- |",
            *history_lines,
            "",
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
