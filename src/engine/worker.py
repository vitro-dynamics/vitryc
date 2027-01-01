"""Bounded JSON-RPC stdio worker exposing the zero-dep Vitryc Python engine to TypeScript/Node.

Protocol (newline-delimited JSON on stdin -> single JSON line on stdout):
  Request:  {"op": "list_runs" | "get_run" | "fork_run" | "compare_runs" | "health", "db": "...", ...}
  Response: {"ok": true, "result": ...} | {"ok": false, "error": "...", "code": "..."}

Uses only Python stdlib + vitryc core. Fork executions keep ``allow_side_effects=False``
by default and reuse Vitryc's process-isolated fork guard.
"""

from __future__ import annotations

from importlib.util import find_spec
import json
from pathlib import Path
import sys
from typing import Any

from vitryc.execution import RUNNERS, ExecutionStore, compare_runs
from vitryc.execution_store import is_postgres_dsn, test_postgres_connection
from vitryc.fork_guard import ForkUnavailable
from vitryc.sdk._audit_common import resolve_runner
from vitryc.sdk.attribution import attribute_action
from vitryc.sdk.evidence_audit import build_audit_report, ranked_context_audit, tool_robustness_audit
from vitryc.sdk.suggest import auto_localize, suggest_fixes


def _ensure_builtin_runners() -> None:
    if find_spec("src.studio.api.devtools") is not None:
        import src.studio.api.devtools  # noqa: F401
    if find_spec("examples.registry_agent") is not None:
        from examples import registry_agent

        if RUNNERS.get("release-check") is None:
            RUNNERS.register("release-check", registry_agent.run)
    if find_spec("examples.stress_chain") is not None:
        import examples.stress_chain  # noqa: F401


def _serialize_suggestion(item: dict[str, Any]) -> dict[str, Any]:
    return {
        "span_id": item["span_id"],
        "seq": item["seq"],
        "name": item["name"],
        "kind": item["kind"],
        "effect": item["effect"],
        "score": item["score"],
        "reasons": list(item.get("reasons", [])),
        "currentOutputJson": (
            json.dumps(item["current_output"]) if item.get("current_output") is not None else None
        ),
        "suggestedOverrideJson": (
            json.dumps(item["suggested_override"])
            if item.get("suggested_override") is not None
            else None
        ),
    }


def _serialize_span(s: dict[str, Any]) -> dict[str, Any]:
    return {
        **s,
        "inputJson": json.dumps(s.get("input")) if s.get("input") is not None else None,
        "outputJson": json.dumps(s.get("output")) if s.get("output") is not None else None,
        "contextJson": json.dumps(s.get("context")) if s.get("context") is not None else None,
    }


def _serialize_run(r: dict[str, Any]) -> dict[str, Any]:
    spans = [_serialize_span(s) for s in r.get("spans", [])]
    return {
        **r,
        "mode": r.get("mode", "recorded"),
        "span_count": r.get("span_count", len(spans)),
        "decisionJson": json.dumps(r.get("decision")) if r.get("decision") is not None else None,
        "evidenceJson": json.dumps(r.get("evidence")) if r.get("evidence") is not None else None,
        "overridesJson": json.dumps(r.get("overrides", {})),
        "spans": spans,
    }


def _serialize_comparison(c: dict[str, Any]) -> dict[str, Any]:
    return {
        **c,
        "mode": c.get("mode", "reexecution"),
        "summaryJson": json.dumps(c["summary"]),
        "stepsJson": json.dumps(c["steps"]),
    }


