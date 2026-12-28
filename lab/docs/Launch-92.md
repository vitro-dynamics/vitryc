# Vitryc 0.27 RC1 · Open-source and market decision

**Decision, 27 December 2026: prepare an open-source developer preview; do not launch a paid platform, publish this private repository, or allow live enforcement.** Run customer discovery in parallel with rights and distribution review. No customer was contacted, no pilot data obtained or revenue validated, and nothing was published.

## What should we offer?

**Find out what an agent's claim was supported by at the time, and what later contradicted it.** Start with teams operating support agents that issue or explain refunds. The developer integrates; the support quality lead and finance operations owner investigate discrepancies. The product should complement the trace store, not require replacing it. The alternative to beat is the customer's best SQL join, reconciliation report or checklist with the same evidence. A single correct comparison is usually better done with a direct rule; [the latest model screen](Readout-92.md) reinforces that.

Start the demo with an agent telling a customer “we refunded $42.” Our synthetic `refund-dispute` starter reconstructs an approval, matching processor receipt and a later correction to $24. At fixed event time 10, evidence at knowledge times 10, 12, 15 yields **unknown → clear → violation**. Opening the earlier cut still gives clear. It is a demonstration of changes in support, not proof of settlement or of who was at fault. The fixture uses one order and one amount; it is not a production connector. [Try the private package](../release/core/README.md).

Open the replay engine, policies, portable verifier, task journal, CI checks, SDK, CLI and offline report template together. Keep research logs, weights, team history and all customer data out. Earn revenue first from fixed-scope integration and measured review pilots; only build managed connectors, hosted review queues, SSO, retention management and paid support if buyers actually need them. Do not charge for the ability to verify one's own evidence. Do not build a cloud service, PostgreSQL backend, proprietary training platform or enterprise control plane before a buyer requires it.

## Evidence and competition

These are primary vendor descriptions checked on the decision date, not head-to-head tests or independent market sizing.

