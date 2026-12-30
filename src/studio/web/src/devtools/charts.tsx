/**
 * DevTools execution telemetry visualization (Vitro shadcn Charts + Recharts).
 *
 * Horizontal grouped bar chart comparing Original vs. Safe Replay step latency
 * or token usage, with click-to-inspect URL synchronization and zero neon green.
 */
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  XAxis,
  YAxis,
} from "recharts";
import {
  ChartContainer,
  ChartLegendBar,
  ChartTooltip,
  ChartTooltipContent,
  type ChartConfig,
} from "../components/ui/chart";
import type { ChartMetric } from "../workspace/hooks";
import type { DevRunDetail, DevSpan } from "./types";

type Row = {
  seq: number;
  label: string;
  name: string;
  original: number;
  current: number;
  status: string;
  effect: string;
  overridden: boolean;
  replayed: boolean;
};

const CONFIG: ChartConfig = {
  original: { label: "Original", color: "var(--chart-2)" },
  current: { label: "Safe replay", color: "var(--chart-1)" },
};

const SINGLE_CONFIG: ChartConfig = {
  current: { label: "Recorded", color: "var(--chart-2)" },
};

function measure(span: DevSpan | undefined, metric: ChartMetric): number {
  if (!span) return 0;
  return metric === "latency"
    ? Math.max(0, span.latency_ms)
    : Math.max(0, (span.input_tokens ?? 0) + (span.output_tokens ?? 0));
}

function barFill(row: Row, hasParent: boolean, selectedSeq: number | undefined): string {
  if (row.status === "blocked") return "var(--bad)";
  if (row.overridden) return "var(--chart-1)";
  if (row.replayed) return "var(--chart-4)";
  if (hasParent) return "var(--chart-3)";
  return row.seq === selectedSeq ? "var(--chart-1)" : "var(--chart-2)";
}

export function StepTelemetryChart({
  run,
  parent,
  metric,
  selectedSeq,
  onMetricChange,
  onSelectStep,
}: {
  run: DevRunDetail;
  parent: DevRunDetail | undefined;
  metric: ChartMetric;
  selectedSeq: number | undefined;
  onMetricChange: (next: ChartMetric) => void;
  onSelectStep: (seq: number) => void;
}) {
  const left = new Map((parent?.spans ?? []).map((s) => [s.seq, s]));
  const right = new Map(run.spans.map((s) => [s.seq, s]));
  const seqs = [...new Set([...left.keys(), ...right.keys()])].sort((a, b) => a - b);
  if (!seqs.length) return null;

  const hasParent = Boolean(parent);
  const rows: Row[] = seqs.map((seq) => {
    const before = left.get(seq);
    const after = right.get(seq);
    const name = after?.name ?? before?.name ?? `step-${seq}`;
    const shortName = name.length > 20 ? `${name.slice(0, 18)}…` : name;
    return {
      seq,
      label: `#${seq} ${shortName}`,
      name,
      original: measure(before, metric),
      current: measure(after, metric),
      status: after?.status ?? "absent",
      effect: after?.effect ?? before?.effect ?? "read",
      overridden: Boolean(after?.overridden),
      replayed: Boolean(after?.replayed_from_span_id),
    };
  });

  const unit = metric === "latency" ? "ms" : "tok";
  const chartHeight = Math.max(170, Math.min(340, rows.length * (hasParent ? 46 : 34) + 38));

  return (
    <section className="vchart-card" aria-label="Step telemetry chart">
      <div className="vchart-head">
        <div>
          <span className="vchart-kicker">Execution profile</span>
          <h3>
            {hasParent
              ? `Original vs. Safe Replay by step (${unit})`
              : `Step ${metric === "latency" ? "latency" : "token"} profile (${unit})`}
          </h3>
        </div>
        <div className="vchart-controls">
          <div className="segments" role="group" aria-label="Telemetry metric">
            <button
              aria-pressed={metric === "latency"}
              onClick={() => onMetricChange("latency")}
            >
              Latency (ms)
            </button>
            <button
              aria-pressed={metric === "tokens"}
              onClick={() => onMetricChange("tokens")}
            >
              Tokens
            </button>
          </div>
        </div>
      </div>

      <ChartContainer
        config={hasParent ? CONFIG : SINGLE_CONFIG}
        height={chartHeight}
        aria-label={`Horizontal bar chart of step ${metric}`}
      >
        <BarChart
          data={rows}
          layout="vertical"
          margin={{ top: 4, right: 20, bottom: 4, left: 8 }}
          barGap={3}
        >
          <CartesianGrid horizontal={false} strokeDasharray="2 3" />
          <XAxis
            type="number"
            allowDecimals={false}
            tickLine={false}
            axisLine={{ stroke: "var(--line)" }}
            tickFormatter={(v: number) => `${v}${metric === "latency" ? "ms" : ""}`}
          />
          <YAxis
            type="category"
            dataKey="label"
            width={154}
            tickLine={false}
            axisLine={false}
          />
          <ChartTooltip
            cursor={{ fill: "var(--well)", fillOpacity: 0.6 }}
            content={
              <ChartTooltipContent
                valueFormatter={(val) =>
                  `${Number(val).toLocaleString("en-US")} ${unit}`
                }
                noteFormatter={(row) => {
                  if (row.status === "blocked") {
                    return "Write lock active · 0 live writes executed";
                  }
                  if (row.overridden) {
                    return "Patched override · click bar to inspect";
                  }
                  if (row.replayed) {
                    return "Replayed from cassette · 0 ms live I/O";
                  }
                  return `Effect: ${String(row.effect)} · Status: ${String(row.status)}`;
                }}
              />
            }
          />
          {hasParent && (
            <Bar
              dataKey="original"
              fill="var(--chart-2)"
              fillOpacity={0.38}
              barSize={12}
              isAnimationActive={false}
              onClick={(entry) => {
                const row = entry as unknown as Row;
                if (typeof row?.seq === "number") onSelectStep(row.seq);
              }}
            />
          )}
          <Bar
            dataKey="current"
            fill="var(--chart-1)"
            barSize={hasParent ? 12 : 16}
            isAnimationActive={false}
            onClick={(entry) => {
              const row = entry as unknown as Row;
              if (typeof row?.seq === "number") onSelectStep(row.seq);
            }}
          >
            {rows.map((row) => (
              <Cell
                key={row.seq}
                fill={barFill(row, hasParent, selectedSeq)}
                stroke={row.seq === selectedSeq ? "var(--ink)" : "none"}
                strokeWidth={row.seq === selectedSeq ? 1.5 : 0}
              />
            ))}
          </Bar>
        </BarChart>
      </ChartContainer>

      <ChartLegendBar
        items={
          hasParent
            ? [
                { label: "Original", color: "var(--chart-2)" },
                { label: "Replayed (0 ms)", color: "var(--chart-4)" },
                { label: "Patched override", color: "var(--chart-1)" },
                { label: "Recomputed", color: "var(--chart-3)" },
                { label: "Write locked", color: "var(--bad)" },
              ]
            : [
                { label: "Recorded step", color: "var(--chart-2)" },
                { label: "Selected step", color: "var(--chart-1)" },
                { label: "Write locked", color: "var(--bad)" },
              ]
        }
      />
      <p className="vchart-foot">
        Click any step bar to jump straight to its payload diff and update the shareable URL.
      </p>
    </section>
  );
}
