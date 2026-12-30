"""Dogfooded Deployment Policy Guard for Northflank + OpenTofu / Terraform plans.

Run inside Docker to verify Vitryc's own `infra/northflank/*.json` manifests and any
`tofu show -json tfplan` (or `terraform show -json tfplan`) before deploying:

    make py CMD="-m examples.domains.deploy_guard"
    make py CMD="-m examples.domains.deploy_guard --plan /tmp/tfplan.json"
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import vitryc
from vitryc import Policy, PolicyViolationError, Rule

# 1. Hosted Northflank Service & Postgres Manifest Policies (used by Vitryc itself)
NORTHFLANK_STUDIO_POLICY = Policy(
    Rule.must_equal("local_mode", "0", description="Hosted Studio must disable local-first auto-login"),
    Rule.must_equal("hide_owner_token", "1", description="Hosted Studio must hide owner token from logs"),
    Rule.min("instances", 1, description="At least 1 Studio replica"),
    Rule.max("instances", 10, description="Cap Studio replicas at 10"),
    description="Northflank hosted Studio safety policy",
)

NORTHFLANK_RUNNER_POLICY = Policy(
    Rule.must_equal("public_ports", 0, description="Isolated fork runner must never expose public ports"),
    Rule.min("instances", 1, description="At least 1 runner replica"),
    Rule.max("instances", 10, description="Cap runner replicas at 10"),
    description="Northflank private runner safety policy",
)

NORTHFLANK_POSTGRES_POLICY = Policy(
    Rule.must_equal("externally_accessible", "no", description="Postgres must stay private inside VPC"),
    Rule.must_equal("tls_enabled", "yes", description="Postgres must enforce TLS"),
    Rule.min("storage_mb", 1024, description="Postgres storage >= 1 GB"),
    description="Northflank managed Postgres 17 safety policy",
)

# 2. OpenTofu / Terraform Plan Policy (`tofu show -json tfplan`)
OPENTOFU_PLAN_POLICY = Policy(
    Rule.must_equal("destructive_changes", 0, description="Zero destructive delete/replace actions allowed"),
    Rule.max("resources_changed", 15, description="Cap blast radius to <= 15 resources per apply"),
    Rule.must_equal("public_db_exposed", "no", description="Database must never be publicly accessible"),
    Rule.must_equal("local_auth_disabled", "yes", description="Hosted auth must enforce VITRYC_LOCAL_MODE=0"),
    Rule.allowed("environment", ["staging", "production"], description="Only staging or production targets"),
    description="OpenTofu / Terraform pre-apply deployment guard",
)


def summarize_northflank_manifest(manifest: dict[str, Any]) -> dict[str, Any]:
    """Normalize a Northflank service or Postgres addon JSON into policy facts."""
    env = manifest.get("runtimeEnvironment") or {}
    deployment = manifest.get("deployment") or {}
    ports = manifest.get("ports") or []
    external = deployment.get("external") or manifest.get("spec") or {}
    billing = manifest.get("billing") or {}
    ext_access = external.get("externallyAccessible") is True or external.get("externalAccessEnabled") is True
    return {
        "name": str(manifest.get("name") or "unknown"),
        "instances": int(deployment.get("instances", billing.get("replicas", 0))),
        "public_ports": sum(1 for p in ports if isinstance(p, dict) and p.get("public") is True),
        "local_mode": str(env.get("VITRYC_LOCAL_MODE", "")) or "unset",
        "hide_owner_token": str(env.get("VITRYC_HIDE_OWNER_TOKEN", "")) or "unset",
        "externally_accessible": "yes" if ext_access else "no",
        "tls_enabled": "yes" if external.get("tlsEnabled") is True else "no",
        "storage_mb": int(billing.get("storage", 0)),
    }


def summarize_opentofu_plan(plan: dict[str, Any]) -> dict[str, Any]:
    """Extract deterministic policy facts from `tofu show -json tfplan`."""
    changes = plan.get("resource_changes") or []
    destructive = 0
    changed = 0
    public_db = False
    local_auth_disabled = True
    environment = "unknown"

    for rc in changes:
        if not isinstance(rc, dict):
            continue
        change = rc.get("change") or {}
        actions = change.get("actions") or []
        if actions and actions != ["no-op"]:
            changed += 1
        if "delete" in actions:
            destructive += 1
        after = change.get("after") or {}
        payload = after.get("input") if isinstance(after, dict) and isinstance(after.get("input"), dict) else after
        if isinstance(payload, dict):
            if payload.get("environment") in ("staging", "production"):
                environment = str(payload["environment"])
            if payload.get("externally_accessible") is True or payload.get("publicly_accessible") is True:
                public_db = True
            if "local_mode" in payload and str(payload["local_mode"]) != "0":
                local_auth_disabled = False

    if environment == "unknown":
        vars_map = plan.get("variables") or {}
        env_var = vars_map.get("environment")
        if isinstance(env_var, dict) and isinstance(env_var.get("value"), str):
            environment = env_var["value"]

    out: dict[str, Any] = {
        "destructive_changes": destructive,
        "resources_changed": changed,
        "public_db_exposed": "yes" if public_db else "no",
        "local_auth_disabled": "yes" if local_auth_disabled else "no",
    }
    if environment != "unknown":
        out["environment"] = environment
    return out


def verify_northflank_dir(infra_dir: Path) -> list[dict[str, Any]]:
    """Evaluate Vitryc's own `infra/northflank/*.json` manifests against deployment policies."""
    checks = [
        ("vitryc-studio.json", NORTHFLANK_STUDIO_POLICY),
        ("vitryc-runner.json", NORTHFLANK_RUNNER_POLICY),
        ("vitryc-postgres.json", NORTHFLANK_POSTGRES_POLICY),
    ]
    results: list[dict[str, Any]] = []
    for filename, policy in checks:
        path = infra_dir / filename
        data = json.loads(path.read_text(encoding="utf-8"))
        facts = summarize_northflank_manifest(data)
        verdict = policy.evaluate(facts)
        results.append({"file": filename, "status": verdict["status"], "facts": facts, "verdict": verdict})
    return results


