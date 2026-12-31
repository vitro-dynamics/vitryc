import { UiBadge } from "@/components/ui/badge";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { Notice } from "../shared/ui";
import type { DevRunDetail, DevSpan, RunComparison } from "./types";

const value = (v: unknown) => (v == null ? "—" : typeof v === "string" ? v : JSON.stringify(v));
const delta = (n: number) => `(${n >= 0 ? "+" : ""}${n})`;

function statusTone(status: string): "clear" | "violation" | "default" {
  if (status === "ok" || status === "replayed" || status === "clear") return "clear";
  if (status === "blocked" || status === "error" || status === "violation") return "violation";
  return "default";
}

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
    <div className="diff-box space-y-3" aria-label={diff ? "Original vs Fork comparison" : "Run outcome"}>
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
        <div className="space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="text-sm font-semibold text-foreground">Original vs. Fork Comparison</h3>
            <span className="font-mono text-xs text-muted-foreground">
              {diff.replayed_steps} replayed · {diff.diverged_steps} diverged
            </span>
          </div>
          <div className="border border-border bg-background">
            <Table className="diff-table">
              <TableHeader>
                <TableRow className="bg-muted/60 hover:bg-muted/60">
                  <TableHead className="font-mono text-xs">Measurement</TableHead>
                  <TableHead className="font-mono text-xs">
                    Original · {diff.original_run_id.slice(0, 8)}
                  </TableHead>
                  <TableHead className="font-mono text-xs">Fork · {diff.mode}</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {metrics.map(([label, left, right, change]) => (
                  <TableRow key={label}>
                    <th scope="row" className="px-3 py-2 text-left font-mono text-xs font-medium text-muted-foreground">
                      {label}
                    </th>
                    <TableCell className="font-mono text-xs">{left}</TableCell>
                    <TableCell
                      className={`font-mono text-xs ${left !== right ? "different font-semibold text-primary" : ""}`}
                    >
                      {right}
                      {change !== undefined && ` ${delta(change)}`}
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
          <p className="text-xs text-muted-foreground">
            Recorded totals include replayed tokens, not billed usage.
          </p>
        </div>
      ) : (
        <dl className="run-metrics grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
          {metrics.map(([label, , right]) => (
            <div key={label} className="border border-border bg-background px-3 py-2">
              <dt className="font-mono text-[10px] tracking-wider text-muted-foreground uppercase">
                {label}
              </dt>
              <dd className="mt-1 truncate font-mono text-sm font-semibold text-foreground">
                {right}
              </dd>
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
  compact,
}: {
  step: DevSpan | undefined;
  calls: ReturnType<typeof lane>;
  note?: string;
  compact?: boolean;
}) {
  if (!step)
    return (
      <span className="trace-call absent block text-xs text-muted-foreground">
        No call{note && <span className="trace-note ml-1 font-mono text-[10px]">{note}</span>}
      </span>
    );
  const parent = step.parent_id ? calls.byId.get(step.parent_id) : null;
  return (
    <span className="trace-call flex min-w-0 flex-col gap-1">
      <span className="call-name truncate text-xs font-semibold text-foreground">
        {step.parent_id && (
          <span className="font-mono text-[10px] text-muted-foreground">
            {parent ? `#${parent.seq} ↳ ` : "↳ "}
          </span>
        )}
        <strong>{step.name}</strong>
      </span>
      <span className="call-meta flex flex-wrap items-center gap-1.5 font-mono text-[10px] text-muted-foreground">
        <span>
          {step.kind} · {step.effect}
          {!compact ? ` · ${step.latency_ms} ms` : ""}
        </span>
        <UiBadge variant={statusTone(step.status)}>{step.status}</UiBadge>
        {step.overridden && <UiBadge variant="default">overridden</UiBadge>}
      </span>
      {note && (
        <span className="trace-note font-mono text-[10px] font-medium text-primary">
          {note}
        </span>
      )}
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
  compact = false,
}: Pair & {
  diff: RunComparison | undefined;
  seq: number | undefined;
  choose: (seq: number) => void;
  busy: boolean;
  compact?: boolean;
}) {
  const left = lane(parent),
    right = lane(run);
  // Sequence aligns positions, not identities. A branch can skip calls or replace one tool with another.
  const positions = [...new Set([...left.bySeq.keys(), ...right.bySeq.keys()])].sort(
    (a, b) => a - b,
  );
  const changes = new Map(diff?.steps.map((s) => [s.seq, s.changed_fields]));
  return (
    <Card className="trace-map gap-0 py-0">
      <CardHeader className="border-b border-border px-4 py-3">
        <div className="flex items-center justify-between gap-2">
          <CardTitle className="text-sm">Execution map</CardTitle>
          <span className="font-mono text-[11px] text-muted-foreground">
            {positions.length} step{positions.length === 1 ? "" : "s"}
          </span>
        </div>
        <CardDescription className="text-[11px]">
          {parent
            ? "Select any step to compare Original vs. Fork payloads."
            : "Select any step to inspect inputs, prompts & outputs."}
        </CardDescription>
      </CardHeader>
      <CardContent className="p-2">
        {!positions.length && (
          <p className="px-2 py-3 text-xs text-muted-foreground">No calls were recorded.</p>
        )}
        <ol className="span-chain space-y-1" aria-label="Execution steps">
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
            const active = n === seq;
            return (
              <li key={n}>
                <button
                  type="button"
                  className={`span-node flex w-full items-start gap-2.5 border px-2.5 py-2 text-left transition-colors ${
                    active
                      ? "border-primary border-l-3 border-l-primary bg-primary/5"
                      : "border-transparent hover:border-border hover:bg-muted/50"
                  }`}
                  aria-pressed={active}
                  disabled={busy}
                  onClick={() => choose(n)}
                >
                  <span className="step-number mt-0.5 shrink-0 font-mono text-[11px] font-semibold text-primary">
                    #{n}
                  </span>
                  <div className="min-w-0 flex-1 space-y-1.5">
                    {parent && !compact && <Call step={before} calls={left} />}
                    <Call
                      step={after}
                      calls={right}
                      compact={compact}
                      note={[before && before.id === run.forked_from_span_id && "Fork point", note]
                        .filter(Boolean)
                        .join(" · ")}
                    />
                  </div>
                </button>
              </li>
            );
          })}
        </ol>
      </CardContent>
    </Card>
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
    <div className="payloads space-y-4">
      <div className="payload-row grid gap-3 sm:grid-cols-2">
        {pair.map((s, i) => (
          <div key={i} className="border border-border bg-background px-3 py-2.5">
            <h3 className="text-xs font-semibold text-foreground">
              {parent ? (i ? "Fork" : "Original") : "Recorded call"} · {s?.name ?? "No call"}
            </h3>
            {s && (
              <p className="mt-1 font-mono text-[11px] text-muted-foreground">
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
          <section
            key={key}
            className={`space-y-1.5 ${differs ? "changed-field" : ""}`}
            aria-label={label}
          >
            <h3 className="font-mono text-[11px] font-semibold tracking-wider text-muted-foreground uppercase">
              {label}
              {differs && <span className="ml-1.5 text-primary">· changed</span>}
            </h3>
            <div className={`payload-row grid gap-3 ${parent ? "sm:grid-cols-2" : ""}`}>
              {rendered.map((text, i) => (
                <pre
                  className="code-block overflow-x-auto border border-border bg-background p-3 font-mono text-xs leading-relaxed"
                  key={i}
                >
                  {differs && rendered[1 - i] !== undefined
                    ? highlight(text, rendered[1 - i]!)
                    : text}
                </pre>
              ))}
            </div>
          </section>
        );
      })}
      <section className="space-y-1.5" aria-label="Run evidence">
        <h3 className="font-mono text-[11px] font-semibold tracking-wider text-muted-foreground uppercase">
          Run evidence
        </h3>
        <div className={`payload-row grid gap-3 ${parent ? "sm:grid-cols-2" : ""}`}>
          {(parent ? [parent, run] : [run]).map((r) => (
            <pre
              key={r.id}
              className="code-block overflow-x-auto border border-border bg-background p-3 font-mono text-xs leading-relaxed"
            >
              {JSON.stringify(r.evidence, null, 2)}
            </pre>
          ))}
        </div>
      </section>
      <details className="border border-border bg-background px-3 py-2 text-xs">
        <summary className="cursor-pointer font-medium text-foreground">
          Call IDs and recorded overrides
        </summary>
        <div className={`payload-row mt-2 grid gap-3 ${parent ? "sm:grid-cols-2" : ""}`}>
          {pair.map((s, i) => (
            <pre
              className="code-block overflow-x-auto border border-border bg-card p-3 font-mono text-xs"
              key={i}
            >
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
