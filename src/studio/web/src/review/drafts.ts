import { ApiError, type ProjectApi } from "../client/api";
import type { Detail, Disposition, ReviewBody } from "../client/types";

export type Draft = {
  note: string;
  /** null follows the case's current disposition until the reviewer picks one. */
  disposition: Disposition | null;
  before: number | null;
  after: number | null;
  /** Case version the reviewer had read when they started writing. */
  base: number | null;
  phase: "editing" | "sending" | "uncertain";
  /** The exact request to repeat after an uncertain response. */
  sent: ReviewBody | null;
  error: string;
};

const LIMIT = 2000;
export const noteLength = (note: string) => [...note].length;
export const noteReady = (note: string) =>
  note.trim() !== "" && !note.includes("\0") && noteLength(note) <= LIMIT;

export function uuid(): string {
  if (typeof crypto.randomUUID === "function") return crypto.randomUUID();
  // randomUUID is missing on plain HTTP hosts other than loopback.
  const b = crypto.getRandomValues(new Uint8Array(16));
  b[6] = (b[6]! & 15) | 64;
  b[8] = (b[8]! & 63) | 128;
  const hex = Array.from(b, (n) => n.toString(16).padStart(2, "0")).join("");
  return hex.replace(/^(.{8})(.{4})(.{4})(.{4})(.{12})$/, "$1-$2-$3-$4-$5");
}

export function initial({ payload }: Detail): Draft {
  const frames = payload.format === "vitryc-playback-1" ? payload.frames : [];
  return {
    note: "",
    disposition: null,
    before: frames.at(-2)?.known ?? frames.at(-1)?.known ?? null,
    after: frames.at(-1)?.known ?? null,
    base: null,
    phase: "editing",
    sent: null,
    error: "",
  };
}

/** Drafts outlive navigation and refreshes, but never the signed-in session. */
export class Drafts {
  #items = new Map<string, Draft>();
  #confirmed = new Map<string, number>();
  #listeners = new Set<() => void>();

  subscribe = (listener: () => void) => {
    this.#listeners.add(listener);
    return () => void this.#listeners.delete(listener);
  };
  get = (key: string) => this.#items.get(key);
  unsent = () =>
    [...this.#items.values()].filter((d) => d.note.trim() !== "").length;

  put(key: string, draft: Draft) {
    this.#items.set(key, draft);
    this.#listeners.forEach((listener) => listener());
  }

  edit(key: string, detail: Detail, change: Partial<Draft>) {
    const now = this.get(key) ?? initial(detail);
    const next = { ...now, ...change, error: "" };
    if (next.note.trim() === "") next.base = null;
    else
      next.base ??= Math.max(
        detail.item.version,
        this.#confirmed.get(key) ?? 0,
      );
    this.put(key, next);
  }

  /** Returns the stored version, or null when nothing was confirmed. */
  async send(key: string, detail: Detail, api: ProjectApi) {
    const draft = this.get(key);
    if (!draft || draft.phase === "sending" || !noteReady(draft.note))
      return null;
    const sent: ReviewBody = draft.sent ?? {
      submission: uuid(),
      expected_version: draft.base ?? detail.item.version,
      pin: detail.pin,
      before: draft.before,
      after: draft.after,
      disposition: draft.disposition ?? detail.item.disposition,
      note: draft.note,
    };
    this.put(key, { ...draft, sent, phase: "sending", error: "" });
    try {
      const { version } = await api.review(detail.item.id, sent);
      this.#confirmed.set(key, version);
      const { before, after } = this.get(key)!;
      this.put(key, { ...initial(detail), before, after });
      return version;
    } catch (cause) {
      const refused = cause instanceof ApiError && cause.refused;
      this.put(key, {
        ...this.get(key)!,
        phase: refused ? "editing" : "uncertain",
        sent: refused ? null : sent,
        error: cause instanceof Error ? cause.message : "Request failed.",
      });
      return null;
    }
  }
}
