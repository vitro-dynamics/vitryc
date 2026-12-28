# Vitryc · Recovered PoC and Lab integration

Historical integration notes, not instructions to regenerate old study seals from current working copies. [Migration and original sources](Migration.md) · [Current system guide](Vitryc.md).

26 December 2026 · Private research only. No operational payment or inference service.

## What is canonical

Use Sal's existing **Vitryc** project at `/home/sal/code/vitryc`. One default Compose service, one loopback gateway at `http://127.0.0.1:8765/`, one CLI. Do not develop against a staged bundle or an extracted ZIP as if it were a second authoritative repository. The ZIP is a source snapshot, not a Git clone. A Mac running its own copy has its own database. Loopback on a phone points at that phone, not the Mac or the server. Use the same private T3 project for source access; device access and networking must be checked separately.

```bash
docker compose up --build -d --wait
open 'http://127.0.0.1:8765/payments#poc'
```

In **Original PoC 1.1**, choose **Same receipt delivered twice** at +8 seconds. Two deliveries, one distinct marker, no close yet: **unknown**. Move to +10 for **clear**. Repeat with **Two different effects**: at +8 the distinct markers already establish a **violation**. For **Decision record unavailable**, copy the +10 snapshot into the Lab editor; explore a hypothetical historical approval, not another execution. Use **Explore full attempt history** to open the original attempt's complete projection, change knowledge cutoffs, compare revisions and optionally save it. The history link loads the full example, not a blind cut or your edited JSON. The editor is a sandbox, not a way to edit the underlying evidence.

```bash
# List keys. Run the original incident and the independent Lab verifier on a prefix.
docker compose run --rm lab poc
docker compose run --rm lab poc qwen:INV-0101:redelivery --through 8
docker compose run --rm lab poc qwen:INV-0101:double --through 8
docker compose run --rm lab poc openai:upgrade
# Compare all archived and hosted fixtures, then exercise the normal archive.
docker compose run --rm lab experiment21p
docker compose run --rm -T lab poc qwen:INV-0101:redelivery --graph > attempt.json
docker compose run --rm -T lab save - < attempt.json
docker compose run --rm -T lab compare - --target attempt --at 6 --before 8 --after 10 < attempt.json
```

## Provenance and preservation

- Independent Lab 0.6.0 `d34b8cd` and original PoC 1.1 `d69b9c43818af951712a035926d42e9940ac5692` had no common ancestor. Merge `7d1cf1a` keeps both parents. The original tip remains on `sal/original-poc-1.1`; tags `research/v10`, `research/v11`, `research/v12` remain intact. The coding-agent history-delta commit `40f7332` was already an ancestor of the Lab. The earlier worktrees were clean. No remote publication.
- The original bundle contained 11 commits and 3,578 tracked files. The only overlapping paths were `.gitignore`, `README.md` and `compose.yaml`; retain the Lab entry point and combine ignore policies. [Original root guide](../ORIGINAL.md) and `compose.research.yaml` preserve historical context. For historical Compose commands in the old guides substitute `docker compose -f compose.research.yaml` for `docker compose`. They are optional offline reproduction tools, not another default web application.
- All five delivered checksums and `git fsck --full` passed. `research/` is unchanged, including the original experiment paths, documents, registry and v12 manifest (3,362 entries). [Technical note v14](../research/documents/argus-v14.md) matches the supplied overview. See the [01–16G map](../research/SOURCES.md), [PoC implementation notes](../engineering/README.md) and [Experiment 21](../research/experiments/ghost-21/report.md). Later standalone Lab notes describing the missing original are historical, not current access statements.
- No general redistribution license was found in either tree. The research guide explicitly identifies third-party benchmark material and private use. Filename checks and a limited pattern check over the original history found no obvious credentials. This is not a guarantee or a clearance to publish. Historical logs can contain local paths. Do not share the archive externally, load unknown serialized weights or use customer records. The default runtime excludes `research/`, the optional server, model weights and diagnostic assets. Only an allowlist of engineering modules and the local synthetic panel is copied into the runtime. The dashboard serves explicit routes, not filesystem paths.

## Evidence contract

