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

/** Probe loopback local-first auto-session (returns null when disabled or in team/self-host mode). */
export async function fetchLocalSession(
  signal?: AbortSignal,
): Promise<{ mode: string; token: string } | null> {
  if (tour) return null;
  try {
    const response = await fetch("/api/local-session", {
      method: "GET",
      headers: { Accept: "application/json" },
      cache: "no-store",
      credentials: "same-origin",
      redirect: "error",
      ...(signal ? { signal } : {}),
    });
    if (!response.ok) return null;
    const data = await response.json().catch(() => undefined);
    if (
      isRecord(data) &&
      data.mode === "local-first" &&
      typeof data.token === "string" &&
      data.token.length > 0
    ) {
      return { mode: data.mode, token: data.token };
    }
    return null;
  } catch {
    return null;
  }
}

/** Probe existing Better Auth Cloud session cookie (returns true when signed in). */
export async function fetchAuthSession(signal?: AbortSignal): Promise<boolean> {
  if (tour) return false;
  try {
    const response = await fetch("/api/auth/get-session", {
      method: "GET",
      headers: { Accept: "application/json" },
      cache: "no-store",
      credentials: "same-origin",
      redirect: "error",
      ...(signal ? { signal } : {}),
    });
    if (!response.ok) return false;
    const data = await response.json().catch(() => undefined);
    return isRecord(data) && isRecord(data.user) && typeof data.user.id === "string";
  } catch {
    return false;
  }
}

/**
 * Unified client for Better Auth + control-plane GraphQL operations (`/api/auth/graphql`).
 * Replaces ad-hoc fetch wrappers across Connect, Database, Team, Billing, Auth, and Verification panels.
 */
export async function authGraphql<T>(
  query: string,
  variables?: Record<string, unknown>,
  opts?: { strict?: boolean; fallbackError?: string },
): Promise<T | null> {
  if (tour) return null;
  try {
    const res = await fetch("/api/auth/graphql", {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "application/json" },
      credentials: "same-origin",
      cache: "no-store",
      body: JSON.stringify(variables ? { query, variables } : { query }),
    });
    const json = (await res.json().catch(() => ({}))) as {
      data?: T;
      errors?: Array<{ message?: string }>;
    };
    if (json.errors?.length) {
      throw new Error(json.errors[0]?.message || opts?.fallbackError || "GraphQL request failed");
    }
    if (!res.ok) {
      if (opts?.strict) throw new Error(opts.fallbackError || `Request failed (${res.status})`);
      return null;
    }
    if (!json.data) {
      if (opts?.strict) throw new Error("Empty GraphQL response.");
      return null;
    }
    return json.data;
  } catch (err) {
    if (opts?.strict) throw err;
    if (err instanceof Error && err.message !== "Failed to fetch") throw err;
    return null;
  }
}

