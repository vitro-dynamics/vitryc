import {
  isActivity,
  isDetail,
  isMe,
  isMembers,
  isIssued,
  isRemoved,
  isOverview,
  isReceipt,
  isRecord,
  isRevision,
  isVersion,
  type Guard,
  type ReviewBody,
} from "./types";

/** Status 0 means no usable answer arrived, so a write may or may not have been stored. */
export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
  }
  /** Only a definite client error proves that the server refused the request. */
  get refused() {
    return (
      this.status >= 400 &&
      this.status < 500 &&
      this.status !== 408 &&
      this.status !== 429
    );
  }
}

const LOGIN_TIMEOUT = 30_000;
const enc = encodeURIComponent;

// Only the generated read-only tour includes this static, synthetic snapshot.
const sample = document.getElementById("studio-tour")?.textContent;
export const tour: Record<string, unknown> | null = sample
  ? JSON.parse(sample)
  : null;

/** The only holder of the access token. It is never written to storage, URLs or logs. */
export class Api {
  readonly #token: string;
  #timeout = LOGIN_TIMEOUT;
  #poll = 5000;
  #starters: string[] = [];
  readonly #session = new AbortController();
  onUnauthorized: () => void = () => {};
  onForbidden: () => void = () => {};

  constructor(token: string) {
    this.#token = token;
  }

  close() {
    this.#session.abort();
  }

  async #send<T>(path: string, guard: Guard<T>, body?: string): Promise<T> {
    if (tour) {
      const value = tour[path];
      if (body !== undefined || !guard(value))
        throw new ApiError(404, "Not available in the read-only tour.");
      return value;
    }
    const signal = AbortSignal.any([
      this.#session.signal,
      AbortSignal.timeout(this.#timeout),
    ]);
    let status = 0;
    let data: unknown;
    try {
      const headers: Record<string, string> = {
        Accept: "application/json",
        Authorization: `Bearer ${this.#token}`,
      };
      if (body !== undefined) headers["Content-Type"] = "application/json";
      const response = await fetch(path, {
        method: body === undefined ? "GET" : "POST",
        headers,
        cache: "no-store",
        credentials: "omit",
        redirect: "error",
        signal,
        ...(body === undefined ? {} : { body }),
      });
      status = response.status;
      data = await response.json().catch(() => undefined);
    } catch {
      throw new ApiError(0, "Studio did not answer. Check that it is running.");
    }
    if (this.#session.signal.aborted) throw new ApiError(0, "Signed out.");
    if (status === 401) this.onUnauthorized();
    if (status === 403 && path !== "/api/me") this.onForbidden();
    if (status < 200 || status > 299) {
      const reason =
        isRecord(data) && typeof data.error === "string" ? data.error : "";
      throw new ApiError(status, reason || `Studio returned HTTP ${status}.`);
    }
    if (!guard(data))
      throw new ApiError(0, "Studio sent a response this version can’t read.");
    return data;
  }

  async me() {
    const me = await this.#send("/api/me", isMe);
    this.#timeout = me.settings.requestTimeoutMs;
    this.#poll = me.settings.pollMs;
    this.#starters = me.settings.starters;
    return me;
  }

  project(id: string) {
    const base = `/api/projects/${enc(id)}`;
    return {
      pollMs: this.#poll,
      starters: this.#starters,
      members: () => this.#send(`${base}/members`, isMembers),
      issue: (actor: string, role: string) =>
        this.#send(
          `${base}/members`,
          isIssued,
          JSON.stringify({ actor, role }),
        ),
      remove: (id: string) =>
        this.#send(
          `${base}/members`,
          isRemoved,
          JSON.stringify({ remove: id }),
        ),
      overview: () => this.#send(`${base}/overview`, isOverview),
      revision: () => this.#send(`${base}/revision`, isRevision),
      activity: () => this.#send(`${base}/activity`, isActivity),
      report: () => this.#send(`${base}/report`, isRecord),
      template: () => this.#send(`${base}/template`, isRecord),
      detail: (item: string) =>
        this.#send(`${base}/cases/${enc(item)}`, isDetail),
      review: (item: string, body: ReviewBody) =>
        this.#send(
          `${base}/cases/${enc(item)}/reviews`,
          isVersion,
          JSON.stringify(body),
        ),
      // Raw text: parsing and re-encoding could change integers beyond 2^53.
      capture: (raw: string) => this.#send(`${base}/captures`, isReceipt, raw),
      playback: (raw: string) =>
        this.#send(`${base}/playbacks`, isReceipt, raw),
    };
  }
}
export type ProjectApi = ReturnType<Api["project"]>;