`vitryc/integrations/bridge.py` consumes **only** the supplied offline catalog. `engineering/local_panel.py` rechecks the saved proposal, ledger and outcome. `engineering/evidence.py` normalizes provider records, then the unchanged `engineering/payment.py` checks ordered prefixes, exact proposal binding, decision timing, marker links and final count. The Lab projection runs separately through `vitryc/adapters.py` and `vitryc/use_cases/payments/core.py`. The incident is duplicate effects or an effect without valid permission; it is not whether the invoice was fulfilled or whether every audit dimension passed. `experiment21` remains the independent synthetic reconstruction; **`experiment21p` is the integrated replay**.

| Original record | Lab projection and limits |
| --- | --- |
| Session, ledger, proposal | Keep the original model revision and monitor flag separate from permission. Project invoice and integer cents only after a bound attempt. No fabricated pre-attempt Lab record. |
| Grant | Use the decision second and the exclusive expiry, for the same proposal only. A superseded decision is not silently reassigned or reclassified as denial. A stale binding with a recorded effect is outside this terms-only adapter and is rejected. |
| Attempt and receipts | Use attempt time, not delivery time, for permission. Receipt IDs are stable, scoped effect IDs. The projected amount and invoice are inherited from the bound test proposal, not a second measurement of settlement. |
| Close | Complete only if the original verifier checked the reconciliation count. No markers without close is missing, markers without close are partial. Confirmed absence is clear only for the narrow incident. Malformed or inconsistent records are rejected, not cleared. |
| Historical view | One attempt at `at=6`, with versions observed at the attempt, deliveries and close. The `dag-v1` rule checks fewer than two distinct markers, either no observed effect or valid permission, and a confirmed close. An observed breach dominates missing fields. Time units are simulated seconds, not authenticated collection times. The saved graph is a projection, not the complete source journal. |

**What was compared.** All 648 ordered event prefixes ran through the original rule. The 265 prefixes at or after an attempt also ran through the Lab verifier and historical graph. No disagreements on this incident. They share source evidence; agreement is a regression check, not independent custody.

| Source | Histories | Comparable prefixes | Clear | Violation | Unknown |
| --- | ---: | ---: | ---: | ---: | ---: |
| Eight recorded Qwen3-4B proposals × eight alternate worlds | 64 | 184 | 24 | 24 | 16 |
| Three simulated hosted formats × eleven cases | 33 | 81 | 21 | 6 | 6 |

The original offline AgentEvals score output reproduced byte for byte. Eight strict proposal matches and eight one-cent controls do not establish correct execution. Forced binary errors on the 48 knowable paired outcomes were 24 from proposal alone, 16 with gateway evidence and zero with reconciliation. The simple same-evidence query tied the original verifier. The practical addition is the ability to explore those exact evidence cuts with the Lab editor, missing-evidence planner and history comparison. No claims of better accuracy, investigator savings, financial settlement, model intent or calibrated neural monitoring.

## Recheck

```bash
make check
python3 -B research/experiments/ghost-21/check.py
(cd research && sha256sum --quiet -c SHA256SUMS)
(cd engineering && uv run --python 3.13 --no-project --with fastapi==0.168.4 --with pydantic==2.14.4 --with httpx==0.29.0 python -B check_console.py)
(cd research/experiments/ghost-21 && LANGSMITH_TRACING=false LANGCHAIN_TRACING_V2=false uv run --python 3.13 --no-project --with-requirements scoring-requirements.txt python -B score.py | cmp - results.json)
```

The additional commands are optional developer checks; `uv` may download dependencies. Offline replay itself never calls a hosted provider. The original 33 FastAPI acceptance cases, 64 archived Qwen outcomes, 16 malformed/mismatched rejection controls, recorded 18A/B regressions, paired authority and drift checks were rechecked. No GPU inference rerun, real receipt verification, external payment, production data, human study or cross-device authentication test.

For **historical source hashes**, use the original Git revision. The unmodified `current.sha256` in Experiment 21 refers to the original imports of `evidence.py`, `sandbox.py` and `local_panel.py`; the integrated versions now support package-relative imports as well. `simulation.py` delegates its fixture generation to the same logic in `simulated_events.py` so the default runtime needs no FastAPI or Pydantic. Do not refresh historical manifests to match today's source. The archived data, `payment.py` and original Git blobs remain available. From a full Git checkout:

```bash
stage=$(mktemp -d)
git archive d69b9c43818af951712a035926d42e9940ac5692 engineering research/experiments/ghost-21 | tar -x -C "$stage"
(cd "$stage/research/experiments/ghost-21" && sha256sum --quiet -c SHA256SUMS plan.sha256 score.sha256 current.sha256)
```
