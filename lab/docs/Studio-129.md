# Vitryc Studio 129 · Product alpha

**Private.** One workstation, one trusted OS user. Use synthetic examples or explicitly approved, minimized test data. No remote service, live action, AI provider, purchase, licensing grant or public release. The historical GraphQL lab and standalone Core journal are separate; no automatic migration.

## Open on your Mac

1. Open the separate **Vitryc.html** tour in your browser to inspect synthetic cases without installing anything.
2. To edit or run the app install Python 3.12, Poetry 2.2.1, Node 22+ and Make. Open the extracted `vitryc/` directory and run `make setup`, `make studio`, then `make start`. The first two commands download and build dependencies. No Docker, system PostgreSQL, weights or API key required.
3. Open the exact printed `http://127.0.0.1:PORT` in a browser on that machine. Keep the terminal private. Paste the printed owner token. No cookies; reload signs out. The address normally changes each launch. For a stable address use `sh studio.sh start --port 8129`. Do not forward the port.
4. Stop with Ctrl+C. Wait for shutdown. Run `sh studio.sh start` again to reopen the **same** cases and reviews. The owner's credential lives in `~/.local/share/vitryc-studio/local.json` alongside the private `postgres/` directory. Do not commit or share this folder. Use `sh studio.sh --home "$HOME/another-studio" start --empty` to start fresh, without altering the first workspace. `--home` goes **before** the command. `--empty` applies to first creation only.

Tested on Linux x86-64; the pinned database package provides macOS Intel and Apple Silicon Python 3.12 wheels. Mac hardware was not exercised. The managed setup is intended for Unix local disks, not network drives, iCloud-synced database directories or Windows. On disk, local data and backups are unencrypted. Use OS disk encryption and a private machine. Never paste any token in chat, an issue or a source file.

## First investigation

- **Overview** has four Core playbacks and two synthetic execution captures. The tour also contains a sample review. A successful execution is not necessarily a correct decision.
- **Cases → Processor correction:** compare what was known at 12 with 15. The recorded amount falls from 4,200 to 2,400 cents. The finding changes from clear to violation. Inspect the changed facts, write a note and escalate. **Activity** attributes the change; resolving a review never changes the original finding. No payments or decisions are executed.
- **Import:** load the server's synthetic example. A new playback is derived from a minimal trace and a server-selected starter definition, not a client-supplied policy. `refund-dispute`, `publish` and `cold-chain` have fixed demo policies. For other bindings use standalone Core and the offline Decision playback tool. Run IDs are unique within a project. Exact repeated submissions are idempotent; change the run ID for new data.
- **Connect → Project access → Manage:** issue a separate writer token for your app or a reviewer token for a second local session. Copy the value immediately, then hide it. Use distinct aliases; actor labels are not identity proof. Try a second tab in another browser profile. Removal blocks future authorized requests; it cannot recall data already delivered. If a change conflicts, refresh the member list. Only the operator CLI can create another owner. Additional projects are created from the CLI.
- **Export report:** DuckDB groups a scoped, in-memory snapshot into status, disposition, source and outstanding queue counts. No notes, case payloads or reviewer names. Source labels are still private. Reports describe that revision, not model accuracy or monetary savings.
- In the lab checkout only, run `make companions`. The four **offline tools** open independently. They cannot write into your project. Try the visual rule builder, then use its [separate approval procedure](Builder-126.md). The [neural lab](Neural-126.md) and [pilot report](Prose-128.md) replay earlier measured studies. [Study 129](Neural-129.md) did **not** validate early warning; there is no automatic neural triage. The [refund pilot kit](pilot-129/Pilot-Guide.md) includes a paired review planner, [demo and calculator](pilot-129/Pilot-Brief.html) and an offline packet bridge.

## Send an actual run

In a second terminal in the same folder, substitute the address and project UUID from Studio. The command prompts privately for the writer credential. No provider calls.

```sh
sh studio.sh example http://127.0.0.1:8129 PROJECT_UUID
```

This executes local Core playback and records span timing, not the underlying trace. Follow the returned case link. The SDK checks the response pin against the submitted bytes. **An OK run can have a violation finding.** Use the Connect snippet or [capture guide](Capture-129.md) for real instrumentation, OpenAI-compatible, Anthropic, Ollama, LangChain and MCP response metadata, and explicit OTLP conversion. These are opt-in local adapters, not hosted connectors. The Core wheel under `dist/` is sufficient inside another Python application. Treat run IDs, source and span names as potentially sensitive: use short pseudonyms, not customer data or secrets.

## Operator commands

Stop the managed server first. A second operator process cannot open a live managed installation. Tokens issued by the CLI appear once on stdout; keep that terminal private. `doctor` does not print credentials. `demo` adds the examples to the initial project.

```sh
sh studio.sh doctor
sh studio.sh project 'Example Org' 'Second project'
sh studio.sh issue reviewer-02 reviewer             # initial project
sh studio.sh issue app-02 writer --project UUID
sh studio.sh revoke reviewer-02
sh studio.sh backup "$HOME/vitryc-snapshot-01"
sh studio.sh --home "$HOME/vitryc-recovered-01" restore "$HOME/vitryc-snapshot-01"
sh studio.sh --home "$HOME/vitryc-recovered-01" doctor
```

Back up and restore only to **new** directories. The backup is a physical copy including the local owner profile and database. Check case and review counts before switching. Memberships and tokens revert to the snapshot too: reconcile revocations before allowing access. Keep the original. See [recovery](Recovery-129.md), [schema and limits](Store-129.md) and [API](Alpha-129-interface.md). If interrupted, do not delete lock files or overwrite the data directory. Check permissions (directory `0700`, profile `0600`), free disk, other Studio instances and `PGSERVICE`. A failed first initialization may need inspection or a new empty home. Avoid starting the app with service credentials or unrelated `PG*` settings in its environment.

### Optional external database and Electric

Use a dedicated trusted UTF-8 PostgreSQL database with the schema owner supplied through `VITRYC_STUDIO_DSN`, not a command-line argument. In a **new** home run `sh studio.sh --home "$HOME/studio-ext" start --external --empty`; keep supplying the same DSN on later starts. Use external backup tooling; Studio retains only the owner profile locally. Never point this at customer or production databases. The operator is trusted; project checks are performed by Studio's Store, not by a separate database login per browser.

Default revision polling uses PostgreSQL every five seconds while visible. For an isolated logical-replication lab, install `src/studio/api/publication.sql` once after Studio schema initialization. Provision the projection login separately, use a private Electric 1.8.1 service with manual table publishing, and set `VITRYC_ELECTRIC_PORT` and `VITRYC_ELECTRIC_SECRET` in the server environment. Never expose Electric or database credentials to the browser. Only project UUID and revision are published. A stale projection can delay refresh. Failed or oversized snapshots fall back to PostgreSQL. Reopen the case or reload for an authoritative read; submissions always check PostgreSQL versions. Electric is **not** started by the desktop launcher. For a reproducible Linux integration exercise see `lab/engineering/electric/check_studio.py` and [Electric](Electric.md).

## Build and checks

Run `make test` from the root for Core, Studio and the web client, or use the component targets in the [README](../../README.md). Run `make tour` for the single read-only demo. Its examples use disposable PostgreSQL data and regenerated IDs. The full lab checkout can also run `sh studio.sh check --live` with Linux bubblewrap and the Electric fixture.

The product source excludes the lab, reports, research archive, caches, credentials and generated assets. This is a private engineering alpha, not a hosted service.
