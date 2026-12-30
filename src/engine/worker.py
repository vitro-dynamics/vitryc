"""Bounded JSON-RPC stdio worker exposing the zero-dep Vitryc Python engine to TypeScript/Node.

Protocol (newline-delimited JSON on stdin -> single JSON line on stdout):
  Request:  {"op": "list_runs" | "get_run" | "fork_run" | "compare_runs" | "health", "db": "...", ...}
  Response: {"ok": true, "result": ...} | {"ok": false, "error": "...", "code": "..."}

Uses only Python stdlib + vitryc core. Fork executions keep ``allow_side_effects=False``
by default and reuse Vitryc's process-isolated fork guard.
"""

from __future__ import annotations

import json
from pathlib import Path
import sys
from typing import Any

from vitryc.execution import ExecutionStore, compare_runs
from vitryc.fork_guard import ForkUnavailable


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

    db_raw = req.get("db")
    if not isinstance(db_raw, str) or not db_raw.strip():
        return {"ok": False, "code": "BAD_INPUT", "error": "Missing db path"}
    store = ExecutionStore(Path(db_raw).expanduser().resolve())
    try:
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

        if op == "fork_run":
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


def main() -> int:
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
