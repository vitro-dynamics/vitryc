# Argus

Historical index. Use the [source snapshot](docs/Migration.md) for frozen-study checks and original signed data. Current commands and package names are in the [system guide](docs/Vitryc.md).

Private research and engineering project for Salvatore Argentieri. The guiding question: **what can an independent record prove about an AI decision?**

## Start here

- **[PoC 1.1 · technical note v14](research/documents/argus-v14.md)** · [Live local Qwen and evidence comparison](research/experiments/ghost-21/report.md). Run the viewer without weights, or [generate a fresh local request](engineering/README.md#run-an-actual-local-request).

- **[Integrated payment demo](engineering/README.md)** · [20A: Testing the denial](research/experiments/ghost-20a/report.md)
- Local simulator: from engineering/, run `poetry install --no-root` then `poetry run python console.py` and visit http://127.0.0.1:8765. No credentials, real payments or live model traffic.
- Offline file: from the root, run `docker compose build console` then `docker compose run --rm -T console > argus.html`. Open the file in a browser.

- **[Current v13 working document and code guide](research/documents/thesis-v13.md)** · [mobile edition](research/documents/thesis-v13.html)
- [Hosted replay](research/experiments/ghost-hosted/README.md) · [authority and replication](research/experiments/ghost-18cd/report.md) · [monitor drift](research/experiments/ghost-19bc/report.md)

- [Research index](research/README.md) · [Theory v12 in plain text](research/documents/thesis-v12.md) · [phone-friendly HTML](research/documents/thesis-v12.html)
- [Experiments 01–16G: source and evidence map](research/SOURCES.md) · [research registry](research/registry/) · [related work and proposed value test](research/documents/related-work-v12.md)
- [Engineering: PoC architecture and design constraints](engineering/README.md)

- [17A · capability profiles and selective behavioral checks](research/experiments/ghost-17a/report.md) · [offline reproduction](research/experiments/ghost-17a/README.md)

- [17B · text-only review screening](research/experiments/ghost-17b/report.md) · [18A · internal neural intervention](research/experiments/ghost-18a/report.md)
- [Run the 18A observer PoC](engineering/README.md) · [interactive trace](research/experiments/ghost-18a/view.html)

- [18B · component and individual weight fidelity](research/experiments/ghost-18b/report.md) · [case inspector](engineering/components.py)

The v12 baseline is preserved. The integrated PoC combines a synthetic payment audit and separate recorded neural diagnostics. It is not an enforcement service. Human review is pending. No live business operation or release is authorized.

## One repository, separate responsibilities

Keep subsequent studies, specifications and implementation here. Preserve existing experiments as recorded. Add later investigations in their own directories, with protocols, reproducible checks and limitations. Keep operational code and its dependencies under `engineering/`; the research scripts are historical reference implementations, not production services. Keep weights, credentials, raw customer data and machine-specific environments out of Git.

## Research provenance

The tags below preserve the original Argus subtrees, without unrelated repository history. The local tags identify the imported snapshots, not the original commit IDs. Older references to paths and commits in the research records refer to their original environment.

| Tag | Original private review commit | Coverage |
|---|---|---|
| `research/v10` | `80d7eee7` | 01–12 |
| `research/v11` | `498682b6` | Through 15E |
| `research/v12` | `f64e2d1e` | Through 16G |

From the repository root, verify the v12 baseline and reproduce the final round offline on a prepared Linux host with uv:

```sh
(cd research && sha256sum --quiet -c SHA256SUMS && bash review_v12.sh)
```

For the earlier verification procedures, follow the [research instructions](research/README.md) from inside `research/`. The PoC's proposed Poetry environment is separate from the historical research tooling.
