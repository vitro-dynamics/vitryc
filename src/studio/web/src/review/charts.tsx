/**
 * Overview & Two-Clock Playback visualizations (Vitro shadcn Charts + Recharts).
 *
 * Strictly discrete encodings — never continuous range sliders for discrete
 * bitemporal clocks — with direct click-to-drill-down via TanStack Router.
 */
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ReferenceLine,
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
import type { Item, Playback, Status } from "../client/types";
import { everything, statusLabel } from "../shared/format";
import { filterToSearch, useStudioNavigate } from "../workspace/hooks";
import { useWorkspace } from "../workspace/context";

const VERDICT_CONFIG: ChartConfig = {
  violation: { label: "Violation / Error", color: "var(--chart-1)" },
  unknown: { label: "Unknown", color: "var(--wait)" },
  clear: { label: "Clear / Ok", color: "var(--chart-3)" },
};

/**
 * Stacked horizontal comparison of Policy Playbacks vs. Captured Runs.
 * Clicking any segment opens the filtered Cases queue in the URL.
 */
export function OverviewVerdictChart({ items }: { items: Item[] }) {
  const { project } = useWorkspace();
  const navigate = useStudioNavigate();
  if (!items.length) return null;

  const playbacks = items.filter((i) => i.kind === "playback");
  const captures = items.filter((i) => i.kind === "capture");

  const data = [
    {
      group: "Policy playbacks",
      kind: "playback" as const,
      violation: playbacks.filter((i) => i.status === "violation").length,
      unknown: playbacks.filter((i) => i.status === "unknown").length,
      clear: playbacks.filter((i) => i.status === "clear").length,
    },
    {
      group: "Captured runs",
      kind: "capture" as const,
      violation: captures.filter((i) => i.status === "error").length,
      unknown: 0,
      clear: captures.filter((i) => i.status === "ok").length,
    },
  ];

  const drill = (kind: Item["kind"], bucket: "violation" | "unknown" | "clear") => {
    const status: Status =
      kind === "capture"
        ? bucket === "violation"
          ? "error"
          : "ok"
        : bucket;
    navigate.go(
      project.id,
      "cases",
      "",
      filterToSearch({ ...everything, kind, status }),
    );
  };

  return (
    <section className="vchart-card overview-charts" aria-label="Verdict breakdown chart">
      <div className="vchart-head">
        <div>
          <span className="vchart-kicker">Three-valued verdict distribution</span>
          <h3>Policy findings vs. captured runs</h3>
        </div>
        <span className="vchart-interactive-hint">Click any bar to filter queue</span>
      </div>
      <ChartContainer
        config={VERDICT_CONFIG}
        height={132}
        aria-label="Stacked horizontal bar chart of policy verdicts and captured runs"
      >
        <BarChart
          data={data}
          layout="vertical"
          margin={{ top: 6, right: 18, bottom: 6, left: 6 }}
          barCategoryGap={18}
        >
          <CartesianGrid horizontal={false} strokeDasharray="2 3" />
          <XAxis
            type="number"
            allowDecimals={false}
            tickLine={false}
            axisLine={{ stroke: "var(--line)" }}
          />
          <YAxis
            type="category"
            dataKey="group"
            width={132}
            tickLine={false}
            axisLine={false}
          />
          <ChartTooltip
            cursor={{ fill: "var(--well)", fillOpacity: 0.6 }}
            content={
              <ChartTooltipContent
                valueFormatter={(val) => `${Number(val).toLocaleString("en-US")} cases`}
              />
            }
          />
          <Bar
            dataKey="violation"
            stackId="v"
            fill="var(--chart-1)"
            barSize={20}
            isAnimationActive={false}
            onClick={(entry) => {
              const row = entry as unknown as (typeof data)[number];
              if (row?.kind) drill(row.kind, "violation");
            }}
          />
          <Bar
            dataKey="unknown"
            stackId="v"
            fill="var(--wait)"
            barSize={20}
            isAnimationActive={false}
            onClick={(entry) => {
              const row = entry as unknown as (typeof data)[number];
              if (row?.kind === "playback") drill("playback", "unknown");
            }}
          />
          <Bar
            dataKey="clear"
            stackId="v"
            fill="var(--chart-3)"
            barSize={20}
            isAnimationActive={false}
            onClick={(entry) => {
              const row = entry as unknown as (typeof data)[number];
              if (row?.kind) drill(row.kind, "clear");
            }}
          />
        </BarChart>
      </ChartContainer>
      <ChartLegendBar
        items={[
          { label: "Violation / Run error", color: "var(--chart-1)" },
          { label: "Unknown (fail-closed)", color: "var(--wait)" },
          { label: "Clear / Run ok", color: "var(--chart-3)" },
        ]}
      />
    </section>
  );
}

