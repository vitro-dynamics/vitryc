// Shapes from docs/Alpha-129-interface.md. Each response is checked before any view reads it.
export type Guard<T> = (value: unknown) => value is T;
type Infer<G> = G extends Guard<infer T> ? T : never;

const text: Guard<string> = (v): v is string => typeof v === "string";
const flag: Guard<boolean> = (v): v is boolean => typeof v === "boolean";
const count: Guard<number> = (v): v is number =>
  Number.isSafeInteger(v) && (v as number) >= 0;
const optional =
  <T>(guard: Guard<T>): Guard<T | undefined> =>
  (v): v is T | undefined =>
    v === undefined || guard(v);
const oneOf =
  <const T extends readonly string[]>(...allowed: T): Guard<T[number]> =>
  (v): v is T[number] =>
    text(v) && allowed.includes(v);
const nullable =
  <T>(guard: Guard<T>): Guard<T | null> =>
  (v): v is T | null =>
    v === null || guard(v);
const list =
  <T>(guard: Guard<T>): Guard<T[]> =>
  (v): v is T[] =>
    Array.isArray(v) && v.every(guard);
const shape =
  <S extends Record<string, Guard<unknown>>>(
    fields: S,
  ): Guard<{ [K in keyof S]: Infer<S[K]> }> =>
  (v): v is { [K in keyof S]: Infer<S[K]> } =>
    typeof v === "object" &&
    v !== null &&
    Object.entries(fields).every(([key, guard]) =>
      guard((v as Record<string, unknown>)[key]),
    );

export const isRecord: Guard<Record<string, unknown>> = (
  v,
): v is Record<string, unknown> =>
  typeof v === "object" && v !== null && !Array.isArray(v);

const role = oneOf("owner", "reviewer", "viewer", "writer");
const disposition = oneOf("open", "escalate", "resolved");
const finding = oneOf("clear", "unknown", "violation");
const outcome = oneOf("ok", "error");

const project = shape({ id: text, organization: text, name: text, role });
export const isMembers = shape({
  members: list(shape({ id: text, actor: text, role })),
});
export const isIssued = shape({ token: text });
export const isRemoved = shape({ removed: text });
export type Member = Infer<typeof isMembers>["members"][number];
const preferences = shape({
  starters: list(text),
  pollMs: count,
  requestTimeoutMs: count,
  localFirst: optional(flag),
});
export const isMe = shape({
  experiment: optional(shape({ project: text, agent: text })),
  actor: text,
  projects: list(project),
  settings: preferences,
});

const item = shape({
  id: text,
  title: text,
  run: text,
  kind: oneOf("playback", "capture"),
  status: oneOf("clear", "unknown", "violation", "ok", "error"),
  disposition,
  version: count,
  created: text,
  updated: text,
  source: text,
});
export const isOverview = shape({ revision: count, items: list(item) });
export const isRevision = shape({ revision: count });

const record = shape({
  id: text,
  agent: text,
  at: count,
  seen: count,
  required: flag,
  requires: optional(list(text)),
  links: optional(list(text)),
  status: finding,
  facts: list(shape({ key: text, value: text })),
  checks: list(shape({ check: text, status: finding, missing: list(text) })),
});
const frame = shape({
  known: count,
  status: finding,
  state: text,
  next: list(text),
  failed: list(text),
  affected: list(text),
  events: list(record),
});
const playback = shape({
  format: oneOf("vitryc-playback-1"),
  run: text,
  contract: text,
  contractPin: text,
  description: text,
  target: text,
  version: nullable(text),
  at: count,
  frames: list(frame),
});
const span = shape({
  name: text,
  kind: oneOf("model", "tool", "step"),
  status: outcome,
  duration_ms: count,
  input_tokens: nullable(count),
  output_tokens: nullable(count),
});
const capture = shape({
  format: oneOf("vitryc-capture-1"),
  run: text,
  source: text,
  status: outcome,
  duration_ms: count,
  spans: list(span),
});
const note = shape({
  version: count,
  actor: text,
  created: text,
  disposition,
  note: text,
  before: nullable(count),
  after: nullable(count),
});
const payload: Guard<Playback | Capture> = (v): v is Playback | Capture =>
  (playback(v) && v.frames.length > 0) || capture(v);
export const isDetail = shape({
  item,
  pin: text,
  payload,
  reviews: list(note),
});
export const isActivity = shape({
  events: list(
    shape({
      revision: count,
      created: text,
      actor: text,
      action: text,
      case_id: text,
      title: text,
    }),
  ),
});
export const isReceipt = shape({ id: text, pin: text });
export const isVersion = shape({ version: count });

export type Me = Infer<typeof isMe>;
export type Project = Infer<typeof project>;
export type Role = Infer<typeof role>;
export type Item = Infer<typeof item>;
export type Status = Item["status"];
export type Disposition = Infer<typeof disposition>;
export type Overview = Infer<typeof isOverview>;
export type Evidence = Infer<typeof record>;
export type Frame = Infer<typeof frame>;
export type Playback = Infer<typeof playback>;
export type Capture = Infer<typeof capture>;
export type Note = Infer<typeof note>;
export type Detail = Infer<typeof isDetail>;
export type Activity = Infer<typeof isActivity>;
export type Receipt = Infer<typeof isReceipt>;

export type ReviewBody = {
  submission: string;
  expected_version: number;
  pin: string;
  before: number | null;
  after: number | null;
  disposition: Disposition;
  note: string;
};

export const access = (role: Role) => ({
  read: role !== "writer",
  review: role === "owner" || role === "reviewer",
  playback: role === "owner",
  capture: role === "owner" || role === "writer",
});
