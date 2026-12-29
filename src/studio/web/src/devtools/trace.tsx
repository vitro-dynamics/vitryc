import { Notice } from "../shared/ui";
import type { DevRunDetail, DevSpan, RunComparison } from "./types";

const value = (v: unknown) => (v == null ? "—" : typeof v === "string" ? v : JSON.stringify(v));
const delta = (n: number) => `(${n >= 0 ? "+" : ""}${n})`;

export function Outcome({ run, diff }: { run: DevRunDetail; diff: RunComparison | undefined }) {
  const summary = diff?.summary;
  const simulated = run.mode === "simulation";
  const metrics = [
    [
      "Decision",
      value(summary?.decision.original),
      simulated ? "Not computed" : value(run.decision),
    ],
    [
      "Recorded finding",
      value(summary?.evidence.original),
      simulated ? "unknown" : value(run.evidence_status),
    ],
    ["Run status", value(summary?.status.original), run.status],
    ["Input tokens", summary?.input_tokens.original, run.input_tokens, summary?.input_tokens.delta],
    [
      "Output tokens",
      summary?.output_tokens.original,
      run.output_tokens,
      summary?.output_tokens.delta,
    ],
    ["Latency (ms)", summary?.latency_ms.original, run.latency_ms],
  ] as const;
  return (
    <div className="diff-box" aria-label={diff ? "Original vs Fork comparison" : "Run outcome"}>
      {simulated && (
        <Notice>Simulation only. No runner recomputed a decision or verified the evidence.</Notice>
      )}
      {run.status === "blocked" && (
        <Notice>
          Execution blocked. A decision or clear finding does not mean the action completed.
        </Notice>
      )}
      {run.status === "error" && (
        <Notice tone="bad">
          Execution failed. Inspect the recorded errors before drawing conclusions.
        </Notice>
      )}
      {diff ? (
        <>
          <div className="panel-bar">
            <h3>Original vs. Fork Comparison</h3>
            <span className="mono">
              {diff.replayed_steps} replayed · {diff.diverged_steps} diverged
            </span>
          </div>
          <table className="diff-table">
            <thead>
              <tr>
                <th>Measurement</th>
                <th>Original · {diff.original_run_id.slice(0, 8)}</th>
                <th>Fork · {diff.mode}</th>
              </tr>
            </thead>
            <tbody>
              {metrics.map(([label, left, right, change]) => (
                <tr key={label}>
                  <th scope="row">{label}</th>
                  <td>{left}</td>
                  <td className={left !== right ? "different" : ""}>
                    {right}
                    {change !== undefined && ` ${delta(change)}`}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="minor">Recorded totals include replayed tokens, not billed usage.</p>
        </>
      ) : (
        <dl className="run-metrics">
          {metrics.map(([label, , right]) => (
            <div key={label}>
              <dt className="mono">{label}</dt>
              <dd>{right}</dd>
            </div>
          ))}
        </dl>
      )}
    </div>
  );
}

function lane(run: DevRunDetail | undefined) {
  const calls = run?.spans ?? [];
  return {
    bySeq: new Map(calls.map((s) => [s.seq, s])),
    byId: new Map(calls.map((s) => [s.id, s])),
  };
}

function Call({
  step,
  calls,
  note,
}: {
  step: DevSpan | undefined;
  calls: ReturnType<typeof lane>;
  note?: string;
}) {
  if (!step)
    return (
      <span className="trace-call absent">
        No call{note && <span className="trace-note mono">{note}</span>}
      </span>
    );
  const parent = step.parent_id ? calls.byId.get(step.parent_id) : null;
  return (
    <span className="trace-call">
      <span className="call-name">
        {step.parent_id && (
          <span className="mono">{parent ? `#${parent.seq} ↳ ` : "Parent unavailable · "}</span>
        )}
        <strong>{step.name}</strong>
      </span>
      <span className="call-meta mono">
        {step.kind} · {step.effect} · {step.latency_ms} ms
      </span>
      <span className={`pill ${step.status}`}>{step.status}</span>
      {step.overridden && <span className="pill override">overridden</span>}
      {note && <span className="trace-note mono">{note}</span>}
    </span>
  );
}

type Pair = { run: DevRunDetail; parent: DevRunDetail | undefined };
export function ExecutionMap({
  run,
  parent,
  diff,
  seq,
  choose,
  busy,
}: Pair & {
  diff: RunComparison | undefined;
  seq: number | undefined;
  choose: (seq: number) => void;
  busy: boolean;
}) {
  const left = lane(parent),
    right = lane(run);
  // Sequence aligns positions, not identities. A branch can skip calls or replace one tool with another.
  const positions = [...new Set([...left.bySeq.keys(), ...right.bySeq.keys()])].sort(
    (a, b) => a - b,
  );
  const changes = new Map(diff?.steps.map((s) => [s.seq, s.changed_fields]));
  return (
    <div className="devtools-panel trace-map">
      <h2>Execution map</h2>
      <p className="minor">
        Lines show call order. ↳ identifies a recorded parent call.
        {parent && " Columns align by step number, not causality."}
      </p>
      {!positions.length && <p>No calls were recorded.</p>}
      {parent && (
        <div className="trace-head mono">
          <span>Original</span>
          <span>Fork</span>
        </div>
      )}
      <ol className="span-chain" aria-label="Execution steps">
        {positions.map((n) => {
          const before = left.bySeq.get(n),
            after = right.bySeq.get(n);
          const labels = changes.get(n)?.filter((key) => key !== "status") ?? [];
          const note = !parent
            ? ""
            : !after
              ? "Removed"
              : !before
                ? "Added"
                : before.name !== after.name
                  ? "Different call"
                  : after.status === "uncomputed"
                    ? "Not recomputed"
                    : labels.length
                      ? `Changed: ${labels.join(", ")}`
                      : "";
          return (
            <li key={n}>
              <button
                className="span-node"
                aria-pressed={n === seq}
                disabled={busy}
                onClick={() => choose(n)}
              >
                <span className="mono step-number">#{n}</span>
                {parent && <Call step={before} calls={left} />}
                <Call
                  step={after}
                  calls={right}
                  note={[before && before.id === run.forked_from_span_id && "Fork point", note]
                    .filter(Boolean)
                    .join(" · ")}
                />
              </button>
            </li>
          );
        })}
      </ol>
    </div>
  );
}

const fields = [
  ["input", "Input"],
  ["context", "Context / Prompt"],
  ["output", "Output"],
  ["model", "Model"],
  ["error", "Error"],
] as const;

// Highlight the edited region without building a quadratic line diff for long prompts.
function highlight(text: string, other: string) {
  const lines = text.split("\n");
  const previous = other.split("\n");
  const limit = Math.min(lines.length, previous.length);
  let first = 0,
    tail = 0;
  while (first < limit && lines[first] === previous[first]) first++;
  while (tail < limit - first && lines.at(-1 - tail) === previous.at(-1 - tail)) tail++;
  const end = lines.length - tail;
  if (first === end) return text;
  return (
    <>
      {first > 0 && lines.slice(0, first).join("\n") + "\n"}
      <mark>{lines.slice(first, end).join("\n")}</mark>
      {tail > 0 && "\n" + lines.slice(end).join("\n")}
    </>
  );
}

export function Inspector({
  before,
  span,
  changed,
  parent,
  run,
}: Pair & {
  before: DevSpan | undefined;
  span: DevSpan | undefined;
  changed: string[];
}) {
  const pair = parent ? [before, span] : [span];
  return (
    <div className="payloads">
      <div className="payload-row">
        {pair.map((s, i) => (
          <div key={i}>
            <h3>
              {parent ? (i ? "Fork" : "Original") : "Recorded call"} · {s?.name ?? "No call"}
            </h3>
            {s && (
              <p className="mono">
                {s.status} · {s.input_tokens} in / {s.output_tokens} out · {s.latency_ms} ms
              </p>
            )}
          </div>
        ))}
      </div>
      {fields.map(([key, label]) => {
        const differs = changed.includes(key);
        if (!differs && pair.every((s) => s?.[key] == null) && (key === "model" || key === "error"))
          return null;
        const rendered = pair.map((s) => {
          if (!s) return "No call";
          if (s.status === "uncomputed" && key !== "error") return "Not computed";
          return JSON.stringify(s[key], null, 2);
        });
        return (
          <section key={key} className={differs ? "changed-field" : ""} aria-label={label}>
            <h3>
              {label}
              {differs && <span className="mono"> · changed</span>}
            </h3>
            <div className="payload-row">
              {rendered.map((text, i) => (
                <pre className="code-block" key={i}>
                  {differs && rendered[1 - i] !== undefined
                    ? highlight(text, rendered[1 - i]!)
                    : text}
                </pre>
              ))}
            </div>
          </section>
        );
      })}
      <section aria-label="Run evidence">
        <h3>Run evidence</h3>
        <div className="payload-row">
          {(parent ? [parent, run] : [run]).map((r) => (
            <pre key={r.id} className="code-block">
              {JSON.stringify(r.evidence, null, 2)}
            </pre>
          ))}
        </div>
      </section>
      <details>
        <summary>Call IDs and recorded overrides</summary>
        <div className="payload-row">
          {pair.map((s, i) => (
            <pre className="code-block" key={i}>
              {s
                ? JSON.stringify(
                    {
                      id: s.id,
                      parent: s.parent_id,
                      replayed_from: s.replayed_from_span_id,
                      overrides: (parent && !i ? parent : run).overrides,
                    },
                    null,
                    2,
                  )
                : "No call"}
            </pre>
          ))}
        </div>
      </details>
    </div>
  );
}
