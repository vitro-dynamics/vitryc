import type { Disposition, Item, Status } from "../client/types";

export const statusLabel: Record<Status, string> = {
  clear: "Clear",
  unknown: "Unknown",
  violation: "Violation",
  ok: "Run ok",
  error: "Run error",
};
export const dispositionLabel: Record<Disposition, string> = {
  open: "Open",
  escalate: "Escalated",
  resolved: "Resolved",
};
export const kindLabel: Record<Item["kind"], string> = {
  playback: "Policy playback",
  capture: "Captured run",
};

/** Traces may use any integer clock. From 2001 on, Unix seconds read as a UTC date. */
export const clock = (t: number) =>
  t >= 1e9 && t < 1e11
    ? `${new Date(t * 1000).toISOString().slice(0, 19).replace("T", " ").replace(/:00$/, "")} UTC`
    : `T${t}`;

export const needsAttention = (item: Item) =>
  item.disposition === "escalate" ||
  (item.disposition === "open" &&
    item.status !== "clear" &&
    item.status !== "ok");

export type Filter = {
  query: string;
  kind: "all" | Item["kind"];
  status: "all" | "attention" | Status;
  disposition: "all" | Disposition;
};
export const everything: Filter = {
  query: "",
  kind: "all",
  status: "all",
  disposition: "all",
};
export function matches(item: Item, filter: Filter) {
  const words = [
    item.title,
    item.run,
    item.source,
    item.id,
    kindLabel[item.kind],
    statusLabel[item.status],
    dispositionLabel[item.disposition],
  ]
    .join(" ")
    .toLowerCase();
  return (
    (filter.kind === "all" || item.kind === filter.kind) &&
    (filter.disposition === "all" || item.disposition === filter.disposition) &&
    (filter.status === "all" ||
      (filter.status === "attention"
        ? needsAttention(item)
        : item.status === filter.status)) &&
    filter.query
      .toLowerCase()
      .split(/\s+/)
      .every((word) => words.includes(word))
  );
}

export const plural = (n: number, one: string, many = `${one}s`) =>
  `${n.toLocaleString("en-US")} ${n === 1 ? one : many}`;

export function duration(ms: number) {
  if (ms < 1000) return `${ms} ms`;
  if (ms < 60_000) return `${(ms / 1000).toFixed(ms < 10_000 ? 2 : 1)} s`;
  const seconds = Math.floor(ms / 1000);
  const [h, m, s] = [
    Math.floor(seconds / 3600),
    Math.floor(seconds / 60) % 60,
    seconds % 60,
  ];
  return h ? `${h} h ${m} min` : `${m} min ${s} s`;
}

export function ago(stamp: string, now = Date.now()) {
  const time = Date.parse(stamp);
  if (Number.isNaN(time)) return stamp;
  const minutes = Math.round((now - time) / 60_000);
  if (minutes < 1) return "just now";
  if (minutes < 60) return `${minutes}m ago`;
  if (minutes < 1440) return `${Math.floor(minutes / 60)}h ago`;
  if (minutes < 10_080) return `${Math.floor(minutes / 1440)}d ago`;
  return new Date(time).toLocaleDateString(undefined, {
    month: "short",
    day: "numeric",
    year: "numeric",
  });
}
export function day(stamp: string) {
  const date = new Date(stamp);
  return Number.isNaN(+date)
    ? "Undated"
    : date.toLocaleDateString(undefined, {
        weekday: "long",
        month: "long",
        day: "numeric",
      });
}

/** null when no span reported a count: unmeasured is not zero. */
export function total(values: (number | null)[]) {
  const known = values.filter((v) => v !== null);
  return known.length
    ? {
        sum: known.reduce((a, b) => a + b, 0),
        partial: known.length < values.length,
      }
    : null;
}

export function download(name: string, data: unknown) {
  const url = URL.createObjectURL(
    new Blob([JSON.stringify(data, null, 2) + "\n"], {
      type: "application/json",
    }),
  );
  const link = document.createElement("a");
  link.href = url;
  link.download = name;
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 30_000);
}
