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

type Pair = { run: DevRunDetail; parent: DevRunDetail | undefined };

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
            <h3 className="text-sm font-semibold text-foreground">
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
