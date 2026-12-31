// Early, readable checks. The server validates every import again and has the final say.
import { isRecord } from "./types";

export const LIMIT = 4 * 1024 * 1024;
export const starters = [
  ["refund-dispute", "Refund dispute (e-commerce / chargeback)"],
  ["publish", "Release review (CI/CD artifact gate)"],
  ["payment-review", "Payment limit (payout ceiling)"],
  ["cold-chain", "Cold chain (logistics temperature SLA)"],
  ["treasury-wire", "Treasury wire (dual-approval & sanctions)"],
  ["clinical-triage", "Clinical triage (contraindication & labs)"],
  ["cloud-deploy", "Cloud deploy (canary & error budget)"],
  ["contract-compliance", "Contract compliance (legal clause gate)"],
  ["secops-iam", "SecOps IAM (privilege escalation lock)"],
  ["claims-adjuster", "Claims adjuster (coverage & fraud check)"],
] as const;

export const sampleCapture = {
  format: "vitryc-capture-1",
  run: "example-order-42",
  source: "example",
  status: "ok",
  duration_ms: 1840,
  spans: [
    {
      name: "lookup-order",
      kind: "tool",
      status: "ok",
      duration_ms: 212,
      input_tokens: null,
      output_tokens: null,
    },
    {
      name: "draft-reply",
      kind: "model",
      status: "ok",
      duration_ms: 1490,
      input_tokens: 812,
      output_tokens: 164,
    },
  ],
};

export function parse(raw: string): Record<string, unknown> {
  if (!raw.trim()) throw Error("Choose a file or paste JSON first.");
  if (new Blob([raw]).size > LIMIT)
    throw Error("Imports are limited to 4 MiB.");
  let value: unknown;
  try {
    value = JSON.parse(raw);
  } catch {
    throw Error("This isn’t valid JSON. Check for a missing comma or bracket.");
  }
  if (!isRecord(value)) throw Error("Expected one JSON object.");
  return value;
}

function keys(
  value: Record<string, unknown>,
  expected: string[],
  where: string,
) {
  const missing = expected.filter((key) => !(key in value));
  const extra = Object.keys(value).filter((key) => !expected.includes(key));
  if (missing.length) throw Error(`${where} is missing ${missing.join(", ")}.`);
  if (extra.length)
    throw Error(`${where} has unsupported fields: ${extra.join(", ")}.`);
}
const whole = (value: unknown, max: number) =>
  Number.isInteger(value) && (value as number) >= 0 && (value as number) <= max;
const DAY = 86_400_000;

export function checkCapture(raw: string) {
  const run = parse(raw);
  if (run.format !== "vitryc-capture-1")
    throw Error("Expected a file with format “vitryc-capture-1”.");
  keys(
    run,
    ["format", "run", "source", "status", "duration_ms", "spans"],
    "The capture",
  );
  const name = (value: unknown, where: string) => {
    if (
      typeof value !== "string" ||
      !/^[A-Za-z0-9][A-Za-z0-9_.:/-]{0,95}$/.test(value)
    )
      throw Error(
        `${where} must be 1–96 letters, digits or _ . : / - and start with a letter or digit.`,
      );
  };
  const result = (value: Record<string, unknown>, where: string) => {
    if (value.status !== "ok" && value.status !== "error")
      throw Error(`${where} status must be “ok” or “error”.`);
    if (!whole(value.duration_ms, DAY))
      throw Error(
        `${where} duration_ms must be a whole number up to 24 hours.`,
      );
  };
  name(run.run, "Run");
  name(run.source, "Source");
  result(run, "The capture");
  if (!Array.isArray(run.spans) || !run.spans.length || run.spans.length > 256)
    throw Error("A capture needs 1 to 256 spans.");
  run.spans.forEach((span: unknown, index) => {
    const where = `Span ${index + 1}`;
    if (!isRecord(span)) throw Error(`${where} must be an object.`);
    keys(
      span,
      [
        "name",
        "kind",
        "status",
        "duration_ms",
        "input_tokens",
        "output_tokens",
      ],
      where,
    );
    name(span.name, `${where} name`);
    if (!["model", "tool", "step"].includes(String(span.kind)))
      throw Error(`${where} kind must be model, tool or step.`);
    result(span, where);
    for (const key of ["input_tokens", "output_tokens"])
      if (span[key] !== null && !whole(span[key], 1e9))
        throw Error(`${where} ${key} must be null or a whole number.`);
    if (span.status === "error" && run.status !== "error")
      throw Error(`${where} failed, so the capture status must be “error”.`);
  });
  return raw;
}

export const isRequest = (value: Record<string, unknown>) =>
  "starter" in value && "trace" in value;

/** Splice the trace text in unchanged so large integers keep every digit. */
export function playbackRequest(
  raw: string,
  form: { starter: string; at: string; known: string },
  enabled: string[],
) {
  const value = parse(raw);
  const full = isRequest(value);
  if (full)
    keys(value, ["starter", "trace", "at", "known"], "The playback request");
  else if (!Array.isArray(value.events))
    throw Error("A trace needs an “events” list. Check that this is a trace.");
  const starter = full ? value.starter : form.starter;
  if (typeof starter !== "string" || !enabled.includes(starter))
    throw Error("Choose one of the built-in policies.");
  const clock = (input: unknown, label: string) => {
    const number =
      !full && typeof input === "string" && /^\d+$/.test(input.trim())
        ? Number(input)
        : input;
    if (!whole(number, Number.MAX_SAFE_INTEGER))
      throw Error(`${label} must be a whole number, 0 or later.`);
    return number as number;
  };
  const at = clock(full ? value.at : form.at, "Action time");
  const known = clock(full ? value.known : form.known, "Known by");
  if (at > known)
    throw Error("Known by can’t be earlier than the action time.");
  return full
    ? raw
    : `{"starter":${JSON.stringify(starter)},"trace":${raw},"at":${at},"known":${known}}`;
}
