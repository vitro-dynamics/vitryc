# Vitryc Studio 128 · One checkout

Everything below is in the same `sal/contracts-0.8` tree. The private Core package remains `0.27.0rc3`; the application, experiments and pilot services are **not** part of its public API. Do not publish the research tree, histories, pilot records or credentials.

## Open the offline package

Extract `Vitryc-Studio-128.zip`, then open `Pilot.html` locally. Leave the pages together so the navigation works. Nothing connects to a model, a customer account or a service. The language panels replay saved outputs, not live model calls. Only use synthetic data on the demo host. Imported playback packets and reviewer notes are private.

1. **Pilot report**: change the method from Interpreter + Qwen fallback to Interpreter only. Select **Only withheld subjects**. Inspect each of the nine subjects, the evidence, the result and the reference. [Test details](Prose-128.md). Below the language checks, compare the independent refund query against Core. The outcome is hold.
2. **Playback**: replay the split refund at knowledge cutoffs 11, 14 and 18. Toggle changes, inspect checks, then export a note. Moving a cutoff is not access control. Save drafts before following any navigation link. [Packet verification](Studio-125.md).
3. **Rule builder**: change the cumulative cap, inspect which of the nine sample findings change, then download a versioned draft and a trace. Follow [the approval guide](Builder-126.md) before using a policy. This is an approval workflow, not an identity provider. The browser cannot update a live policy.
4. **Neural lab**: inspect the 17–21 exchange in both directions, compare its replication with 18–21, open run comparison and inspect the failed 4B identity control. Export a selection with raw scores and attempt IDs. [How to interpret it](Neural-126.md).

## Rebuild and verify

From the full repository with Python 3.13, Node and TypeScript 7.1.2 (`tsc` on PATH), choose a new directory. The offline pages include local font licenses. Markdown links inside the included guides refer to the source tree.

```sh
make audit-domains
python -B -m engineering.shadow verify reports/shadow-126/synthetic-export reports/shadow-126/aggregate.json
python -B -m showcase.workspace dist/Vitryc-Studio-128
(cd dist/Vitryc-Studio-128 && sha256sum -c SHA256SUMS)
```

The historical result checks require no model weights. To exercise browser logic in Node install `happy-dom` alongside `tsc` (tested with 21.0.4); run `python -B -m unittest showcase.builder.test_build` and `node showcase/neural/smoke.mjs dist/Vitryc-Studio-128/Neural.html /absolute/path/to/node_modules/happy-dom/lib/index.js` on trusted builds only.

## Two separate server-side exercises

- **A · Authenticated desk.** [Start the local review host](Hosted-126.md), fetch a packet, inspect it in Playback and return the receipt to the desk. Try a second reviewer and then revoke the first in the private terminal. This uses disposable PostgreSQL, scoped synthetic identities and a single example packet. Electric notification plumbing is tested inside a separate isolated exercise; the desktop demo uses manual refresh. No production auth, recovery or SQLite cutover is implied.
- **D · Shadow evaluation.** [Export specification and runbook](Shadow-126.md). The runner does not issue refunds. It supports a separate authorized, minimized export outside Git, but the included data is invented. Obtain authorization, consecutive or random cases, source history, completeness sign-off, blinded reviewers and paired timing before making a customer or speed claim. Its in-memory SQL comparator is not a persistent journal.