/** Read-only GET helper for `/api/auth/graphql` queries (used in sidebar status cards). */
export async function authGraphqlGet<T>(query: string): Promise<T | null> {
  if (tour) return null;
  try {
    const res = await fetch(`/api/auth/graphql?query=${encodeURIComponent(query)}`, {
      method: "GET",
      headers: { Accept: "application/json" },
      credentials: "same-origin",
      cache: "no-store",
    });
    if (!res.ok) return null;
    const json = (await res.json().catch(() => ({}))) as {
      data?: T;
      errors?: Array<{ message?: string }>;
    };
    if (json.errors?.length) return null;
    return json.data ?? null;
  } catch {
    return null;
  }
}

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

  get isCookieSession(): boolean {
    return this.#token === "";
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
      const useCookie = this.#token === "";
      const headers: Record<string, string> = {
        Accept: "application/json",
        ...(useCookie ? {} : { Authorization: `Bearer ${this.#token}` }),
      };
      if (body !== undefined) headers["Content-Type"] = "application/json";
      const response = await fetch(path, {
        method: body === undefined ? "GET" : "POST",
        headers,
        cache: "no-store",
        credentials: useCookie ? "same-origin" : "omit",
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

  async #graphql(
    base: string,
    query: string,
    variables?: Record<string, unknown>,
  ): Promise<Record<string, unknown>> {
    const payload: Record<string, unknown> = { query };
    if (variables !== undefined) payload.variables = variables;
    const envelope = await this.#send(
      `${base}/graphql`,
      isRecord,
      JSON.stringify(payload),
    );
    if (Array.isArray(envelope.errors) && envelope.errors.length > 0) {
      const first = envelope.errors[0];
      const msg =
        isRecord(first) && typeof first.message === "string"
          ? first.message
          : "GraphQL operation failed.";
      throw new ApiError(400, msg);
    }
    if (!isRecord(envelope.data)) {
      throw new ApiError(0, "GraphQL response missing data.");
    }
    return envelope.data;
  }

  async #sendText(path: string): Promise<string> {
    if (tour) {
      throw new ApiError(404, "Not available in the read-only tour.");
    }
    const signal = AbortSignal.any([
      this.#session.signal,
      AbortSignal.timeout(this.#timeout),
    ]);
    let status = 0;
    let text = "";
    try {
      const useCookie = this.#token === "";
      const response = await fetch(path, {
        method: "GET",
        headers: {
          Accept: "text/plain",
          ...(useCookie ? {} : { Authorization: `Bearer ${this.#token}` }),
        },
        cache: "no-store",
        credentials: useCookie ? "same-origin" : "omit",
        redirect: "error",
        signal,
      });
      status = response.status;
      text = await response.text();
    } catch {
      throw new ApiError(0, "Studio did not answer. Check that it is running.");
    }
    if (status < 200 || status > 299) {
      throw new ApiError(status, `Studio returned HTTP ${status}.`);
    }
    return text;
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
      isCookieSession: this.#token === "",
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
      /** Event-driven GraphQL subscription streamed over Server-Sent Events (zero polling). */
      subscribeEvents: async (
        onRevision: (rev: number) => void,
        signal: AbortSignal,
      ): Promise<boolean> => {
        if (tour) return false;
        let response: Response;
        try {
          const useCookie = this.#token === "";
          response = await fetch(`${base}/graphql`, {
            method: "POST",
            credentials: useCookie ? "same-origin" : "omit",
            headers: {
              ...(useCookie ? {} : { Authorization: `Bearer ${this.#token}` }),
              "Content-Type": "application/json",
              Accept: "text/event-stream",
            },
            body: JSON.stringify({
              query: "subscription { projectEvents { revision type } }",
            }),
            signal,
          });
        } catch {
          return false;
        }
        const ctype = response.headers?.get("content-type") ?? "";
        if (
          !response.ok ||
          !ctype.includes("text/event-stream") ||
          !response.body ||
          typeof response.body.getReader !== "function"
        ) {
          return false;
        }
        const reader = response.body.getReader();
        const decoder = new TextDecoder();
        let buf = "";
        try {
          while (!signal.aborted) {
            const { value, done } = await reader.read();
            if (done) break;
            buf += decoder.decode(value, { stream: true });
            let sep = buf.indexOf("\n\n");
            while (sep !== -1) {
              const block = buf.slice(0, sep);
              buf = buf.slice(sep + 2);
              for (const line of block.split("\n")) {
                if (line.startsWith("data:")) {
                  try {
                    const parsed = JSON.parse(line.slice(5).trim());
                    const event =
                      isRecord(parsed) && isRecord(parsed.data) && isRecord(parsed.data.projectEvents)
                        ? parsed.data.projectEvents
                        : null;
                    if (event && typeof event.revision === "number") {
                      onRevision(event.revision);
                    }
                  } catch {
                    // Ignore non-JSON comments/heartbeats
                  }
                }
              }
              sep = buf.indexOf("\n\n");
            }
          }
        } catch {
          // Stream closed or aborted cleanly
        } finally {
          reader.releaseLock();
        }
        return true;
      },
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
      graphql: (query: string, variables?: Record<string, unknown>) =>
        this.#graphql(base, query, variables),
      seedSampleRun: async () => {
        const data = await this.#graphql(
          base,
          `mutation SeedSample { seedSampleRun { id name status evidence_status } }`,
        );
        return data.seedSampleRun as Record<string, unknown>;
      },
      deleteRun: async (runId: string, includeForks = true) => {
        const data = await this.#graphql(
          base,
          `mutation DeleteRun($runId: ID!, $includeForks: Boolean) { deleteRun(runId: $runId, includeForks: $includeForks) }`,
          { runId, includeForks },
        );
        return typeof data.deleteRun === "number" ? data.deleteRun : 0;
      },
      deleteForks: async (parentRunId: string) => {
        const data = await this.#graphql(
          base,
          `mutation DeleteForks($parentRunId: ID!) { deleteForks(parentRunId: $parentRunId) }`,
          { parentRunId },
        );
        return typeof data.deleteForks === "number" ? data.deleteForks : 0;
      },
      pruneExpiredRuns: async (retentionDays?: number) => {
        const data = await this.#graphql(
          base,
          `mutation PruneRuns($retentionDays: Int) { pruneExpiredRuns(retentionDays: $retentionDays) }`,
          retentionDays ? { retentionDays } : {},
        );
        return typeof data.pruneExpiredRuns === "number" ? data.pruneExpiredRuns : 0;
      },
      runs: async () => {
        const data = await this.#graphql(
          base,
          `query { runs { id name mode status parent_run_id forked_from_span_id evidence_status started_at latency_ms input_tokens output_tokens span_count decisionJson } }`,
        );
        const list = Array.isArray(data.runs) ? data.runs : [];
        return {
          runs: list.map((r) =>
            isRecord(r)
              ? {
                  ...r,
                  decision:
                    typeof r.decisionJson === "string"
                      ? JSON.parse(r.decisionJson)
                      : null,
                }
              : r,
          ),
        };
      },
      run: async (runId: string) => {
        const data = await this.#graphql(
          base,
          `query Run($id: ID!) { run(id: $id) { recordReview { state origin source revision coverage witness corroboration prevention { status case arm change cases trials } field op claim fact reason reference verdict at known canonical } id name mode status parent_run_id forked_from_span_id evidence_status started_at latency_ms input_tokens output_tokens span_count decisionJson evidenceJson overridesJson spans { id seq parent_id name kind effect status model error input_tokens output_tokens latency_ms replayed_from_span_id overridden inputJson outputJson contextJson } } }`,
          { id: runId },
        );
        return unpackRun(data.run);
      },
      fork: async (runId: string, body: Record<string, unknown>) => {
        const data = await this.#graphql(
          base,
          `mutation Fork($runId: ID!, $input: ForkRunInput!) { forkRun(runId: $runId, input: $input) { run { id name mode status parent_run_id forked_from_span_id evidence_status started_at latency_ms input_tokens output_tokens span_count decisionJson evidenceJson overridesJson spans { id seq parent_id name kind effect status model error input_tokens output_tokens latency_ms replayed_from_span_id overridden inputJson outputJson contextJson } } comparison { original_run_id experiment_run_id mode forked_from_span_id replayed_steps diverged_steps fingerprint summaryJson stepsJson } } }`,
          {
            runId,
            input: {
              fromSpan: String(body.from_span ?? ""),
              overridesJson: JSON.stringify(body.overrides ?? {}),
              allowSideEffects: body.allow_side_effects === true,
            },
          },
        );
        const res = isRecord(data.forkRun) ? data.forkRun : {};
        return {
          run: unpackRun(res.run),
          comparison: unpackComparison(res.comparison),
        };
      },
      compare: async (original: string, experiment: string) => {
        const data = await this.#graphql(
          base,
          `query Compare($o: ID!, $e: ID!) { compareRuns(original: $o, experiment: $e) { original_run_id experiment_run_id mode forked_from_span_id replayed_steps diverged_steps fingerprint summaryJson stepsJson } }`,
          { o: original, e: experiment },
        );
        return unpackComparison(data.compareRuns);
      },
      suggestFixes: async (runId: string, limit = 5) => {
        const data = await this.#graphql(
          base,
          `query Suggest($id: ID!, $limit: Int) { suggestFixes(runId: $id, limit: $limit) { span_id seq name kind effect score reasons currentOutputJson suggestedOverrideJson } }`,
          { id: runId, limit },
        );
        return Array.isArray(data.suggestFixes) ? data.suggestFixes : [];
      },
      auditRun: async (runId: string) => {
        const data = await this.#graphql(
          base,
          `query AuditRun($id: ID!) { auditRun(runId: $id) }`,
          { id: runId },
        );
        return parseJson(data.auditRun);
      },
      attributeRun: async (runId: string, interactions = false) => {
        const data = await this.#graphql(
          base,
          `mutation AttributeRun($id: ID!, $interactions: Boolean) { attributeRun(runId: $id, interactions: $interactions) }`,
          { id: runId, interactions },
        );
        return parseJson(data.attributeRun);
      },
      runContextAudit: async (runId: string, spanId?: string) => {
        const data = await this.#graphql(
          base,
          `mutation ContextAudit($id: ID!, $spanId: ID) { runContextAudit(runId: $id, spanId: $spanId) }`,
          { id: runId, ...(spanId ? { spanId } : {}) },
        );
        return parseJson(data.runContextAudit);
      },
      runToolRobustnessAudit: async (runId: string, spanId?: string) => {
        const data = await this.#graphql(
          base,
          `mutation ToolAudit($id: ID!, $spanId: ID) { runToolRobustnessAudit(runId: $id, spanId: $spanId) }`,
          { id: runId, ...(spanId ? { spanId } : {}) },
        );
        return parseJson(data.runToolRobustnessAudit);
      },
      autoLocalize: async (runId: string, maxCandidates = 3) => {
        const data = await this.#graphql(
          base,
          `mutation AutoLoc($id: ID!, $max: Int) { autoLocalize(runId: $id, maxCandidates: $max) { run_id span_count suspects { span_id seq name kind effect score reasons currentOutputJson suggestedOverrideJson } tested { span_id seq name fork_run_id original_decision fork_decision original_evidence fork_evidence replayed_steps blocked_writes resolved } confirmed { span_id seq name fork_run_id original_decision fork_decision original_evidence fork_evidence replayed_steps blocked_writes resolved } } }`,
          { id: runId, max: maxCandidates },
        );
        return isRecord(data.autoLocalize) ? data.autoLocalize : null;
      },
      electricStatus: async () => {
        const data = await this.#graphql(
          base,
          `query { electricStatus { enabled origin tables } }`,
        );
        return isRecord(data.electricStatus) ? data.electricStatus : {};
      },
      openWeightStatus: async () => {
        const data = await this.#graphql(
          base,
          `query { openWeightStatus { serverTokenConfigured defaultRouterUrl supportedProviders } }`,
        );
        return isRecord(data.openWeightStatus) ? data.openWeightStatus : null;
      },
      runOpenWeightProbe: async (input: {
        modelId: string;
        endpointUrl?: string;
        cleanPrompt: string;
        corruptedPrompt: string;
        layer: number;
        maxLayers?: number;
        hook: string;
        intervention: string;
        apiToken?: string;
      }) => {
        const data = await this.#graphql(
          base,
          `mutation Probe($modelId: String!, $endpointUrl: String, $cleanPrompt: String!, $corruptedPrompt: String!, $layer: Int!, $maxLayers: Int, $hook: String!, $intervention: String!, $apiToken: String) {
            runOpenWeightProbe(
              modelId: $modelId
              endpointUrl: $endpointUrl
              cleanPrompt: $cleanPrompt
              corruptedPrompt: $corruptedPrompt
              layer: $layer
              maxLayers: $maxLayers
              hook: $hook
              intervention: $intervention
              apiToken: $apiToken
            ) {
              live providerLabel modelId endpointUrl cleanOutput corruptedOutput
              latencyMs promptTokens completionTokens baselineProb patchedProb delta
              layer hook intervention note
              sweep { layer recovery baseline }
            }
          }`,
          input,
        );
        return isRecord(data.runOpenWeightProbe) ? data.runOpenWeightProbe : null;
      },
      createProject: async (input: { name: string; slug?: string; description?: string }) => {
        const data = await this.#graphql(
          base,
          `mutation CreateProj($name: String!, $slug: String, $description: String) {
            createProject(name: $name, slug: $slug, description: $description) {
              id organizationId organizationName slug name description createdBy createdAt
            }
          }`,
          input,
        );
        return isRecord(data.createProject) ? data.createProject : null;
      },
      alertSettings: async () => {
        const data = await this.#graphql(
          base,
          `query { alertSettings { projectId organizationId emailEnabled recipients webhookUrl sentryDsn onViolation onCiFail browserPush updatedAt } }`,
        );
        return isRecord(data.alertSettings) ? data.alertSettings : null;
      },
      updateAlertSettings: async (input: {
        emailEnabled?: boolean;
        recipients?: string[];
        webhookUrl?: string;
        sentryDsn?: string;
        onViolation?: boolean;
        onCiFail?: boolean;
        browserPush?: boolean;
      }) => {
        const data = await this.#graphql(
          base,
          `mutation SaveAlerts($emailEnabled: Boolean, $recipients: [String!], $webhookUrl: String, $sentryDsn: String, $onViolation: Boolean, $onCiFail: Boolean, $browserPush: Boolean) {
            updateAlertSettings(
              emailEnabled: $emailEnabled
              recipients: $recipients
              webhookUrl: $webhookUrl
              sentryDsn: $sentryDsn
              onViolation: $onViolation
              onCiFail: $onCiFail
              browserPush: $browserPush
            ) {
              projectId organizationId emailEnabled recipients webhookUrl sentryDsn onViolation onCiFail browserPush updatedAt
            }
          }`,
          input,
        );
        return isRecord(data.updateAlertSettings) ? data.updateAlertSettings : null;
      },
      sendTestAlert: async () => {
        const data = await this.#graphql(
          base,
          `mutation { sendTestAlert { emailSent webhookSent sentrySent recipientsNotified note } }`,
        );
        return isRecord(data.sendTestAlert) ? data.sendTestAlert : null;
      },
      verificationAssignments: async (targetType?: string, targetId?: string) => {
        const data = await this.#graphql(
          base,
          `query Assigns($targetType: String, $targetId: String) {
            verificationAssignments(targetType: $targetType, targetId: $targetId) {
              id projectId targetType targetId targetTitle assigneeEmail assigneeName assignedBy status note emailSent createdAt updatedAt
            }
          }`,
          { targetType, targetId },
        );
        return Array.isArray(data.verificationAssignments) ? data.verificationAssignments : [];
      },
      assignVerification: async (input: {
        targetType: "case" | "run";
        targetId: string;
        targetTitle: string;
        assigneeEmail: string;
        assigneeName?: string;
        note?: string;
      }) => {
        const data = await this.#graphql(
          base,
          `mutation Assign($targetType: String!, $targetId: String!, $targetTitle: String!, $assigneeEmail: String!, $assigneeName: String, $note: String) {
            assignVerification(
              targetType: $targetType
              targetId: $targetId
              targetTitle: $targetTitle
              assigneeEmail: $assigneeEmail
              assigneeName: $assigneeName
              note: $note
            ) {
              id projectId targetType targetId targetTitle assigneeEmail assigneeName assignedBy status note emailSent createdAt updatedAt
            }
          }`,
          input,
        );
        return isRecord(data.assignVerification) ? data.assignVerification : null;
      },
      updateVerificationStatus: async (assignmentId: string, status: "pending" | "verified" | "rejected", note?: string) => {
        const data = await this.#graphql(
          base,
          `mutation UpdateAssign($assignmentId: ID!, $status: String!, $note: String) {
            updateVerificationStatus(assignmentId: $assignmentId, status: $status, note: $note) {
              id projectId targetType targetId targetTitle assigneeEmail assigneeName assignedBy status note emailSent createdAt updatedAt
            }
          }`,
          { assignmentId, status, note },
        );
        return isRecord(data.updateVerificationStatus) ? data.updateVerificationStatus : null;
      },
      graphqlSchema: () => this.#sendText(`${base}/graphql/schema`),
    };
  }
}

function parseJson(raw: unknown): unknown {
  return typeof raw === "string" ? JSON.parse(raw) : null;
}

function unpackRun(raw: unknown): Record<string, unknown> {
  if (!isRecord(raw)) return {};
  const spans = Array.isArray(raw.spans)
    ? raw.spans.map((s) =>
        isRecord(s)
          ? {
              ...s,
              input: parseJson(s.inputJson),
              output: parseJson(s.outputJson),
              context: parseJson(s.contextJson),
            }
          : s,
      )
    : [];
  return {
    ...raw,
    decision: parseJson(raw.decisionJson),
    evidence: parseJson(raw.evidenceJson),
    overrides: parseJson(raw.overridesJson) ?? {},
    spans,
  };
}

function unpackComparison(raw: unknown): Record<string, unknown> {
  if (!isRecord(raw)) return {};
  return {
    ...raw,
    summary: parseJson(raw.summaryJson) ?? {},
    steps: parseJson(raw.stepsJson) ?? [],
  };
}
export type ProjectApi = ReturnType<Api["project"]>;