def handle_request(req: dict[str, Any]) -> dict[str, Any]:
    op = req.get("op")
    if op == "health":
        return {"ok": True, "result": {"engine": "vitryc", "status": "ready"}}

    if op == "list_contracts":
        from vitryc.rules import contracts

        return {"ok": True, "result": contracts.catalog()}

    if op == "list_domains":
        from examples.domains.catalog import TEN_DOMAINS

        return {
            "ok": True,
            "result": [
                {
                    "id": d.id,
                    "industry": d.industry,
                    "title": d.title,
                    "policyDescription": d.policy.description,
                    "writeTool": d.write_tool,
                    "evidenceSource": d.evidence_source,
                }
                for d in TEN_DOMAINS
            ],
        }

    if op == "test_db":
        dsn = req.get("dsn")
        if not isinstance(dsn, str) or not dsn.strip():
            return {"ok": False, "code": "BAD_INPUT", "error": "Missing postgresql:// connection URL"}
        try:
            probe = test_postgres_connection(dsn.strip())
            return {
                "ok": True,
                "result": {
                    "ok": probe["ok"],
                    "backend": probe["backend"],
                    "targetRedacted": probe["target_redacted"],
                    "database": probe["database"],
                    "serverVersion": probe["server_version"],
                    "walLevel": probe["wal_level"],
                    "electricReady": probe["electric_ready"],
                    "latencyMs": probe["latency_ms"],
                },
            }
        except Exception as exc:
            return {"ok": False, "code": "DB_ERROR", "error": str(exc)}

    db_raw = req.get("db")
    if not isinstance(db_raw, str) or not db_raw.strip():
        return {"ok": False, "code": "BAD_INPUT", "error": "Missing db path or postgresql:// URL"}
    db_target: str | Path = (
        db_raw.strip() if is_postgres_dsn(db_raw) else Path(db_raw).expanduser().resolve()
    )
    org_raw = req.get("organizationId")
    organization_id = str(org_raw).strip() if isinstance(org_raw, str) and org_raw.strip() else "default"
    alias_raw = req.get("aliasOrganizationIds")
    alias_org_ids = (
        [str(item).strip() for item in alias_raw if isinstance(item, str) and item.strip()]
        if isinstance(alias_raw, list)
        else []
    )
    store = ExecutionStore(
        db_target,
        organization_id=organization_id,
        alias_organization_ids=alias_org_ids,
    )
    try:
        if op == "db_status":
            info = store.info()
            return {
                "ok": True,
                "result": {
                    "backend": info["backend"],
                    "targetRedacted": info["target_redacted"],
                    "schemaVersion": info["schema_version"],
                    "runCount": info["run_count"],
                    "projectId": info["project_id"],
                },
            }

        if op == "seed_sample_run":
            _ensure_builtin_runners()
            from examples import registry_agent

            registry_agent.record(store)
            recent = store.list_runs(limit=1)
            if not recent:
                return {"ok": False, "code": "SEED_FAILED", "error": "Failed to record sample run"}
            found = store.get_run(str(recent[0]["id"]))
            if found is None:
                return {"ok": False, "code": "SEED_FAILED", "error": "Sample run not found after seed"}
            return {"ok": True, "result": _serialize_run(found.to_dict())}

        if op == "prune_runs":
            days = int(req.get("retentionDays", 90))
            deleted = store.prune_runs(days)
            return {"ok": True, "result": {"deleted": deleted, "retentionDays": max(1, days)}}

        if op == "delete_run":
            run_id = req.get("runId")
            if not isinstance(run_id, str) or not run_id:
                return {"ok": False, "code": "BAD_INPUT", "error": "Missing runId"}
            include_forks = bool(req.get("includeForks", True))
            deleted = store.delete_run(run_id, include_forks=include_forks)
            return {"ok": True, "result": {"deleted": deleted}}

        if op == "delete_forks":
            parent_run_id = req.get("parentRunId")
            if not isinstance(parent_run_id, str) or not parent_run_id:
                return {"ok": False, "code": "BAD_INPUT", "error": "Missing parentRunId"}
            deleted = store.delete_forks(parent_run_id)
            return {"ok": True, "result": {"deleted": deleted}}

        if op == "record_ci_run":
            from datetime import datetime, timezone
            from uuid import uuid4
            from vitryc.execution import RunRecord, SpanRecord

            record = req.get("record")
            if not isinstance(record, dict):
                return {"ok": False, "code": "BAD_INPUT", "error": "Missing CI record payload"}
            repo = str(record.get("repository") or "github-actions")
            commit = str(record.get("commit") or "head")
            sha_short = commit[:7]
            pr_num = record.get("pr")
            pr_suffix = f"PR #{pr_num}" if pr_num else "main"
            all_passed = bool(record.get("all_passed", False))
            raw_policies = record.get("policies") if isinstance(record.get("policies"), list) else []
            now = datetime.now(timezone.utc).isoformat()
            run_id = f"ci-{uuid4().hex[:24]}"
            spans: list[SpanRecord] = []
            if raw_policies:
                for idx, pol in enumerate(raw_policies):
                    if not isinstance(pol, dict):
                        continue
                    pol_passed = bool(pol.get("passed", False))
                    spans.append(
                        SpanRecord(
                            id=f"{run_id}-sp-{idx}",
                            run_id=run_id,
                            seq=idx,
                            parent_id=None,
                            name=str(pol.get("id") or f"policy-{idx}"),
                            kind="evidence",
                            effect="read",
                            status="ok" if pol_passed else "error",
                            model=None,
                            input={
                                "repository": repo,
                                "commit": commit,
                                "pr": pr_num,
                                "policy": str(pol.get("id") or ""),
                            },
                            output={
                                "passed": pol_passed,
                                "summary": str(pol.get("summary") or pol.get("status") or ("passed" if pol_passed else "violation")),
                                "live_writes": 0,
                            },
                            context=None,
                            error=None if pol_passed else str(pol.get("summary") or "Policy check failed"),
                            input_tokens=int(pol.get("input_tokens") or 0),
                            output_tokens=int(pol.get("output_tokens") or 0),
                            latency_ms=float(pol.get("latency_ms") or 0.0),
                            created_at=now,
                        )
                    )
            if not spans:
                spans.append(
                    SpanRecord(
                        id=f"{run_id}-sp-0",
                        run_id=run_id,
                        seq=0,
                        parent_id=None,
                        name="vitryc.verify",
                        kind="evidence",
                        effect="read",
                        status="ok" if all_passed else "error",
                        model=None,
                        input={"repository": repo, "commit": commit, "pr": pr_num},
                        output={"passed": all_passed, "live_writes": 0},
                        context=None,
                        error=None if all_passed else "CI verification failed",
                        input_tokens=0,
                        output_tokens=0,
                        latency_ms=0.0,
                        created_at=now,
                    )
                )
            ci_run = RunRecord(
                id=run_id,
                name=f"{repo} {pr_suffix} ({sha_short})",
                mode="recorded",
                status="ok" if all_passed else "error",
                evidence_status="clear" if all_passed else "violation",
                evidence={
                    "source": "github-actions",
                    "repository": repo,
                    "commit": commit,
                    "pr": pr_num,
                    "all_passed": all_passed,
                    "live_writes": 0,
                },
                metadata={
                    "source": "github-actions",
                    "repository": repo,
                    "commit": commit,
                    "pr": pr_num,
                },
                started_at=now,
                finished_at=now,
                latency_ms=round(sum(s.latency_ms for s in spans), 3),
                input_tokens=sum(s.input_tokens for s in spans),
                output_tokens=sum(s.output_tokens for s in spans),
                decision="pass" if all_passed else "block",
                spans=spans,
            )
            store.save_run(ci_run)
            return {"ok": True, "result": _serialize_run(ci_run.to_dict())}

        if op == "list_runs":
            rows = store.list_runs()
            return {"ok": True, "result": [_serialize_run({**row, "spans": []}) for row in rows]}

        if op == "get_run":
            run_id = req.get("id")
            if not isinstance(run_id, str) or not run_id:
                return {"ok": False, "code": "BAD_INPUT", "error": "Missing run id"}
            found = store.get_run(run_id)
            if found is None:
                return {"ok": False, "code": "NOT_FOUND", "error": f"Unknown run: {run_id}"}
            return {"ok": True, "result": _serialize_run(found.to_dict())}

        if op == "compare_runs":
            left = store.get_run(str(req.get("original", "")))
            right = store.get_run(str(req.get("experiment", "")))
            if left is None or right is None:
                return {"ok": False, "code": "NOT_FOUND", "error": "Run not found"}
            return {"ok": True, "result": _serialize_comparison(compare_runs(left, right))}

        if op == "suggest_fixes":
            run_id = req.get("runId")
            if not isinstance(run_id, str) or not run_id:
                return {"ok": False, "code": "BAD_INPUT", "error": "Missing runId"}
            found = store.get_run(run_id)
            if found is None:
                return {"ok": False, "code": "NOT_FOUND", "error": f"Unknown run: {run_id}"}
            limit = int(req.get("limit", 5))
            return {
                "ok": True,
                "result": [_serialize_suggestion(s) for s in suggest_fixes(found, limit=limit)],
            }

        if op == "audit_run":
            run_id = req.get("runId")
            if not isinstance(run_id, str) or not run_id:
                return {"ok": False, "code": "BAD_INPUT", "error": "Missing runId"}
            found = store.get_run(run_id)
            if found is None:
                return {"ok": False, "code": "NOT_FOUND", "error": f"Unknown run: {run_id}"}
            return {
                "ok": True,
                "result": json.dumps(build_audit_report(found)),
            }

        if op == "attribute_run":
            _ensure_builtin_runners()
            run_id = req.get("runId")
            if not isinstance(run_id, str) or not run_id:
                return {"ok": False, "code": "BAD_INPUT", "error": "Missing runId"}
            found = store.get_run(run_id)
            if found is None:
                return {"ok": False, "code": "NOT_FOUND", "error": f"Unknown run: {run_id}"}
            runner_name, runner = resolve_runner(found, RUNNERS)
            if runner is None:
                raise ForkUnavailable(
                    f"No registered runner for '{runner_name}'; showing structural Stage 1→2 attribution only."
                )
            attr = attribute_action(
                found,
                store=store,
                agent_fn=runner,
                run_counterfactuals=True,
                interactions=bool(req.get("interactions", False)),
            )
            return {"ok": True, "result": json.dumps(attr)}

        if op == "run_tool_robustness_audit":
            _ensure_builtin_runners()
            run_id = req.get("runId")
            if not isinstance(run_id, str) or not run_id:
                return {"ok": False, "code": "BAD_INPUT", "error": "Missing runId"}
            found = store.get_run(run_id)
            if found is None:
                return {"ok": False, "code": "NOT_FOUND", "error": f"Unknown run: {run_id}"}
            span_id = req.get("spanId")
            _, runner = resolve_runner(found, RUNNERS)
            report = tool_robustness_audit(
                store,
                run_id,
                span_id=str(span_id) if isinstance(span_id, str) and span_id else None,
                agent_fn=runner,
            )
            return {"ok": True, "result": json.dumps(report)}

        if op == "run_context_audit":
            _ensure_builtin_runners()
            run_id = req.get("runId")
            if not isinstance(run_id, str) or not run_id:
                return {"ok": False, "code": "BAD_INPUT", "error": "Missing runId"}
            found = store.get_run(run_id)
            if found is None:
                return {"ok": False, "code": "NOT_FOUND", "error": f"Unknown run: {run_id}"}
            span_id = req.get("spanId")
            _, runner = resolve_runner(found, RUNNERS)
            report = ranked_context_audit(
                store,
                run_id,
                span_id=str(span_id) if isinstance(span_id, str) and span_id else None,
                agent_fn=runner,
            )
            return {"ok": True, "result": json.dumps(report)}

        if op == "auto_localize":
            _ensure_builtin_runners()
            run_id = req.get("runId")
            if not isinstance(run_id, str) or not run_id:
                return {"ok": False, "code": "BAD_INPUT", "error": "Missing runId"}
            found = store.get_run(run_id)
            if found is None:
                return {"ok": False, "code": "NOT_FOUND", "error": f"Unknown run: {run_id}"}
            runner_name, runner = resolve_runner(found, RUNNERS)
            if runner is None:
                raise ForkUnavailable(
                    f"No registered runner for '{runner_name}'; cannot run guarded auto-localization."
                )
            max_candidates = int(req.get("maxCandidates", 3))
            loc = auto_localize(
                store,
                run_id,
                agent_fn=runner,
                max_candidates=max(1, min(max_candidates, 6)),
            )
            return {
                "ok": True,
                "result": {
                    "run_id": loc["run_id"],
                    "span_count": loc["span_count"],
                    "suspects": [_serialize_suggestion(s) for s in loc["suspects"]],
                    "tested": loc["tested"],
                    "confirmed": loc["confirmed"],
                },
            }

        if op == "fork_run":
            _ensure_builtin_runners()
            from src.studio.api import devtools

            run_id = req.get("runId")
            from_span = req.get("fromSpan")
            overrides_raw = req.get("overridesJson", "{}")
            allow_side_effects = req.get("allowSideEffects", False)
            if type(allow_side_effects) is not bool:
                return {
                    "ok": False,
                    "code": "BAD_INPUT",
                    "error": "allowSideEffects must be a boolean",
                }
            overrides = json.loads(overrides_raw) if isinstance(overrides_raw, str) else overrides_raw
            if not isinstance(overrides, dict):
                return {"ok": False, "code": "BAD_INPUT", "error": "overridesJson must be a JSON object"}
            body: dict[str, Any] = {
                "from_span": from_span,
                "overrides": overrides,
                "allow_side_effects": allow_side_effects,
            }
            if isinstance(req.get("name"), str) and req["name"].strip():
                body["name"] = req["name"]
            res = devtools.fork_stored_run(store, str(run_id), body)
            return {
                "ok": True,
                "result": {
                    "run": _serialize_run(res["run"]),
                    "comparison": _serialize_comparison(res["comparison"]),
                },
            }

        return {"ok": False, "code": "UNKNOWN_OP", "error": f"Unsupported op: {op}"}
    except KeyError as exc:
        return {"ok": False, "code": "NOT_FOUND", "error": str(exc)}
    except ForkUnavailable as exc:
        return {"ok": False, "code": "FORK_UNAVAILABLE", "error": str(exc)}
    except (ValueError, TypeError, json.JSONDecodeError) as exc:
        return {"ok": False, "code": "BAD_INPUT", "error": str(exc)}
    finally:
        store.close()