const CLOCK_CONFIG: ChartConfig = {
  records: { label: "Visible records", color: "var(--chart-2)" },
};

const statusColor = (status: Status) =>
  status === "violation" || status === "error"
    ? "var(--chart-1)"
    : status === "unknown"
      ? "var(--wait)"
      : "var(--chart-3)";

/**
 * Discrete point-in-time cutoff chart for Two-Clock playback.
 * Strictly discrete categorical axis (T10, T12, T15) — never a continuous slider.
 */
export function DiscreteClockChart({
  view,
  before,
  after,
  locked,
  onPick,
}: {
  view: Playback;
  before: number;
  after: number;
  locked: boolean;
  onPick: (known: number) => void;
}) {
  if (view.frames.length < 2) return null;

  const data = view.frames.map((frame) => ({
    known: frame.known,
    label: `T${frame.known}`,
    records: frame.events.length,
    status: frame.status,
    statusText: statusLabel[frame.status],
    isAfter: frame.known === after,
    isBefore: frame.known === before,
  }));

  const actionCutoff = view.frames.find((f) => f.known === view.at);

  return (
    <div className="vchart-card" aria-label="Discrete cutoff evidence chart">
      <div className="vchart-head">
        <div>
          <span className="vchart-kicker">Discrete knowledge cutoffs</span>
          <h3>Visible evidence &amp; policy verdict at each cutoff</h3>
        </div>
        <span className="vchart-interactive-hint">
          {locked ? "Locked while saving" : "Click a discrete cutoff bar"}
        </span>
      </div>
      <ChartContainer
        config={CLOCK_CONFIG}
        height={176}
        aria-label="Discrete categorical bar chart of visible records and policy verdict at each knowledge cutoff"
      >
        <BarChart
          data={data}
          margin={{ top: 10, right: 16, bottom: 4, left: -12 }}
          barCategoryGap="28%"
        >
          <CartesianGrid vertical={false} strokeDasharray="2 3" />
          <XAxis
            dataKey="label"
            tickLine={false}
            axisLine={{ stroke: "var(--line)" }}
          />
          <YAxis
            allowDecimals={false}
            tickLine={false}
            axisLine={false}
          />
          {actionCutoff && (
            <ReferenceLine
              x={`T${actionCutoff.known}`}
              stroke="var(--ink)"
              strokeDasharray="3 3"
              label={{
                value: `Action T${view.at}`,
                position: "top",
                fill: "var(--dim)",
                fontSize: 10,
              }}
            />
          )}
          <ChartTooltip
            cursor={{ fill: "var(--well)", fillOpacity: 0.6 }}
            content={
              <ChartTooltipContent
                valueFormatter={(val) => `${Number(val)} visible records`}
                noteFormatter={(row) =>
                  `Verdict at ${String(row.label)}: ${String(row.statusText)}${row.isAfter ? " · selected later view" : row.isBefore ? " · selected earlier view" : ""}`
                }
              />
            }
          />
          <Bar
            dataKey="records"
            barSize={28}
            isAnimationActive={false}
            onClick={(entry) => {
              if (locked) return;
              const row = entry as unknown as (typeof data)[number];
              if (typeof row?.known === "number") onPick(row.known);
            }}
          >
            {data.map((row) => (
              <Cell
                key={row.known}
                fill={statusColor(row.status)}
                fillOpacity={row.isAfter || row.isBefore ? 1 : 0.62}
                stroke={row.isAfter ? "var(--ink)" : row.isBefore ? "var(--edge)" : "none"}
                strokeWidth={row.isAfter ? 2 : row.isBefore ? 1.5 : 0}
              />
            ))}
          </Bar>
        </BarChart>
      </ChartContainer>
      <ChartLegendBar
        items={[
          { label: "Clear", color: "var(--chart-3)" },
          { label: "Unknown", color: "var(--wait)" },
          { label: "Violation", color: "var(--chart-1)" },
        ]}
      />
    </div>
  );
}
