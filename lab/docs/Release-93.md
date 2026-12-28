# Vitryc by Vitro Dynamics Limited · 0.27.0rc2

**Disposition: private release rehearsal.** Vitryc is a Vitro Dynamics Limited tool. This identifies the product and organization, not a grant of rights, approval to disclose research or authorization to create an account. The developer distribution is the isolated Core source archive and Python wheel, never a mirror of this lab or its history.

## Evidence for the candidate

| Check | Scope and result |
| --- | --- |
| Python typing | PEP 561 marker included; mypy 1.19.1 on all 71 shipped Python files targeting 3.9. Strict installed-wheel consumer succeeds and five deliberate mistakes are rejected. SDK, tasks and observer public method signatures checked for completeness. Dynamic JSON and unannotated internal functions are not strict-checked. |
| [GraphQL](Contracts-and-GraphQL.md) | Source lab only. 13 HTTP tests including validation of the guide's GraphQL blocks and execution of the documented mutation and review against a disposable project. No production endpoint. |
| Local HTTP handling | 15-second socket inactivity timeout, explicit bounded request lengths, no-store, no-referrer, no framing and no MIME sniffing. Normal access logging omits request targets. Use the local accounts option and read-only mode outside the disposable demo. No assertion of complete log redaction, encryption or public service readiness. |
| Distribution | Core CLI and SDK, zero mandatory third-party Python runtime packages. Installed checks with signed sources and recovery on Python 3.9.25, 3.13.18 and 3.14.4. Use a maintained Python version. 240 full-lab tests passed with optional dependencies. |
| Behavioral evidence | [Study 93](Intervention-93.md) tests a real hidden-state swap and a separate fixed head. Neither improves the restricted decisions. Hold model changes. [Study 91](Tuning-91.md) retains its original historical logs and corrected duplicate interpretation. |

## Build and verify locally

Use Linux, uv, a Python 3.13 interpreter, the locked Poetry lab environment with GraphQL installed, Node, OpenSSH and GNU coreutils. Prime the uv cache for Poetry 2.2.1 and mypy 1.19.1 before offline use. Start from the clean reviewed commit. Run these commands inside the activated lab environment:

```sh
export UV_OFFLINE=1 UV_LINK_MODE=copy
make release-check RELEASE_FLAGS='--resilience --sources'
python3 -B -m tools.release_bundle dist/vitryc-0.27.0rc2-py3-none-any.whl dist/private-rc2
```

The second command requires a **new** output directory. The [inventory](../release/core-files.txt) is selected from committed blobs. Run `python3 -B ci.py` in an extracted Core folder to exercise the included tests and the refund timeline. The packaging check runs it outside the research tree, then rebuilds and compares the wheel byte-for-byte. `vitryc.cdx.json` is a CycloneDX 1.5 inventory of the Core wheel, including member hashes. It does not inventory the operating system, optional lab libraries, development environment or user-supplied integrations. `build.json` is a local build record, not an independent CI attestation. It records the commit, inventory digest and package hashes. OpenSSH signs `SHA256SUMS` under `vitryc-release-v1` with a disposable **rehearsal** key. The private key is discarded. No official certificate or production identity is created. Verification uses an allowed-signers file created before packaging the public key. Do not turn a key shipped alongside downloads into a production trust anchor.

## Public release stop conditions

1. Vitro Dynamics Limited must approve the precise source inventory for redistribution, legal owner, license and any notices. Clear historical contributions, example rights and patent strategy first. Then include the approved license in the committed allowlist, wheel metadata and archive, test those contents and remove private-preview notices. No license has been granted by this rehearsal.
2. A maintainer must confirm a monitored **private** disclosure channel, triage responsibility and supported versions. Verify the organization's release namespace, repository URL, package identity and trademark clearance. Do not derive an email address or a GitHub organization from the brand.
3. Initialize a clean reviewed origin from the isolated candidate. Protect the default branch and tags, require review and CI, run Core `ci.py` with read-only permissions and no release credentials on changes. Require separate approval for releases. Publish only via an authorized Vitro Dynamics Limited identity, with independently distributed signer information, verified release provenance, and a tested withdrawal path. Rebuild the approved files and have a second reviewer confirm integrity before any upload. Do not upload a rehearsal key, the private lab ZIP, private history, build logs or research data.
4. For an official release, recipients must get the trusted identity and allowed-signers file independently. Verify the signature before checking individual artifacts: `ssh-keygen -Y verify -f "$ALLOWED_SIGNERS" -I "$RELEASE_PRINCIPAL" -n vitryc-release-v1 -s SHA256SUMS.sig < SHA256SUMS`, then `sha256sum --strict -c SHA256SUMS`. Stop on any error; do not install unlisted artifacts. If a release is withdrawn, stop distribution, notify affected users, preserve evidence, verify the prior build and rehearse restore into a separate directory. Never overwrite the live project.

[Security and reporting policy](../release/core/SECURITY.md) · [Release checklist](Release.md) · [Business and adoption gates](Launch-92.md). An open-source developer release, a multi-host production deployment and a paid customer pilot are three different decisions. Distributed storage, independent data custody, field economics and general model improvements are not certified here.
