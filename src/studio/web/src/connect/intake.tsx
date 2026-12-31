import { useState, type FormEvent } from "react";
import { PageHeader, PageShell } from "@/components/page-shell";
import { JsonEditor } from "@/components/ui/json-editor";
import { ApiError } from "../client/api";
import {
  checkCapture,
  isRequest,
  LIMIT,
  parse,
  playbackRequest,
  sampleCapture,
  starters,
} from "../client/checks";
import { href } from "../workspace/hooks";
import type { Receipt } from "../client/types";
import { Icon, Notice, Pin } from "../shared/ui";
import { useWorkspace } from "../workspace/context";

const pretty = (value: unknown) => JSON.stringify(value, null, 2);
const reason = (cause: unknown) =>
  cause instanceof Error ? cause.message : "Something went wrong.";

function JsonInput({
  label,
  value,
  onChange,
  onError,
}: {
  label: string;
  value: string;
  onChange: (value: string) => void;
  onError: (message: string) => void;
}) {
  return (
    <JsonEditor
      label={label}
      filename={label.toLowerCase().includes("capture") ? "capture.json" : "trace.json"}
      value={value}
      onChange={onChange}
      onError={onError}
      limitBytes={LIMIT}
    />
  );
}

export function ImportView() {
  const { can, project, api, sync, notify } = useWorkspace();
  const [mode, setMode] = useState<"playback" | "capture">(
    can.playback ? "playback" : "capture",
  );
  const [text, setText] = useState({ playback: "", capture: "" });
  const [form, setForm] = useState({
    starter: api.starters[0]!,
    at: "",
    known: "",
  });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [done, setDone] = useState<Receipt | null>(null);
  const raw = text[mode];
  const write = (value: string) => {
    setText({ ...text, [mode]: value });
    setError("");
    setDone(null);
  };
  let full = false;
  if (mode === "playback" && raw.includes('"starter"'))
    try {
      full = isRequest(parse(raw));
    } catch {
      // Reported on submit.
    }

  const example = async () => {
    if (mode === "capture") return write(pretty(sampleCapture));
    setBusy(true);
    try {
      write(pretty(await api.template()));
    } catch (cause) {
      setError(reason(cause));
    } finally {
      setBusy(false);
    }
  };
  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (busy) return;
    setError("");
    setDone(null);
    let body: string;
    try {
      body =
        mode === "capture" ? checkCapture(raw) : playbackRequest(raw, form, api.starters);
    } catch (cause) {
      return setError(reason(cause));
    }
    setBusy(true);
    try {
      const receipt = await (mode === "capture"
        ? api.capture(body)
        : api.playback(body));
      setDone(receipt);
      setText((old) => ({ ...old, [mode]: "" }));
      notify("Import stored.");
      sync();
    } catch (cause) {
      const unsure = !(cause instanceof ApiError && cause.refused);
      setError(
        reason(cause) +
          (!unsure
            ? ""
            : mode === "capture"
              ? " It may already be stored. Sending the same capture again is safe."
              : " It may already be stored. Check Cases before trying again."),
      );
      if (unsure) sync();
    } finally {
      setBusy(false);
    }
  };
  return (
    <PageShell>
      <PageHeader
        eyebrow={`Add to ${project.name}`}
        title="Import"
        description="Upload a policy playback or captured execution JSON to evaluate and review."
      />
      <div className="columns">
        <form
          className="panel form"
          onSubmit={(event) => void submit(event)}
          noValidate
        >
          {can.playback && (
            <div className="segments" role="group" aria-label="Import type">
              {(
                [
                  ["playback", "Policy playback"],
                  ["capture", "Captured run"],
                ] as const
              ).map(([value, label]) => (
                <button
                  key={value}
                  type="button"
                  aria-pressed={mode === value}
                  disabled={busy}
                  onClick={() => {
                    setMode(value);
                    setError("");
                    setDone(null);
                  }}
                >
                  {label}
                </button>
              ))}
            </div>
          )}
          <div className="between">
            <p>
              {mode === "playback"
                ? "Check a recorded trace against a built-in policy."
                : "Store timing, status and token counts only. This does not check a policy."}
            </p>
            <button
              type="button"
              className="more"
              disabled={busy}
              onClick={() => void example()}
            >
              Fill in an example
            </button>
          </div>
          <JsonInput
            key={mode}
            label={mode === "playback" ? "Trace JSON" : "Capture JSON"}
            value={raw}
            onChange={write}
            onError={setError}
          />
          {mode === "playback" &&
            (full ? (
              <Notice tone="good">
                This is a complete request. Its own policy and cutoffs will be
                used.
              </Notice>
            ) : (
              <div className="fields">
                <label>
                  Policy
                  <select
                    value={form.starter}
                    onChange={(event) =>
                      setForm({ ...form, starter: event.target.value })
                    }
                  >
                    {starters.filter(([id]) => api.starters.includes(id)).map(([id, label]) => (
                      <option key={id} value={id}>
                        {label}
                      </option>
                    ))}
                  </select>
                </label>
                <label>
                  Action time
                  <input
                    inputMode="numeric"
                    value={form.at}
                    placeholder="10"
                    onChange={(event) =>
                      setForm({ ...form, at: event.target.value })
                    }
                  />
                </label>
                <label>
                  Known by
                  <input
                    inputMode="numeric"
                    value={form.known}
                    placeholder="15"
                    onChange={(event) =>
                      setForm({ ...form, known: event.target.value })
                    }
                  />
                </label>
              </div>
            ))}
          {error && <Notice tone="bad">{error}</Notice>}
          <button className="button primary" disabled={busy || !raw.trim()}>
            <Icon name="import" />
            {busy ? "Working…" : "Check and import"}
          </button>
          {done && (
            <Notice
              tone="good"
              action={
                can.read && (
                  <a
                    className="button"
                    href={href(project.id, "case", done.id)}
                  >
                    Open case
                  </a>
                )
              }
            >
              <b>Stored.</b> Keep this pin if you need to identify the exact
              content later.
              <Pin value={done.pin} label="pin" />
            </Notice>
          )}
        </form>
        <section className="panel">
          <header>
            <h2>What gets stored</h2>
          </header>
          <div className="prose">
            {mode === "playback" ? (
              <>
                <p>
                  Studio rebuilds the finding at each cutoff from your trace.
                  Everyone who can read this project will see its facts, agent
                  names and corrections.
                </p>
                <p>
                  <b>Action time</b> fixes when the decision was made.{" "}
                  <b>Known by</b> is the last moment to include. Both use the
                  clock in your trace.
                </p>
              </>
            ) : (
              <>
                <p>
                  Only the run name, source, status, durations and token counts
                  are accepted. Files with any other field are refused.
                </p>
                <p>
                  Sending the same run and data twice keeps one case. The same
                  run name with different data is refused.
                </p>
              </>
            )}
            <p>Importing never runs or repeats an action.</p>
            <a className="more" href={href(project.id, "connect")}>
              Send runs from Python
              <Icon name="next" />
            </a>
          </div>
        </section>
      </div>
    </PageShell>
  );
}