| Substitute | Capability already available | Implication |
|---|---|---|
| [Promptfoo](https://www.promptfoo.dev/docs/intro/) · [CI](https://www.promptfoo.dev/docs/integrations/ci-cd/) | Open-source comparison and CI checks | A command that rejects a prompt regression is not enough. |
| [Langfuse](https://langfuse.com/docs/evaluation/experiments/compare-experiments) · [open source](https://langfuse.com/handbook/chapters/open-source) · [pricing](https://langfuse.com/pricing) | Side-by-side comparisons including refund regressions, self-hosting, hosted Core at $29/month at review | Neither local hosting nor showing a hidden regression is a unique pitch. |
| [LangSmith](https://docs.langchain.com/langsmith/compare-experiment-results) · [Braintrust](https://docs.braintrust.dev/evaluate/run-in-ci) | Experiment diffs, regression filtering, automated merge gates | Integrate with the user's existing evaluation workflow. |
| Native ledger + existing warehouse | Deterministic rules and existing source ownership | Stop if adding Vitryc does not reduce investigation cost or errors. |

There is directional evidence of a problem, not a purchase order. [Talkdesk's sponsored US survey](https://www.talkdesk.com/news-and-press/press-releases/2026-holiday-shopping-survey/) reports that 31% of 312 retail leaders at AI-deploying organizations reported an incorrect account action over 12 months. Not a transaction error rate, not all refunds. [Grafana's executive survey](https://grafana.com/analyst-reports/executive-survey/) reports 45% assembling open-source observability tools and 30% building internally. That supports testing a small self-hosted utility and warns that willingness to pay may be low. No evidence that a competitor cannot also implement this workflow. The thesis to falsify is that **time-aware independent reconciliation is easier to operate and review** than the current process.

## Thirty-day go/no-go test (proposed thresholds, not measured results)

1. Days 1–10: interview eight qualified operators after outreach approval. Ask for the last discrepancy, what they queried, review minutes, frequency, errors, missing sources and budget owner. Require at least two teams willing and authorized to reconstruct records on their own systems. No raw data transfer to us. If nobody has a repeated costly dispute, stop.
2. Days 11–20: have a developer at each partner run the synthetic demo and map five excluded setup cases. Target first explanation within 15 minutes from install, first mapped case within a working day. Require independent decision, receipt and arrival times. If mapping is the cost, test a connector, not another model. Day-20 readiness is not approval to touch real data.
3. Days 21–30 or after approved capture: follow [the paired pilot protocol](Adoption-89.md), including 20 new closed exceptions per team, blinded grading, strongest incumbent, recorded overhead, and identical reopen windows. Require all existing safety and economics gates including at least 25% less active work after amortized integration effort, positive net value, no unsupported clear, and no worse false accusations, deferrals or reopens. A small pilot cannot justify live authorization. Require at least one named buyer to fund a repeat before investing in a paid product. If testing cannot finish in 30 days, keep the decision on hold.

Illustration only: 500 eligible reviews/month × three minutes saved × $48/hour = **$1,200/month gross capacity**, not cash savings. Subtract $400/month upkeep and $2,400 setup amortized over six months and only $400/month remains before hosting or fees. If the best query saves those same minutes, incremental benefit is zero. Price from measured incremental value, not total agent calls, GitHub stars or survey counts.

## Publication gates

- **Rights and license:** owner authorization, provenance and third-party notice review across the exact inventory, including legacy code, documentation, generated material and examples. Recommend [Apache-2.0](https://opensource.org/license/apache-2.0) for a permissive enterprise-friendly core with an explicit contributor patent grant, subject to owner/legal approval. Confirm patent strategy before disclosure. Do not call the candidate open source until the license text and package metadata are present and all rights cleared. Current pre-release documents expressly withhold publication. Decide contributor terms, maintainers and support policy.
- **Clean origin:** start a fresh repository from a reviewed allowlist, never push or mirror private history. Replace private-preview notices, supply a monitored private disclosure contact and review issue templates. Check names and trademarks, PyPI and organization ownership before announcing. The [PyPI JSON lookup](https://pypi.org/pypi/vitryc/json) returned 404 on the review date; that grants no reservation or trademark rights.
- **Release assurance:** recheck final source archive and rebuilt wheel, review package contents and dependencies, generate SBOM/provenance, use protected review and isolated trusted publishing, sign the approved artifacts, verify from a clean consumer environment, rehearse withdrawal and rollback. A local digest or reproducible binary is not publisher authentication. No private source history, model telemetry or API accounts in public CI. Schedule independent review of the deployment and operational controls before any sensitive use.
- **Product safety:** only an offline, read-only developer preview is in scope. No untrusted plugins, multi-host journal, automatic payment actions, identity service, custody guarantee, production SLA, or proven paid ROI. The [existing deployment gates](Release.md#before-changing-the-production-decision) remain. Backups must be independently pinned. Run deployment-storage fault and recovery trials plus multi-team replication before production use.

## Rebuild the private candidate

```sh
make release-check RELEASE_FLAGS='--resilience --sources'
UV_OFFLINE=1 python3 -B -m tools.check_core dist/vitryc-0.27.0rc1-py3-none-any.whl --output dist/vitryc-core-0.27.0rc1.zip
```

Use a clean committed tree, maintained Python, uv with cached Poetry 2.2.1 and Node for the independent verifier. `tools/check_core.py` uses [an explicit inventory](../release/core-files.txt) from committed Git objects, not the entire checkout, strips the lab tool groups from build metadata, verifies all wheel payload bytes, repeats source packaging, runs extracted tests, rebuilds the wheel offline and verifies exact bytes. Optional torch tests skip without torch. Output requires a new path. The first extraction exposed a missing Node verifier; it was added to the allowlist and retested. The full research checkout is **not** a publishing source.

RC1 verification: 239 host tests, all 68 historical reports, original paired diagnostics, independent graph and readout replay passed. Installed-wheel checks including source signing and resilience passed on Python 3.9.25, 3.13.18 and 3.14.4. The extracted package has its own 55-test subset, six optional without PyTorch. These are engineering checks, not production assurance or proof of adoption.

The source-only bundle is deliberately a private candidate. After publication approval, rebuild from reviewed artifacts, don't just rename this archive. The CLI now supports `diagnose --pin` and `diagnose --ci PIN` for exact paired tests against reviewed references. `--ci` reports aggregate counts without raw replies. Candidate measurements must be independently captured. Private exports require an owner-only staging file on POSIX and non-overwriting hard-link publication. Do not stage on shared or unsupported filesystems.
