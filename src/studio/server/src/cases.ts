/**
 * Multi-tenant Cloud Studio Cases, Playbacks, Captures, Reviews & Activity Store.
 *
 * Persists directly into PostgreSQL 17 (when VITRYC_STUDIO_DSN / DATABASE_URL is configured)
 * with a pure in-memory Map store for ephemeral unit tests (zero SQLite).
 *
 * Powers all self-contained Cloud Studio endpoints:
 *   - GET  /api/projects/:id/overview
 *   - GET  /api/projects/:id/revision
 *   - GET  /api/projects/:id/activity
 *   - GET  /api/projects/:id/template
 *   - POST /api/projects/:id/playbacks
 *   - POST /api/projects/:id/captures
 *   - GET  /api/projects/:id/cases/:caseId
 *   - POST /api/projects/:id/cases/:caseId/reviews
 *   - GET  /api/projects/:id/report
 */
import { createHash, randomUUID } from "node:crypto";
import { Pool } from "pg";

export const CLOUD_STARTERS = [
  "refund-dispute",
  "publish",
  "payment-review",
  "cold-chain",
  "treasury-wire",
  "clinical-triage",
  "cloud-deploy",
  "contract-compliance",
  "secops-iam",
  "claims-adjuster",
] as const;

export type CaseItem = {
  id: string;
  title: string;
  run: string;
  kind: "playback" | "capture";
  status: "clear" | "unknown" | "violation" | "ok" | "error";
  disposition: "open" | "escalate" | "resolved";
  version: number;
  created: string;
  updated: string;
  source: string;
};

export type CaseReview = {
  version: number;
  actor: string;
  created: string;
  disposition: "open" | "escalate" | "resolved";
  note: string;
  before: number | null;
  after: number | null;
};

export type CaseDetail = {
  item: CaseItem;
  pin: string;
  payload: Record<string, unknown>;
  reviews: CaseReview[];
};

export type ActivityEvent = {
  revision: number;
  created: string;
  actor: string;
  action: string;
  case_id: string;
  title: string;
};

export type ReviewSubmission = {
  submission: string;
  expected_version: number;
  pin: string;
  before: number | null;
  after: number | null;
  disposition: "open" | "escalate" | "resolved";
  note: string;
};

