# Vitryc 0.11 · Pilot controls

Run only on a trusted, single-user host with private storage. Before real evidence, agree on the policy, who may see **all** records and notes, the source of the independent signing key, the allowed age of evidence, and a recovery and retention plan. This is not a hosted identity system. See [operations](Operations.md), [reviews](Review-workflow.md), [governance](Governance.md), [guided builder](Guided-builder.md) and [measurement](Experiment-65.md).

## HTTP access

Native CLI example from a private directory:

```sh
vitryc init pilot
vitryc access-init pilot-access alice:operator jo:reviewer kim:viewer
vitryc --project pilot serve --accounts pilot-access/accounts.json --allow-ingest
```

Without `--accounts`, access is unchanged: anyone reaching this loopback application is a local operator. With the option enabled, users sign in via browser HTTP Basic using their name and generated password. Give each user **only their own** password through a private channel. Password files are private and randomly generated, never printed. The server file holds digests of high-entropy random strings, not user-selected passwords. Store credentials outside the project; they are not part of its backup. Keep them out of source control. To revoke access, stop the server, remove entries from the operator-controlled accounts file or generate a fresh directory, and restart. Close the browser profile after use. This is plain HTTP on loopback; never share it across a network. No SSO, TLS termination, tenant separation or protection against anyone with access to the project files or server account.

- Viewer: read the project, including complete evidence exports; simulate drafts; no writes.
- Reviewer: viewer plus append-only notes tied to the exact version. Authenticated reviewer identity replaces any supplied label. Without accounts the label is self-declared.
- Operator: also save evidence. GraphQL writes and OTLP additionally require the respective enable flags. `--read-only` blocks HTTP writes even for reviewers and operators. Liveness and minimal readiness remain visible without credentials. CLI/SDK permissions are governed by the filesystem, not HTTP roles.

For a review, open [Investigations](http://127.0.0.1:8765/operations), choose **Review**, inspect the version and prior notes, then append an open, escalate or resolved disposition. Export includes the full saved graph including historical observations, its latest finding, the version comparison and notes. Resolving an investigation does not change a finding. Do not put credentials or customer data into notes.

## Signed reviewer gate

Host-only: use a recent OpenSSH `ssh-keygen` with `-Y sign` and `-Y verify`. The minimal container does not supply OpenSSH. Reviewers own the signing key. The verifier must supply its own trusted allowed-signers file, exact signer, expected run and contract; never accept them from the evidence supplier. An allowed-signers entry binds the principal to an independently obtained public key, for example `ci@example.org namespaces="argus-review-v1" ssh-ed25519 PUBLIC_KEY_MATERIAL`. Do not reuse testing keys for a pilot.

```sh
# Trusted collector: run with GH_TOKEN scoped to Actions read on the nominated repository.
set -eu
umask 077
vitryc fetch-actions --repository "$REPO" --head "$HEAD_ID" --workflow "$WORKFLOW_ID" \
  --run-id "$RUN_ID" --attempt "$ATTEMPT" > trace.json
unset GH_TOKEN
vitryc claim trace.json --contract ci-v1 --graph > bundle.json
# Only after independently checking the collected evidence:
ssh-keygen -Y sign -f "$REVIEWER_KEY" -n argus-review-v1 bundle.json

# Verifier: transfer only the exact bundle and detached signature.
vitryc attested bundle.json --signature bundle.json.sig --allowed-signers "$TRUSTED_SIGNERS" \
  --signer ci@example.org --contract ci-v1 --max-age 900 \
  --run "github:$REPO:$HEAD_ID:$WORKFLOW_ID:$RUN_ID:$ATTEMPT"
```

The detached signature covers the exact bytes, including policy definitions for a bound graph. The verifier checks installed rules, expected run and every recorded observation against its current clock (UTC epoch **seconds**). Future and stale observations are rejected. Age is time since observation, not since the underlying action; a new lookup can report an old action. This does not establish revocation status, prevent repeat use during the freshness window, or prove an honest witness. The claim uses all records visible now. The output includes a bundle digest, signer, verification time and freshness horizon. Keep that output, original signature, evidence and trusted policy version together. No persistence is implicit; ordinary unsigned `claim`, HTTP saves and `ingest` are not authenticated gates. Enforce the signed command in the consuming process. A signature alone never upgrades missing evidence.

For coding deliveries, sign the **original coding bundle** including the trusted `execution` receipt, not the graph output. Use `--contract @coding --base "$APPROVED_BASE" --run "$TASK:$EXPECTED_HEAD:execution"`. This checks the independent task, head, base, freshness of the report and observations, and requires execution timing rather than Git metadata. The reviewer is attesting the included approval, declared checks and scope; independently compare those to the intended assignment before signing. See [timing semantics](Coding-timing.md). Exit 0 clear, 1 violation, 2 rejection/error, 3 unknown. Never promote on nonzero or missing output.

## Live integration and upgrades

`fetch-actions --public` performs a fixed GitHub.com request with **no token**. The public smoke used [psf/requests Tests attempt 1](https://github.com/psf/requests/actions/runs/52012126177/attempts/1), workflow 3526169, SHA 411597aec6a58dd07c89e27edfd3c092fc5a9cb8. It reported success. A disposable local key exercised signature verification; it was not GitHub's signature or an independent human endorsement. No private repository or external deployment was involved. The [workflow template](../examples/github-review.yml) is manual and expects an isolated trusted runner with Vitryc preinstalled, `REVIEWED_WORKFLOW_ID` configured and an independently selected SHA. It checks a provider status only, not the signed reviewer gate. No PR code is checked out. Do not attach trusted credentials to a runner that also executes untrusted changes.

For an installed 0.10 project, stop writers, verify the new wheel came from a trusted channel, and run `sh tools/stage_upgrade.sh OLD_PROJECT NEW_WHEEL NEW_DIRECTORY` from the source distribution with the old CLI active. This creates a private snapshot, installs the new wheel in a separate venv, restores into a fresh project, runs diagnostics and compares saved catalogs. Requires pip dependencies. Inspect findings and notes before switching. Keep the original until rollback is no longer needed; credentials must be configured separately. No source deletion, automatic release, scheduled collection or destructive retention is included.