def _serve_stdio() -> int:
    """Persistent NDJSON stdio worker loop (avoids cold Python startup per GraphQL call)."""
    _ensure_builtin_runners()
    for line in sys.stdin:
        raw = line.strip()
        if not raw:
            continue
        try:
            req = json.loads(raw)
            if not isinstance(req, dict):
                raise ValueError("Expected JSON object")
        except Exception as exc:
            resp: dict[str, Any] = {"ok": False, "code": "BAD_INPUT", "error": str(exc)}
        else:
            resp = handle_request(req)
        sys.stdout.write(json.dumps(resp, separators=(",", ":")) + "\n")
        sys.stdout.flush()
    return 0


def main() -> int:
    if "--serve" in sys.argv[1:]:
        return _serve_stdio()
    raw = sys.stdin.read().strip()
    if not raw:
        print(json.dumps({"ok": False, "code": "BAD_INPUT", "error": "Empty request"}))
        return 1
    try:
        req = json.loads(raw)
        if not isinstance(req, dict):
            raise ValueError("Expected JSON object")
    except Exception as exc:
        print(json.dumps({"ok": False, "code": "BAD_INPUT", "error": str(exc)}))
        return 1
    resp = handle_request(req)
    print(json.dumps(resp, separators=(",", ":")))
    return 0 if resp.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
