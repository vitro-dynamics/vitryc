/**
 * Vitro shadcn Chart primitives built on Recharts.
 *
 * Mirrors the official shadcn/ui Chart API (`ChartConfig`, `ChartContainer`,
 * `ChartTooltip`, `ChartTooltipContent`, `ChartLegend`, `ChartLegendContent`)
 * while remaining 100% strict-CSP safe (no runtime `<style>` tag injection),
 * resize-flicker free, and aligned with Vitro's Paper / Ink / Signal Orange tokens.
 */
import * as React from "react";
import { Legend, Tooltip } from "recharts";
import { cn } from "../../lib/utils";

export type ChartConfig = Record<
  string,
  {
    label?: React.ReactNode;
    color?: string;
  }
>;

const ChartContext = React.createContext<{ config: ChartConfig } | null>(null);

export function useChart(): { config: ChartConfig } {
  const ctx = React.useContext(ChartContext);
  if (!ctx) {
    throw new Error("useChart must be used inside a <ChartContainer />");
  }
  return ctx;
}

export function ChartContainer({
  config,
  className,
  height = 220,
  children,
  "aria-label": ariaLabel,
}: {
  config: ChartConfig;
  className?: string;
  height?: number;
  children: React.ReactElement<{ width?: number; height?: number }>;
  "aria-label"?: string;
}) {
  const hostRef = React.useRef<HTMLDivElement>(null);
  const [width, setWidth] = React.useState(520);

  React.useEffect(() => {
    const el = hostRef.current;
    if (!el) return;
    const sync = () => {
      const next = Math.floor(el.getBoundingClientRect().width || el.clientWidth || 0);
      if (next > 0) setWidth(next);
    };
    sync();
    if (typeof ResizeObserver === "undefined") return;
    const ro = new ResizeObserver(sync);
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  const cssVars: Record<string, string> = {};
  for (const [key, item] of Object.entries(config)) {
    if (item.color) cssVars[`--color-${key}`] = item.color;
  }

  return (
    <ChartContext.Provider value={{ config }}>
      <div
        ref={hostRef}
        data-slot="chart"
        className={cn("vchart-container", className)}
        style={{ ...(cssVars as React.CSSProperties), height }}
        role="img"
        aria-label={ariaLabel}
      >
        {React.cloneElement(children, { width, height })}
      </div>
    </ChartContext.Provider>
  );
}

export const ChartTooltip = Tooltip;
export const ChartLegend = Legend;

export type TooltipEntry = {
  dataKey?: string | number;
  name?: string | number;
  value?: number | string;
  color?: string;
  payload?: Record<string, unknown>;
};

export function ChartTooltipContent({
  active,
  payload,
  label,
  valueFormatter,
  noteFormatter,
}: {
  active?: boolean;
  payload?: readonly TooltipEntry[];
  label?: string | number;
  valueFormatter?: (value: number | string, key: string, entry: TooltipEntry) => string;
  noteFormatter?: (row: Record<string, unknown>) => string | null;
}) {
  const { config } = useChart();
  if (!active || !payload || payload.length === 0) return null;

  const firstRow = payload[0]?.payload;
  const note = firstRow && noteFormatter ? noteFormatter(firstRow) : null;

  return (
    <div className="vchart-tooltip">
      {label !== undefined && label !== "" && (
        <div className="vchart-tooltip-label">{String(label)}</div>
      )}
      <div className="vchart-tooltip-rows">
        {payload.map((entry, idx) => {
          const key = String(entry.dataKey ?? entry.name ?? idx);
          const meta = config[key];
          const color = meta?.color ?? entry.color ?? "var(--chart-1)";
          const displayLabel = meta?.label ?? entry.name ?? key;
          const rawVal = entry.value ?? 0;
          const formatted = valueFormatter
            ? valueFormatter(rawVal, key, entry)
            : typeof rawVal === "number"
              ? rawVal.toLocaleString("en-US")
              : String(rawVal);
          return (
            <div className="vchart-tooltip-row" key={`${key}-${idx}`}>
              <span className="vchart-tooltip-name">
                <i className="vchart-swatch" style={{ background: color }} />
                {displayLabel}
              </span>
              <span className="vchart-tooltip-val">{formatted}</span>
            </div>
          );
        })}
      </div>
      {note && <div className="vchart-foot">{note}</div>}
    </div>
  );
}

export function ChartLegendBar({
  items,
}: {
  items: Array<{ label: string; color: string }>;
}) {
  return (
    <div className="vchart-legend" aria-hidden="true">
      {items.map((item) => (
        <span className="vchart-legend-item" key={item.label}>
          <i className="vchart-swatch" style={{ background: item.color }} />
          {item.label}
        </span>
      ))}
    </div>
  );
}