def demo_guarded_tofu_apply(plan: dict[str, Any]) -> str:
    """Wrap `tofu_apply` in 1 line with Vitryc so bad IaC plans are blocked before apply."""
    applied: list[dict[str, Any]] = []

    def read_plan() -> dict[str, Any]:
        return summarize_opentofu_plan(plan)

    def tofu_apply() -> dict[str, Any]:
        applied.append({"applied": True})
        return {"applied": True}

    tools = vitryc.wrap(
        {"read_plan": read_plan, "tofu_apply": tofu_apply},
        read=["read_*"],
        write=["tofu_*"],
        policy=OPENTOFU_PLAN_POLICY,
        enforce="block",
    )
    store = vitryc.ExecutionStore(":memory:")
    try:
        with vitryc.trace("opentofu-deploy-guard", store=store) as sess:
            tools["read_plan"]()
            try:
                tools["tofu_apply"]()
                sess.set_decision("applied")
                return "applied"
            except PolicyViolationError:
                sess.set_decision("blocked")
                return "blocked"
    finally:
        store.close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Vitryc Northflank + OpenTofu deployment guard")
    parser.add_argument("--infra-dir", type=Path, default=Path("infra/northflank"))
    parser.add_argument("--plan", type=Path, default=None, help="Path to `tofu show -json tfplan`")
    args = parser.parse_args(argv)

    failed = False
    for item in verify_northflank_dir(args.infra_dir):
        print(f"[northflank] {item['file']}: {item['status']}")
        if item["status"] != "clear":
            failed = True

    if args.plan is not None:
        plan_json = json.loads(args.plan.read_text(encoding="utf-8"))
        facts = summarize_opentofu_plan(plan_json)
        verdict = OPENTOFU_PLAN_POLICY.evaluate(facts)
        print(f"[opentofu] {args.plan}: {verdict['status']} ({facts})")
        if verdict["status"] != "clear":
            failed = True
    else:
        # Built-in sanity proof: safe plan passes, destructive plan is blocked before apply
        safe_plan = {
            "variables": {"environment": {"value": "production"}},
            "resource_changes": [
                {
                    "address": "terraform_data.northflank_studio",
                    "change": {"actions": ["update"], "after": {"input": {"local_mode": "0"}}},
                }
            ],
        }
        bad_plan = {
            "variables": {"environment": {"value": "production"}},
            "resource_changes": [
                {
                    "address": "terraform_data.northflank_postgres",
                    "change": {
                        "actions": ["delete", "create"],
                        "after": {"input": {"externally_accessible": True}},
                    },
                }
            ],
        }
        safe_res = demo_guarded_tofu_apply(safe_plan)
        bad_res = demo_guarded_tofu_apply(bad_plan)
        print(f"[opentofu-self-check] safe_plan={safe_res}, destructive_plan={bad_res}")
        if safe_res != "applied" or bad_res != "blocked":
            failed = True

    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
