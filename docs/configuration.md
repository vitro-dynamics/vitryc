# One settings file

Edit **[vitryc.json](../vitryc.json)** in the top-level folder. The sample contains no credentials. After installation, run `.venv/bin/vitryc config --config vitryc.json` after `make setup`, then restart Studio. Restart any MCP clients too. There is no hot reload.

For a private override, create `vitryc.local.json` (ignored by Git). A smaller file can set just the keys you need. For example:

```json
{
  "studio": {
    "port": 8130,
    "home": "~/.local/share/vitryc-sandbox",
    "seed_examples": false,
    "empty_project": "Operations"
  },
  "starters": ["payment-review", "publish"],
  "policies": {"payment-review": {"amount": {"limit": 7500}}}
}
```

```sh
export VITRYC_CONFIG="$PWD/vitryc.local.json"
.venv/bin/vitryc config
.venv/bin/python -m src.studio start
```

**Precedence:** explicit command flags, then `--config PATH` (or Make's `CONFIG=PATH`), then `VITRYC_CONFIG`, then built-in defaults. The native commands above honor the exported file. The private Compose profile always selects the bundled `vitryc.json`, home `/data/workspace`, port 8129 and no automatic demos. Standalone `vitryc` and Python do **not** scan arbitrary working directories for settings. Choose a trusted file explicitly. A selected file replaces the top-level file, not the built-in defaults. Docker copies `vitryc.json` at build time; rebuild after edits. Keep the default home in Docker to use its persistent `/data` volume.

| Setting | What to edit |
| --- | --- |
| `studio.port` | Loopback port. The shipped file selects 8129. Set 0 to let the OS choose a free port. |
| `studio.home` | Absolute path or `~/…` to private local storage. Changing it selects a different installation, **not** a migration. Use this same configuration for backup, restore and doctor. |
| `studio.organization`, `project`, `empty_project`, `seed_examples` | First initialization only. Choose the seeded or empty project name and whether to insert six synthetic cases. Does not rename existing projects or delete data. |
| `studio.cases_per_project`, `notes_per_case`, `recent_activity` | 1–250. Allow at least six cases for seeded workspaces. Lowering limits doesn't delete existing data. |
| `studio.poll_ms`, `request_timeout_ms` | Browser refresh delay (1,000–300,000 ms) and request timeout after sign-in (1,000–120,000 ms). |
| `starters` | Non-empty list of enabled, packaged policies for Studio imports, MCP and `check-json`. The first one is Studio's example. No file paths. |
| `policies` | Override constants in built-in policies. Amounts are integer cents, temperatures integer °C. `payment-review.amount.limit` is inclusive; `publish.artifact-v1.approved` identifies the approved artifact. Other constants are listed in the supplied file. |
| `json` | Choose an enabled `starter`, `at` and `known` cutoffs, and a complete map of application event names to `id` and `policy` values. The map replaces the sample map. `--native` bypasses event mapping, not policy validation. |
| `github` | Expected `repository`, `workflow`, full lowercase `head` SHA, `run_id`, `attempt` and offline observation time `known` (Unix seconds). Replace the fictional values with independent reviewer records. `--fetch` uses actual observation time. |
| `langchain` | Public `source` label and map of allowed runnable names to stored labels for LangChain and LangGraph. Unlisted names receive generated labels. |

Use a JSON object, not comments or executable code. Typos, unknown keys, duplicate keys and wrong types fail validation. Do not put tokens, DSNs, personal data or private prompts here. Settings can appear in command output and source archives. Use the environment or hidden prompts for credentials.

## Policy scope

Changing a policy affects **new checks** with that configuration. Studio imports, including GraphQL playbacks, always use the server's policy. Ensure CLI and server select the same file. Previous case pins and review history do not change; use a new run ID when checking different evidence or a changed policy. Synthetic seeds, offline tour, `make demo` and existing SDK projects retain their original policies. A project uses its own reviewed `contracts.json`; a global config must not silently override that history.

From Python, opt in explicitly:

```python
from pathlib import Path
from vitryc import Vitryc
from vitryc.settings import load

settings = load(Path("vitryc.json"))
name = settings.starters[0]
client, contract, trace = Vitryc.starter(name, parameters=settings.policies.get(name))
print(client.contract_pin(contract))
```

Network binding, maximum payload sizes, database schema limits, identifier formats, access rules and protocol versions are deliberately enforced in code. Lower operational quotas through settings rather than editing these invariants.
