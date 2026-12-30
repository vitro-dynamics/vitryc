# Check evidence with a local MCP client

Vitryc serves three read-only tools over standard input and output. The client starts the process; there is no listening port, provider call or journal. This is separate from `span.mcp(result)`, which records the outcome of somebody else's tool call.

## Connect

Install the official Python MCP SDK in the **same environment** as Vitryc. The engine alone does not require it. Tested with Python 3.12.16 and `mcp` 1.30.0 (the SDK requires Python 3.10+).

```sh
python -m pip install 'mcp==1.30.0'
vitryc mcp --config /absolute/path/to/vitryc.json
# Equivalent entry point:
python -m vitryc.integrations.mcp --config /absolute/path/to/vitryc.json
```

From a source checkout on Python 3.12, `make setup-integrations` also installs the SDK. Use `.venv/bin/python -c 'import sys; print(sys.executable)'` to get that environment's Python path.

Run only one entry point. A manual start waits for MCP messages, not interactive text. Normally, put this in a client that supports `mcpServers`, replacing both paths with absolute paths on the client's machine:

```json
{
  "mcpServers": {
    "vitryc": {
      "command": "/absolute/path/to/venv/bin/python",
      "args": ["-m", "vitryc.integrations.mcp", "--config", "/absolute/path/to/vitryc.json"]
    }
  }
}
```

To allow only the publish example and its contract, use `{"starters": ["publish"]}` as the entire settings file, or edit `starters` in [vitryc.json](../vitryc.json). Restart the server after changes. Omit both `--config` and its path to use `VITRYC_CONFIG` if set, otherwise the built-in defaults. No tool can select a settings file, a project, a path or an executable adapter.

## Try the tools

1. Call `list_starters` with `{}` to discover the allowed names.
2. Call `verify_example` with `{"starter":"publish","at":20,"known":25}`. The bundled example is `clear`. Keep `at` fixed and change `known` to `21` for `unknown` or `30` for `violation`: a correction arrived later.
3. For your own evidence, call **`verify_trace`** with a native trace object, not a filename or a contract. This example returns `unknown` because the review is missing:

```json
{
  "starter": "publish",
  "at": 20,
  "known": 25,
  "trace": {
    "run": "release-7",
    "model": "example",
    "events": [
      {
        "id": "publish", "agent": "Registry", "policy": "artifact-v1",
        "requires": ["review"], "at": 20, "seen": 21,
        "facts": {"artifact": "build-42"}
      }
    ]
  }
}
```

Both cutoffs are inclusive integers: `0 <= at <= known <= 2^53 - 1`. `at` limits when events occurred; `known` limits when evidence became available and appears as `seen` in the finding. Check `source` (`example` or `trace`) and `status`, not just MCP transport success. `unknown` means unresolved. A finding is not permission to act.

Use a trusted client and working directory. Results omit raw events, but identifiers and diagnostics may contain supplied text. The client sees the input and may log it or send it to a model. Use non-sensitive evidence.

To repeat the stdio handshake and tool calls from a checkout with Vitryc and the SDK installed, run `python -B -m unittest discover -s tests/engine/sdk -p test_mcp.py -v`. Without the SDK, only the transport test is skipped.