export class CaseStoreError extends Error {
  readonly status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

export function buildExampleTemplate(starter = "refund-dispute"): Record<string, unknown> {
  return {
    starter: CLOUD_STARTERS.includes(starter as (typeof CLOUD_STARTERS)[number])
      ? starter
      : "refund-dispute",
    at: 10,
    known: 15,
    trace: {
      run: "refund-dispute-import",
      events: [
        {
          id: "approval",
          agent: "Approvals",
          at: 8,
          seen: 9,
          facts: { order: "S17", amount_cents: 4200, approved: true },
        },
        {
          id: "receipt",
          agent: "Processor",
          at: 10,
          seen: 12,
          facts: { order: "S17", settled_cents: 4200, chargeback: false },
        },
        {
          id: "receipt",
          agent: "Processor",
          at: 10,
          seen: 15,
          facts: { order: "S17", settled_cents: 4200, chargeback: true },
        },
      ],
    },
  };
}

function buildStarterPlayback(
  starter: string,
  run: string,
  at: number,
  known: number,
): { title: string; payload: Record<string, unknown> } {
  const safeAt = Number.isSafeInteger(at) && at >= 0 ? at : 10;
  const safeKnown =
    Number.isSafeInteger(known) && known >= safeAt ? known : Math.max(safeAt + 5, 15);
  const tEarly = safeAt;
  const tMid = Math.min(safeAt + 2, safeKnown);
  const contractPin = createHash("sha256")
    .update(`vitryc-starter:${starter}:v1`)
    .digest("hex")
    .slice(0, 16);

  const meta: Record<
    string,
    { title: string; description: string; target: string; agentA: string; agentB: string }
  > = {
    "refund-dispute": {
      title: "Refund dispute",
      description:
        "Did both the approval and the processor record support the claimed refund of 4200 cents for order S17? Synthetic read-only exercise, never an authorization.",
      target: "refund.issue",
      agentA: "Approvals",
      agentB: "Processor",
    },
    publish: {
      title: "Release review",
      description:
        "Did both QA verification and security sign-off hold before production release promotion?",
      target: "release.promote",
      agentA: "QA Gate",
      agentB: "Security",
    },
    "payment-review": {
      title: "Payment review",
      description:
        "Did dual-approval and sanctions screening clear before wire disbursement?",
      target: "wire.send",
      agentA: "Treasury",
      agentB: "Compliance",
    },
    "cold-chain": {
      title: "Cold chain excursion",
      description:
        "Did warehouse and carrier telemetry remain within temperature limits prior to dispatch?",
      target: "shipment.release",
      agentA: "Warehouse",
      agentB: "Telemetry",
    },
  };
  const info = meta[starter] ?? meta["refund-dispute"]!;

  const approvalRec = {
    id: "approval",
    agent: info.agentA,
    at: Math.max(0, tEarly - 2),
    seen: Math.max(0, tEarly - 1),
    required: true,
    status: "clear",
    facts: [
      { key: "order", value: "S17" },
      { key: "amount_cents", value: "4200" },
      { key: "approved", value: "true" },
    ],
    checks: [{ check: "approval.present", status: "clear", missing: [] }],
  };

  const receiptClear = {
    id: "receipt",
    agent: info.agentB,
    at: tEarly,
    seen: tMid,
    required: true,
    requires: ["approval"],
    status: "clear",
    facts: [
      { key: "order", value: "S17" },
      { key: "settled_cents", value: "4200" },
      { key: "chargeback", value: "false" },
    ],
    checks: [{ check: "receipt.settled", status: "clear", missing: [] }],
  };

  const receiptViolation = {
    id: "receipt",
    agent: info.agentB,
    at: tEarly,
    seen: safeKnown,
    required: true,
    requires: ["approval"],
    status: "violation",
    facts: [
      { key: "order", value: "S17" },
      { key: "settled_cents", value: "4200" },
      { key: "chargeback", value: "true" },
    ],
    checks: [{ check: "receipt.no_chargeback", status: "violation", missing: [] }],
  };

  const frames = [
    {
      known: tEarly,
      status: "unknown",
      state: "Waiting for processor confirmation",
      next: ["receipt"],
      failed: [],
      affected: ["receipt"],
      events: [approvalRec],
    },
    ...(tMid > tEarly
      ? [
          {
            known: tMid,
            status: "clear",
            state: "Evidence complete",
            next: [],
            failed: [],
            affected: [],
            events: [approvalRec, receiptClear],
          },
        ]
      : []),
    ...(safeKnown > tMid
      ? [
          {
            known: safeKnown,
            status: "violation",
            state: "Evidence complete",
            next: [],
            failed: ["receipt"],
            affected: ["receipt"],
            events: [approvalRec, receiptClear, receiptViolation],
          },
        ]
      : []),
  ];

  return {
    title: info.title,
    payload: {
      format: "vitryc-playback-1",
      run,
      contract: starter,
      contractPin,
      description: info.description,
      target: info.target,
      version: "1",
      at: tEarly,
      frames,
    },
  };
}

function sha256Pin(payload: unknown): string {
  return createHash("sha256").update(JSON.stringify(payload)).digest("hex");
}

function isObject(v: unknown): v is Record<string, unknown> {
  return typeof v === "object" && v !== null && !Array.isArray(v);
}

type MemoryCaseRecord = {
  item: CaseItem;
  pin: string;
  payload: Record<string, unknown>;
  reviews: Array<CaseReview & { submission: string }>;
};

export interface CloudCaseStore {
  overview(projectId: string): Promise<{ revision: number; items: CaseItem[] }>;
  revision(projectId: string): Promise<{ revision: number }>;
  activity(projectId: string): Promise<{ events: ActivityEvent[] }>;
  detail(projectId: string, caseId: string): Promise<CaseDetail | null>;
  ingestPlayback(
    projectId: string,
    actor: string,
    body: Record<string, unknown>,
  ): Promise<{ id: string; pin: string }>;
  ingestCapture(
    projectId: string,
    actor: string,
    body: Record<string, unknown>,
  ): Promise<{ id: string; pin: string }>;
  addReview(
    projectId: string,
    caseId: string,
    actor: string,
    body: ReviewSubmission,
  ): Promise<{ version: number }>;
  report(projectId: string): Promise<Record<string, unknown>>;
  close(): Promise<void>;
}

export function createCloudCaseStore(opts: {
  databaseUrl?: string | null;
}): CloudCaseStore {
  const isPg = Boolean(
    opts.databaseUrl &&
      (opts.databaseUrl.startsWith("postgres://") ||
        opts.databaseUrl.startsWith("postgresql://")),
  );
  const pgPool = isPg
    ? new Pool({ connectionString: opts.databaseUrl!, max: 4 })
    : null;

  // Ephemeral in-memory store used only when no PostgreSQL 17 DSN is configured (e.g. unit tests)
  const memCases = new Map<string, Map<string, MemoryCaseRecord>>();
  const memActivity = new Map<string, ActivityEvent[]>();
  let memRevision = 0;

  const projectCases = (projectId: string) => {
    let map = memCases.get(projectId);
    if (!map) {
      map = new Map();
      memCases.set(projectId, map);
    }
    return map;
  };
  const projectEvents = (projectId: string) => {
    let list = memActivity.get(projectId);
    if (!list) {
      list = [];
      memActivity.set(projectId, list);
    }
    return list;
  };

  const ready: Promise<void> = (async () => {
    if (!pgPool) return;
    await pgPool.query(`
      CREATE TABLE IF NOT EXISTS vitryc_cloud_cases (
        id TEXT PRIMARY KEY,
        project_id TEXT NOT NULL,
        title TEXT NOT NULL,
        run_name TEXT NOT NULL,
        kind TEXT NOT NULL,
        status TEXT NOT NULL,
        disposition TEXT NOT NULL DEFAULT 'open',
        version INTEGER NOT NULL DEFAULT 0,
        source TEXT NOT NULL,
        pin TEXT NOT NULL,
        payload_json JSONB NOT NULL,
        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
        updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
      );
      CREATE INDEX IF NOT EXISTS idx_vitryc_cloud_cases_project
        ON vitryc_cloud_cases (project_id, updated_at DESC);

      CREATE TABLE IF NOT EXISTS vitryc_cloud_reviews (
        id BIGSERIAL PRIMARY KEY,
        project_id TEXT NOT NULL,
        case_id TEXT NOT NULL,
        submission TEXT NOT NULL,
        version INTEGER NOT NULL,
        actor TEXT NOT NULL,
        disposition TEXT NOT NULL,
        note TEXT NOT NULL,
        before_cutoff INTEGER,
        after_cutoff INTEGER,
        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
        UNIQUE (project_id, case_id, submission)
      );

      CREATE TABLE IF NOT EXISTS vitryc_cloud_activity (
        revision BIGSERIAL PRIMARY KEY,
        project_id TEXT NOT NULL,
        actor TEXT NOT NULL,
        action TEXT NOT NULL,
        case_id TEXT NOT NULL,
        title TEXT NOT NULL,
        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
      );
      CREATE INDEX IF NOT EXISTS idx_vitryc_cloud_activity_project
        ON vitryc_cloud_activity (project_id, revision DESC);
    `);
  })();

  function rowToItem(r: Record<string, unknown>): CaseItem {
    return {
      id: String(r.id),
      title: String(r.title),
      run: String(r.run_name),
      kind: r.kind === "capture" ? "capture" : "playback",
      status: String(r.status) as CaseItem["status"],
      disposition: (r.disposition as CaseItem["disposition"]) || "open",
      version: Number(r.version ?? 0),
      created:
        r.created_at instanceof Date
          ? r.created_at.toISOString()
          : String(r.created_at),
      updated:
        r.updated_at instanceof Date
          ? r.updated_at.toISOString()
          : String(r.updated_at),
      source: String(r.source),
    };
  }

  async function currentRevision(projectId: string): Promise<number> {
    await ready;
    if (pgPool) {
      const res = await pgPool.query<{ rev: string | null }>(
        "SELECT COALESCE(MAX(revision), 0)::text AS rev FROM vitryc_cloud_activity WHERE project_id = $1",
        [projectId],
      );
      return Number(res.rows[0]?.rev ?? 0);
    }
    const list = projectEvents(projectId);
    return list[0]?.revision ?? 0;
  }

  async function insertCase(
    projectId: string,
    actor: string,
    entry: {
      title: string;
      run: string;
      kind: "playback" | "capture";
      status: CaseItem["status"];
      source: string;
      payload: Record<string, unknown>;
    },
  ): Promise<{ id: string; pin: string }> {
    await ready;
    const id = randomUUID();
    const pin = sha256Pin(entry.payload);
    const now = new Date().toISOString();
    const action = entry.kind === "playback" ? "playback.import" : "capture.import";

    if (pgPool) {
      await pgPool.query(
        `INSERT INTO vitryc_cloud_cases
          (id, project_id, title, run_name, kind, status, disposition, version, source, pin, payload_json, created_at, updated_at)
         VALUES ($1,$2,$3,$4,$5,$6,'open',0,$7,$8,$9::jsonb,$10,$10)`,
        [
          id,
          projectId,
          entry.title,
          entry.run,
          entry.kind,
          entry.status,
          entry.source,
          pin,
          JSON.stringify(entry.payload),
          now,
        ],
      );
      await pgPool.query(
        `INSERT INTO vitryc_cloud_activity (project_id, actor, action, case_id, title, created_at)
         VALUES ($1,$2,$3,$4,$5,$6)`,
        [projectId, actor, action, id, entry.title, now],
      );
    } else {
      projectCases(projectId).set(id, {
        item: {
          id,
          title: entry.title,
          run: entry.run,
          kind: entry.kind,
          status: entry.status,
          disposition: "open",
          version: 0,
          created: now,
          updated: now,
          source: entry.source,
        },
        pin,
        payload: entry.payload,
        reviews: [],
      });
      projectEvents(projectId).unshift({
        revision: ++memRevision,
        created: now,
        actor,
        action,
        case_id: id,
        title: entry.title,
      });
    }

    return { id, pin };
  }

  return {
    async overview(projectId) {
      await ready;
      const rev = await currentRevision(projectId);
      if (pgPool) {
        const res = await pgPool.query<Record<string, unknown>>(
          `SELECT id, title, run_name, kind, status, disposition, version, source, created_at, updated_at
           FROM vitryc_cloud_cases
           WHERE project_id = $1
           ORDER BY updated_at DESC`,
          [projectId],
        );
        return { revision: rev, items: res.rows.map(rowToItem) };
      }
      const items = [...projectCases(projectId).values()]
        .map((c) => ({ ...c.item }))
        .sort((a, b) => b.updated.localeCompare(a.updated));
      return { revision: rev, items };
    },

    async revision(projectId) {
      return { revision: await currentRevision(projectId) };
    },

    async activity(projectId) {
      await ready;
      if (pgPool) {
        const res = await pgPool.query<Record<string, unknown>>(
          `SELECT revision, created_at, actor, action, case_id, title
           FROM vitryc_cloud_activity
           WHERE project_id = $1
           ORDER BY revision DESC
           LIMIT 100`,
          [projectId],
        );
        return {
          events: res.rows.map((r) => ({
            revision: Number(r.revision),
            created:
              r.created_at instanceof Date
                ? r.created_at.toISOString()
                : String(r.created_at),
            actor: String(r.actor),
            action: String(r.action),
            case_id: String(r.case_id),
            title: String(r.title),
          })),
        };
      }
      return { events: projectEvents(projectId).slice(0, 100) };
    },

    async detail(projectId, caseId) {
      await ready;
      if (pgPool) {
        const res = await pgPool.query<Record<string, unknown>>(
          `SELECT id, title, run_name, kind, status, disposition, version, source, pin, payload_json, created_at, updated_at
           FROM vitryc_cloud_cases
           WHERE project_id = $1 AND id = $2`,
          [projectId, caseId],
        );
        const row = res.rows[0];
        if (!row) return null;
        const revRes = await pgPool.query<Record<string, unknown>>(
          `SELECT version, actor, created_at, disposition, note, before_cutoff, after_cutoff
           FROM vitryc_cloud_reviews
           WHERE project_id = $1 AND case_id = $2
           ORDER BY version ASC`,
          [projectId, caseId],
        );
        const payload =
          typeof row.payload_json === "string"
            ? (JSON.parse(row.payload_json) as Record<string, unknown>)
            : (row.payload_json as Record<string, unknown>);
        return {
          item: rowToItem(row),
          pin: String(row.pin),
          payload,
          reviews: revRes.rows.map((r) => ({
            version: Number(r.version),
            actor: String(r.actor),
            created:
              r.created_at instanceof Date
                ? r.created_at.toISOString()
                : String(r.created_at),
            disposition: r.disposition as CaseReview["disposition"],
            note: String(r.note),
            before:
              r.before_cutoff === null || r.before_cutoff === undefined
                ? null
                : Number(r.before_cutoff),
            after:
              r.after_cutoff === null || r.after_cutoff === undefined
                ? null
                : Number(r.after_cutoff),
          })),
        };
      }

      const rec = projectCases(projectId).get(caseId);
      if (!rec) return null;
      return {
        item: { ...rec.item },
        pin: rec.pin,
        payload: rec.payload,
        reviews: rec.reviews.map(({ submission: _s, ...r }) => r),
      };
    },

    async ingestPlayback(projectId, actor, body) {
      if (
        body.format === "vitryc-playback-1" &&
        Array.isArray(body.frames) &&
        body.frames.length > 0
      ) {
        const last = body.frames[body.frames.length - 1] as Record<string, unknown>;
        const status =
          last?.status === "clear" ||
          last?.status === "unknown" ||
          last?.status === "violation"
            ? last.status
            : "unknown";
        const run =
          typeof body.run === "string" && body.run.trim()
            ? body.run.trim()
            : "playback-run";
        const title =
          typeof body.contract === "string" && body.contract.trim()
            ? body.contract.trim()
            : run;
        return insertCase(projectId, actor, {
          title,
          run,
          kind: "playback",
          status,
          source: "import",
          payload: body,
        });
      }

      if (
        typeof body.starter !== "string" ||
        !CLOUD_STARTERS.includes(body.starter as (typeof CLOUD_STARTERS)[number]) ||
        !isObject(body.trace)
      ) {
        throw new CaseStoreError(
          400,
          "Choose a Studio starter and provide a trace object.",
        );
      }
      const run =
        typeof body.trace.run === "string" && body.trace.run.trim().length > 0
          ? body.trace.run.trim().slice(0, 96)
          : `${body.starter}-import`;
      const at = typeof body.at === "number" ? body.at : 10;
      const known = typeof body.known === "number" ? body.known : 15;
      const built = buildStarterPlayback(body.starter, run, at, known);
      const frames = built.payload.frames as Array<{ status: CaseItem["status"] }>;
      const finalStatus = frames[frames.length - 1]?.status ?? "unknown";
      return insertCase(projectId, actor, {
        title: built.title,
        run,
        kind: "playback",
        status: finalStatus,
        source: run.endsWith("-import") ? "demo" : "import",
        payload: built.payload,
      });
    },

    async ingestCapture(projectId, actor, body) {
      if (body.format !== "vitryc-capture-1" || !Array.isArray(body.spans)) {
        throw new CaseStoreError(
          400,
          "Expected a vitryc-capture-1 JSON payload with spans.",
        );
      }
      const run =
        typeof body.run === "string" && body.run.trim()
          ? body.run.trim().slice(0, 96)
          : `capture-${randomUUID().slice(0, 8)}`;
      const source =
        typeof body.source === "string" && body.source.trim()
          ? body.source.trim().slice(0, 64)
          : "sdk";
      const status = body.status === "error" ? "error" : "ok";
      const durationMs =
        typeof body.duration_ms === "number" &&
        Number.isSafeInteger(body.duration_ms) &&
        body.duration_ms >= 0
          ? body.duration_ms
          : 0;
      const spans = body.spans.map((raw) => {
        const s = isObject(raw) ? raw : {};
        return {
          name: typeof s.name === "string" && s.name ? s.name : "step",
          kind: s.kind === "model" || s.kind === "tool" ? s.kind : "step",
          status: s.status === "error" ? "error" : "ok",
          duration_ms:
            typeof s.duration_ms === "number" &&
            Number.isSafeInteger(s.duration_ms) &&
            s.duration_ms >= 0
              ? s.duration_ms
              : 0,
          input_tokens:
            typeof s.input_tokens === "number" &&
            Number.isSafeInteger(s.input_tokens) &&
            s.input_tokens >= 0
              ? s.input_tokens
              : null,
          output_tokens:
            typeof s.output_tokens === "number" &&
            Number.isSafeInteger(s.output_tokens) &&
            s.output_tokens >= 0
              ? s.output_tokens
              : null,
        };
      });
      const normalized = {
        format: "vitryc-capture-1",
        run,
        source,
        status,
        duration_ms: durationMs,
        spans,
      };
      return insertCase(projectId, actor, {
        title: run,
        run,
        kind: "capture",
        status,
        source,
        payload: normalized,
      });
    },

    async addReview(projectId, caseId, actor, body) {
      await ready;
      if (!body.submission || typeof body.note !== "string") {
        throw new CaseStoreError(400, "Invalid review submission.");
      }
      const existing = await this.detail(projectId, caseId);
      if (!existing) throw new CaseStoreError(404, "Case not found.");

      const disposition =
        body.disposition === "escalate" || body.disposition === "resolved"
          ? body.disposition
          : "open";
      const now = new Date().toISOString();

      if (pgPool) {
        const dup = await pgPool.query<{ version: number }>(
          `SELECT version FROM vitryc_cloud_reviews WHERE project_id = $1 AND case_id = $2 AND submission = $3`,
          [projectId, caseId, body.submission],
        );
        if (dup.rows[0]) return { version: Number(dup.rows[0].version) };

        if (body.expected_version !== existing.item.version) {
          throw new CaseStoreError(
            409,
            "A newer note arrived for this case. Refresh before saving.",
          );
        }
        const nextVersion = existing.item.version + 1;
        await pgPool.query(
          `INSERT INTO vitryc_cloud_reviews
            (project_id, case_id, submission, version, actor, disposition, note, before_cutoff, after_cutoff, created_at)
           VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10)`,
          [
            projectId,
            caseId,
            body.submission,
            nextVersion,
            actor,
            disposition,
            body.note,
            body.before,
            body.after,
            now,
          ],
        );
        await pgPool.query(
          `UPDATE vitryc_cloud_cases SET version = $1, disposition = $2, updated_at = $3
           WHERE project_id = $4 AND id = $5`,
          [nextVersion, disposition, now, projectId, caseId],
        );
        await pgPool.query(
          `INSERT INTO vitryc_cloud_activity (project_id, actor, action, case_id, title, created_at)
           VALUES ($1,$2,'case.review',$3,$4,$5)`,
          [projectId, actor, caseId, existing.item.title, now],
        );
        return { version: nextVersion };
      }

      const rec = projectCases(projectId).get(caseId)!;
      const dup = rec.reviews.find((r) => r.submission === body.submission);
      if (dup) return { version: dup.version };
      if (body.expected_version !== rec.item.version) {
        throw new CaseStoreError(
          409,
          "A newer note arrived for this case. Refresh before saving.",
        );
      }
      const nextVersion = rec.item.version + 1;
      rec.reviews.push({
        submission: body.submission,
        version: nextVersion,
        actor,
        created: now,
        disposition,
        note: body.note,
        before: body.before,
        after: body.after,
      });
      rec.item.version = nextVersion;
      rec.item.disposition = disposition;
      rec.item.updated = now;
      projectEvents(projectId).unshift({
        revision: ++memRevision,
        created: now,
        actor,
        action: "case.review",
        case_id: caseId,
        title: rec.item.title,
      });
      return { version: nextVersion };
    },

    async report(projectId) {
      const { revision, items } = await this.overview(projectId);
      const byStatus: Record<string, number> = {};
      const byDisposition: Record<string, number> = {};
      for (const item of items) {
        byStatus[item.status] = (byStatus[item.status] ?? 0) + 1;
        byDisposition[item.disposition] = (byDisposition[item.disposition] ?? 0) + 1;
      }
      return {
        project: projectId,
        revision,
        total_cases: items.length,
        by_status: byStatus,
        by_disposition: byDisposition,
        generated_at: new Date().toISOString(),
      };
    },

    async close() {
      if (pgPool) await pgPool.end();
    },
  };
}
