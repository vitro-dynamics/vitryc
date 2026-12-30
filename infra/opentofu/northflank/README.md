# OpenTofu (Preferred) / Terraform IaC for Northflank

This directory wraps the canonical Northflank manifests in [`infra/northflank/`](../../northflank/) in standard **OpenTofu 1.8+** HCL (also Terraform 1.8+ compatible) with built-in Vitryc deployment policy gating.

## Workflow (Gate Every `tofu apply` with Vitryc)

```sh
cd infra/opentofu/northflank
tofu init
tofu plan -out=tfplan
tofu show -json tfplan > /tmp/tfplan.json

# Verify the plan deterministically inside Docker BEFORE applying
cd ../../..
make py CMD="-m examples.domains.deploy_guard --plan /tmp/tfplan.json"

# Only after Vitryc returns CLEAR:
cd infra/opentofu/northflank
tofu apply tfplan
```

## What Vitryc Checks on Every Plan & Manifest
- **Zero destructive changes** (`destructive_changes == 0`) on stateful/protected resources (`northflank_postgres` has `prevent_destroy = true`).
- **Private Postgres & Private Runner** (`public_db_exposed == "no"`, `runner_public_ports == 0`).
- **Strict Hosted Auth** (`VITRYC_LOCAL_MODE == "0"` and `VITRYC_HIDE_OWNER_TOKEN == "1"`).
- **Bounded Blast Radius** (`resources_changed <= 15`, `1 <= instances <= 10`, allowed regions `us-central`, `us-east`, `eu-west`).
