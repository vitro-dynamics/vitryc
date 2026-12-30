# Connect an application

Start with one decision on a trusted local machine. Keep the host in charge of its actions. A **capture** describes execution (timing, status, optional token counts); a **policy playback** compares structured evidence with a rule. A successful API call is not evidence the agent's claim was true.

## Choose an integration

Run `make setup-integrations` once for all connectors. `make setup` installs Studio including GraphQL without the optional MCP or LangChain packages. `make setup-core` is enough for JSON and Actions. These targets use the same local `.venv`. In Studio, **Connect → Other integrations** shows commands and the project-specific GraphQL URL.

- [MCP stdio](mcp.md): give a local client read-only verification tools.
- [LangChain callbacks and LangGraph](langchain.md): capture one invocation and optionally import it.
- [GraphQL over HTTP](graphql.md): read cases, send metadata or submit a policy playback. The existing REST routes remain available.
- [Settings](configuration.md): edit `vitryc.json`, run `make config`, and restart the relevant service.

## Verify a generic JSON export

Run these from the extracted folder:

```sh
.venv/bin/vitryc check-json examples/evidence/events.json --config vitryc.json
.venv/bin/vitryc check-json examples/evidence/events.json --config vitryc.json --studio > playback.json
```

The first checks the two recorded events and returns **clear** with the sample settings. Try `--known 21`: the registry record was not observed until 25, so the result is **unknown**. The second command prepares an import file for **Studio → Import → Policy playback** or GraphQL `submitPlayback`. It does not submit anything and its exit code reports conversion, not clearance.

Use [events.json](../examples/evidence/events.json) as the format for application exports. Each record names its source, occurrence time, observation time, explicit inputs and values. Change `json.mapping` to match the event names your application emits. The checked evidence must match the chosen contract. Alternatively supply a native `{run, model, events}` object using `--native`. Both accept a filename or `-` for stdin. This is structured evidence, not a classifier for arbitrary JSON.

## GitHub Actions

```sh
.venv/bin/vitryc check-actions examples/evidence/actions-run.json --config vitryc.json
```

This checks an exported GitHub REST workflow-run object. It is **not** a webhook or CLI summary. Change the expected attempt to 1 with `--attempt 1` to see an unknown result. For live checks, independently select the repository, workflow ID, approved commit SHA, run ID and attempt. Replace **all** sample selectors in your settings. Do not derive the expected identity from the file under review.

```sh
.venv/bin/vitryc check-actions --config vitryc.local.json --fetch --public
```

For private repositories omit `--public` and provision `GH_TOKEN` with Actions read permission through your existing secret manager. Only `--fetch` requests the exact attempt from GitHub.com; it does not download or execute workflow code. No credentials belong in JSON. For manual dispatch review [github-review.yml](../examples/evidence/github-review.yml), use a trusted runner with Vitryc installed, set the repository variable `REVIEWED_WORKFLOW_ID` and place the template under `.github/workflows/` in the trusted reviewer repository. The template is not activated by the ZIP.

**Exit codes** for `check-actions` and `check-json` without `--studio`: 0 clear, 1 violation, 2 invalid input or collection failed, 3 unknown. Only 0 passes. A green CI run by itself does not prove deployment.

## 1. Record a run without sending it

After `make setup`, try `.venv/bin/python -m examples.evidence.capture --failure > capture.json`. In Studio choose **Import → Captured run** and select `capture.json`. The timeout and successful fallback are separate spans. The captured run reports an error even though the fallback completed. Messages and tool content are not included. Use non-sensitive labels; they are stored.

Replace the simulated response with the final response object from a call you already make:

```python
from uuid import uuid4
from vitryc.capture import observe

with observe(uuid4().hex, source="my-app") as run:
    with run.span("answer", kind="model") as span:
        response = {"usage": {"input_tokens": 21, "output_tokens": 8}}
        span.openai(response)
metadata = run.export()
```

| Input | Method inside a span | Boundary |
| --- | --- | --- |
| OpenAI Responses or Chat Completions | `span.openai(response)` | Final response with usage, not an Agents SDK trace |
| Anthropic Messages | `span.anthropic(message)` | Input/output tokens, not separate cache categories |
| LangChain message from a LangGraph node | `span.langchain(message)` | Standard `usage_metadata`; see [graph callbacks](langchain.md) to capture an entire invocation |
| Ollama | `span.ollama(response)` | Completed chat or generate result |
| MCP | `span.mcp(result)` | Use `kind="tool"`; records outcome, not returned content |

These adapters read supplied objects. They do not install providers, make requests or validate a model's answer. Their test inputs are synthetic, not live provider sessions.

**OpenTelemetry:** use `.venv/bin/vitryc capture-otlp trace.json --run demo-01 > capture.json` to prepare a Studio capture from one OTLP/JSON trace. Require explicit numeric OK or ERROR statuses, unique span IDs and at most 256 spans. Names, IDs and attributes are discarded. This is a file conversion, not a running collector. Import only on exit code zero.

## 2. Send metadata to Studio explicitly

Start Studio with `make self-host`. As owner, use **Connect → Project access → Manage** to issue a dedicated writer credential. Follow the Python snippet in Connect, or run this from another private terminal, substituting the loopback URL and project UUID from Connect:

```sh
.venv/bin/python -m src.studio.example http://127.0.0.1:PORT PROJECT_UUID
```

Enter the writer token at the hidden prompt. The example posts a capture to the local Studio endpoint, not the policy evidence. A reader can then inspect the case. Never paste a token into a command, file, support ticket or screenshot. Keep the original payload if a submission outcome is uncertain.

## 3. Check evidence, not just execution

Read [the three offline workflows](../examples/workflows.py). Each opens an isolated project, ingests evidence, reopens the journal and derives a timeline. Compare the SDK output with **Import → Policy playback** using one of the exported JSON files. Studio applies its own allowlisted contracts, not a policy supplied in the import.

- **Support:** `EventExport` maps application event names to policy roles. Keep observed references explicit. Do not fill missing upstream links from the contract.
- **Coding:** `GitHubRun` compares a workflow-run export to the repository, head, workflow, run and attempt selected independently. The release check is separate; the demo reads a synthetic ZIP marker, not a verified build provenance record.
- **Finance:** proposal amounts are integer cents. The inclusive $50 ceiling is a sample review rule, not payment authorization or proof of execution.

Use `at` for when the action happened and `known` for the latest evidence visible to the reviewer. Keep superseded observations with their actual observation times. For durable work use `Vitryc.init(new_directory, use_case=...)` once, reopen with `Vitryc(directory)`, and supply the expected journal version for writes. For a temporary check use `Vitryc.starter()`; this client rejects journal access. Only load local starter files you control. Never use a request field to choose a filesystem path.
