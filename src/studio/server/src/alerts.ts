/**
 * Violation Alerts & Teammate Verification Assignments Store.
 *
 * Persists alert rules and review assignments in PostgreSQL 17 (with pure in-memory
 * Map fallback for unit tests), and dispatches branded Resend emails + optional
 * Slack/Discord/generic webhooks when policy violations, CI failures, or review
 * assignments occur.
 */
import { randomUUID } from "node:crypto";
import { Pool } from "pg";
import { isBlockedMetadataHost } from "./config.ts";
import { sendVitrycAlertEmail, sendVitrycAssignmentEmail } from "./email.ts";

export interface AlertSettings {
  projectId: string;
  organizationId: string;
  emailEnabled: boolean;
  recipients: string[];
  webhookUrl: string;
  sentryDsn: string;
  onViolation: boolean;
  onCiFail: boolean;
  browserPush: boolean;
  updatedAt: string;
}

export type VerificationStatus = "pending" | "verified" | "rejected";
export type VerificationTargetType = "case" | "run";

export interface VerificationAssignment {
  id: string;
  projectId: string;
  targetType: VerificationTargetType;
  targetId: string;
  targetTitle: string;
  assigneeEmail: string;
  assigneeName: string;
  assignedBy: string;
  status: VerificationStatus;
  note: string;
  emailSent: boolean;
  createdAt: string;
  updatedAt: string;
}

export interface AlertDispatchResult {
  emailSent: boolean;
  webhookSent: boolean;
  sentrySent: boolean;
  recipientsNotified: number;
  note: string;
}

export interface AlertStore {
  getAlertSettings(projectId: string, organizationId: string): Promise<AlertSettings>;
  updateAlertSettings(input: {
    projectId: string;
    organizationId: string;
    emailEnabled?: boolean;
    recipients?: string[];
    webhookUrl?: string;
    sentryDsn?: string;
    onViolation?: boolean;
    onCiFail?: boolean;
    browserPush?: boolean;
  }): Promise<AlertSettings>;
  notifyViolation(input: {
    projectId: string;
    organizationId: string;
    kind: "violation" | "ci_fail" | "test";
    title: string;
    summary: string;
    studioUrl: string;
  }): Promise<AlertDispatchResult>;
  listAssignments(
    projectId: string,
    filter?: { targetType?: string | null; targetId?: string | null },
  ): Promise<VerificationAssignment[]>;
  createAssignment(input: {
    projectId: string;
    targetType: VerificationTargetType;
    targetId: string;
    targetTitle: string;
    assigneeEmail: string;
    assigneeName?: string | null;
    assignedBy: string;
    note?: string | null;
    studioUrl: string;
  }): Promise<VerificationAssignment>;
  updateAssignmentStatus(
    projectId: string,
    assignmentId: string,
    status: VerificationStatus,
    note?: string | null,
  ): Promise<VerificationAssignment>;
  close(): Promise<void>;
}

function validateWebhookUrl(raw: string): string {
  const trimmed = raw.trim();
  if (!trimmed) return "";
  let parsed: URL;
  try {
    parsed = new URL(trimmed);
  } catch {
    throw new Error("Webhook URL must be a valid https:// or http:// URL.");
  }
  if (parsed.protocol !== "https:" && parsed.protocol !== "http:") {
    throw new Error("Webhook URL must use https:// or http://.");
  }
  if (isBlockedMetadataHost(parsed.hostname)) {
    throw new Error("Cloud metadata endpoints are not allowed as webhooks.");
  }
  return trimmed;
}

function normalizeRecipients(list: string[]): string[] {
  const out: string[] = [];
  for (const raw of list) {
    const clean = raw.trim().toLowerCase();
    if (clean && /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(clean) && !out.includes(clean)) {
      out.push(clean);
    }
  }
  return out.slice(0, 20);
}

function validateSentryDsn(raw: string): string {
  const trimmed = raw.trim();
  if (!trimmed) return "";
  let parsed: URL;
  try {
    parsed = new URL(trimmed);
  } catch {
    throw new Error("Sentry DSN must be a valid https://<key>@<host>/<project_id> URL.");
  }
  const projectId = parsed.pathname.replace(/^\/+|\/+$/g, "").split("/").pop() ?? "";
  if (
    (parsed.protocol !== "https:" && parsed.protocol !== "http:") ||
    !parsed.username ||
    !parsed.hostname ||
    !projectId
  ) {
    throw new Error("Sentry DSN must match https://<public_key>@<host>/<project_id>.");
  }
  if (isBlockedMetadataHost(parsed.hostname)) {
    throw new Error("Cloud metadata endpoints are not allowed as a Sentry DSN.");
  }
  return trimmed;
}

async function postSentryEvent(
  dsn: string,
  payload: { title: string; summary: string; kind: string; projectId: string; studioUrl: string },
): Promise<boolean> {
  if (!dsn) return false;
  try {
    const parsed = new URL(dsn);
    const projectId = parsed.pathname.replace(/^\/+|\/+$/g, "").split("/").pop() ?? "";
    const port = parsed.port ? `:${parsed.port}` : "";
    const endpoint = `${parsed.protocol}//${parsed.hostname}${port}/api/${projectId}/store/`;
    const authHeader = `Sentry sentry_version=7, sentry_client=vitryc-studio/0.29, sentry_key=${parsed.username}`;
    const res = await fetch(endpoint, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-Sentry-Auth": authHeader,
      },
      body: JSON.stringify({
        event_id: randomUUID().replace(/-/g, ""),
        timestamp: new Date().toISOString(),
        platform: "node",
        level: payload.kind === "test" ? "info" : "error",
        logger: "vitryc.studio",
        message: `[Vitryc ${payload.kind.toUpperCase()}] ${payload.title}`,
        tags: {
          "vitryc.project": payload.projectId,
          "vitryc.kind": payload.kind,
        },
        extra: {
          summary: payload.summary,
          studioUrl: payload.studioUrl,
        },
      }),
      signal: AbortSignal.timeout(5_000),
    });
    return res.ok;
  } catch {
    return false;
  }
}

async function postWebhook(
  webhookUrl: string,
  payload: { title: string; summary: string; kind: string; projectId: string; studioUrl: string },
): Promise<boolean> {
  if (!webhookUrl) return false;
  try {
    // Compatible with Slack Incoming Webhooks, Discord (content), and generic JSON receivers.
    const text = `[Vitryc ${payload.kind.toUpperCase()}] ${payload.title} — ${payload.summary} (${payload.studioUrl})`;
    const res = await fetch(webhookUrl, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        text,
        content: text,
        vitryc: payload,
      }),
      signal: AbortSignal.timeout(5_000),
    });
    return res.ok;
  } catch {
    return false;
  }
}

export function createAlertStore(opts: { databaseUrl?: string | null }): AlertStore {
  const usePg = Boolean(opts.databaseUrl && /^postgres(ql)?:\/\//i.test(opts.databaseUrl));
  const pool = usePg ? new Pool({ connectionString: opts.databaseUrl!, max: 4 }) : null;
  const rulesMem = new Map<string, AlertSettings>();
  const assignMem = new Map<string, VerificationAssignment>();
  let readyPromise: Promise<void> | null = null;

  async function ensureSchema(): Promise<void> {
    if (!pool) return;
    if (!readyPromise) {
      readyPromise = pool
        .query(`
          CREATE TABLE IF NOT EXISTS vitryc_alert_rules (
            project_id TEXT PRIMARY KEY,
            organization_id TEXT NOT NULL,
            email_enabled BOOLEAN NOT NULL DEFAULT TRUE,
            recipients_json JSONB NOT NULL DEFAULT '[]'::jsonb,
            webhook_url TEXT NOT NULL DEFAULT '',
            sentry_dsn TEXT NOT NULL DEFAULT '',
            on_violation BOOLEAN NOT NULL DEFAULT TRUE,
            on_ci_fail BOOLEAN NOT NULL DEFAULT TRUE,
            browser_push BOOLEAN NOT NULL DEFAULT FALSE,
            updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
          );
          ALTER TABLE vitryc_alert_rules ADD COLUMN IF NOT EXISTS sentry_dsn TEXT NOT NULL DEFAULT '';
          CREATE TABLE IF NOT EXISTS vitryc_assignments (
            id TEXT PRIMARY KEY,
            project_id TEXT NOT NULL,
            target_type TEXT NOT NULL,
            target_id TEXT NOT NULL,
            target_title TEXT NOT NULL,
            assignee_email TEXT NOT NULL,
            assignee_name TEXT NOT NULL,
            assigned_by TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'pending',
            note TEXT NOT NULL DEFAULT '',
            email_sent BOOLEAN NOT NULL DEFAULT FALSE,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
          );
          CREATE INDEX IF NOT EXISTS idx_vitryc_assignments_proj ON vitryc_assignments (project_id, target_type, target_id);
        `)
        .then(() => undefined);
    }
    return readyPromise;
  }

  function defaultRule(projectId: string, organizationId: string): AlertSettings {
    return {
      projectId,
      organizationId,
      emailEnabled: true,
      recipients: [],
      webhookUrl: "",
      sentryDsn: process.env.SENTRY_DSN?.trim() || "",
      onViolation: true,
      onCiFail: true,
      browserPush: false,
      updatedAt: new Date().toISOString(),
    };
  }

  return {
    async getAlertSettings(projectId: string, organizationId: string): Promise<AlertSettings> {
      if (pool) {
        await ensureSchema();
        const { rows } = await pool.query<{
          project_id: string;
          organization_id: string;
          email_enabled: boolean;
          recipients_json: string[];
          webhook_url: string;
          sentry_dsn?: string;
          on_violation: boolean;
          on_ci_fail: boolean;
          browser_push: boolean;
          updated_at: Date | string;
        }>(`SELECT * FROM vitryc_alert_rules WHERE project_id = $1`, [projectId]);
        const row = rows[0];
        if (!row) return defaultRule(projectId, organizationId);
        return {
          projectId: row.project_id,
          organizationId: row.organization_id,
          emailEnabled: Boolean(row.email_enabled),
          recipients: Array.isArray(row.recipients_json) ? row.recipients_json : [],
          webhookUrl: row.webhook_url || "",
          sentryDsn: row.sentry_dsn || process.env.SENTRY_DSN?.trim() || "",
          onViolation: Boolean(row.on_violation),
          onCiFail: Boolean(row.on_ci_fail),
          browserPush: Boolean(row.browser_push),
          updatedAt:
            row.updated_at instanceof Date ? row.updated_at.toISOString() : String(row.updated_at),
        };
      }
      return rulesMem.get(projectId) ?? defaultRule(projectId, organizationId);
    },

    async updateAlertSettings(input): Promise<AlertSettings> {
      const current = await this.getAlertSettings(input.projectId, input.organizationId);
      const next: AlertSettings = {
        projectId: input.projectId,
        organizationId: input.organizationId,
        emailEnabled: input.emailEnabled ?? current.emailEnabled,
        recipients:
          input.recipients !== undefined ? normalizeRecipients(input.recipients) : current.recipients,
        webhookUrl:
          input.webhookUrl !== undefined ? validateWebhookUrl(input.webhookUrl) : current.webhookUrl,
        sentryDsn:
          input.sentryDsn !== undefined ? validateSentryDsn(input.sentryDsn) : current.sentryDsn,
        onViolation: input.onViolation ?? current.onViolation,
        onCiFail: input.onCiFail ?? current.onCiFail,
        browserPush: input.browserPush ?? current.browserPush,
        updatedAt: new Date().toISOString(),
      };
      if (pool) {
        await ensureSchema();
        await pool.query(
          `INSERT INTO vitryc_alert_rules
             (project_id, organization_id, email_enabled, recipients_json, webhook_url, sentry_dsn, on_violation, on_ci_fail, browser_push, updated_at)
           VALUES ($1, $2, $3, $4::jsonb, $5, $6, $7, $8, $9, $10)
           ON CONFLICT (project_id) DO UPDATE SET
             organization_id = EXCLUDED.organization_id,
             email_enabled = EXCLUDED.email_enabled,
             recipients_json = EXCLUDED.recipients_json,
             webhook_url = EXCLUDED.webhook_url,
             sentry_dsn = EXCLUDED.sentry_dsn,
             on_violation = EXCLUDED.on_violation,
             on_ci_fail = EXCLUDED.on_ci_fail,
             browser_push = EXCLUDED.browser_push,
             updated_at = EXCLUDED.updated_at`,
          [
            next.projectId,
            next.organizationId,
            next.emailEnabled,
            JSON.stringify(next.recipients),
            next.webhookUrl,
            next.sentryDsn,
            next.onViolation,
            next.onCiFail,
            next.browserPush,
            next.updatedAt,
          ],
        );
        return next;
      }
      rulesMem.set(next.projectId, next);
      return next;
    },

    async notifyViolation(input): Promise<AlertDispatchResult> {
      const rule = await this.getAlertSettings(input.projectId, input.organizationId);
      if (input.kind === "violation" && !rule.onViolation) {
        return { emailSent: false, webhookSent: false, sentrySent: false, recipientsNotified: 0, note: "Violation alerts disabled." };
      }
      if (input.kind === "ci_fail" && !rule.onCiFail) {
        return { emailSent: false, webhookSent: false, sentrySent: false, recipientsNotified: 0, note: "CI failure alerts disabled." };
      }
      let emailSent = false;
      let recipientsNotified = 0;
      if (rule.emailEnabled && rule.recipients.length > 0) {
        const res = await sendVitrycAlertEmail({
          to: rule.recipients,
          projectName: input.projectId,
          kind: input.kind,
          title: input.title,
          summary: input.summary,
          studioUrl: input.studioUrl,
        });
        emailSent = res.sent;
        if (res.sent) recipientsNotified = rule.recipients.length;
      }
      const webhookSent = rule.webhookUrl
        ? await postWebhook(rule.webhookUrl, {
            title: input.title,
            summary: input.summary,
            kind: input.kind,
            projectId: input.projectId,
            studioUrl: input.studioUrl,
          })
        : false;
      const effectiveSentryDsn = rule.sentryDsn || process.env.SENTRY_DSN?.trim() || "";
      const sentrySent = effectiveSentryDsn
        ? await postSentryEvent(effectiveSentryDsn, {
            title: input.title,
            summary: input.summary,
            kind: input.kind,
            projectId: input.projectId,
            studioUrl: input.studioUrl,
          })
        : false;
      const parts: string[] = [];
      if (emailSent) parts.push(`Email sent to ${recipientsNotified} recipient(s)`);
      if (webhookSent) parts.push("Webhook delivered");
      if (sentrySent) parts.push("Sentry event captured");
      if (parts.length === 0) {
        parts.push(
          rule.recipients.length === 0 && !rule.webhookUrl && !effectiveSentryDsn
            ? "Add at least one recipient email, Sentry DSN, or webhook URL first."
            : "Alert queued (check RESEND_API_KEY, Sentry DSN, or webhook reachability).",
        );
      }
      return {
        emailSent,
        webhookSent,
        sentrySent,
        recipientsNotified,
        note: parts.join(" · "),
      };
    },

    async listAssignments(projectId, filter): Promise<VerificationAssignment[]> {
      if (pool) {
        await ensureSchema();
        const params: unknown[] = [projectId];
        const clauses = ["project_id = $1"];
        if (filter?.targetType) {
          params.push(filter.targetType);
          clauses.push(`target_type = $${params.length}`);
        }
        if (filter?.targetId) {
          params.push(filter.targetId);
          clauses.push(`target_id = $${params.length}`);
        }
        const { rows } = await pool.query<{
          id: string;
          project_id: string;
          target_type: VerificationTargetType;
          target_id: string;
          target_title: string;
          assignee_email: string;
          assignee_name: string;
          assigned_by: string;
          status: VerificationStatus;
          note: string;
          email_sent: boolean;
          created_at: Date | string;
          updated_at: Date | string;
        }>(`SELECT * FROM vitryc_assignments WHERE ${clauses.join(" AND ")} ORDER BY created_at DESC LIMIT 100`, params);
        return rows.map((r) => ({
          id: r.id,
          projectId: r.project_id,
          targetType: r.target_type,
          targetId: r.target_id,
          targetTitle: r.target_title,
          assigneeEmail: r.assignee_email,
          assigneeName: r.assignee_name,
          assignedBy: r.assigned_by,
          status: r.status,
          note: r.note,
          emailSent: Boolean(r.email_sent),
          createdAt: r.created_at instanceof Date ? r.created_at.toISOString() : String(r.created_at),
          updatedAt: r.updated_at instanceof Date ? r.updated_at.toISOString() : String(r.updated_at),
        }));
      }
      return [...assignMem.values()]
        .filter((a) => {
          if (a.projectId !== projectId) return false;
          if (filter?.targetType && a.targetType !== filter.targetType) return false;
          if (filter?.targetId && a.targetId !== filter.targetId) return false;
          return true;
        })
        .sort((a, b) => b.createdAt.localeCompare(a.createdAt));
    },

    async createAssignment(input): Promise<VerificationAssignment> {
      const email = input.assigneeEmail.trim().toLowerCase();
      if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) {
        throw new Error("A valid teammate email is required for verification assignment.");
      }
      const assigneeName = (input.assigneeName?.trim() || email.split("@")[0] || email).slice(0, 120);
      const note = (input.note ?? "").trim().slice(0, 500);
      const now = new Date().toISOString();
      const emailRes = await sendVitrycAssignmentEmail({
        to: email,
        assigneeName,
        assignedBy: input.assignedBy,
        projectName: input.projectId,
        targetType: input.targetType,
        targetTitle: input.targetTitle,
        note,
        studioUrl: input.studioUrl,
      });
      const rec: VerificationAssignment = {
        id: randomUUID(),
        projectId: input.projectId,
        targetType: input.targetType,
        targetId: input.targetId,
        targetTitle: input.targetTitle.trim() || input.targetId,
        assigneeEmail: email,
        assigneeName,
        assignedBy: input.assignedBy,
        status: "pending",
        note,
        emailSent: emailRes.sent,
        createdAt: now,
        updatedAt: now,
      };
      if (pool) {
        await ensureSchema();
        await pool.query(
          `INSERT INTO vitryc_assignments
             (id, project_id, target_type, target_id, target_title, assignee_email, assignee_name, assigned_by, status, note, email_sent, created_at, updated_at)
           VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13)`,
          [
            rec.id,
            rec.projectId,
            rec.targetType,
            rec.targetId,
            rec.targetTitle,
            rec.assigneeEmail,
            rec.assigneeName,
            rec.assignedBy,
            rec.status,
            rec.note,
            rec.emailSent,
            rec.createdAt,
            rec.updatedAt,
          ],
        );
        return rec;
      }
      assignMem.set(rec.id, rec);
      return rec;
    },

    async updateAssignmentStatus(projectId, assignmentId, status, note): Promise<VerificationAssignment> {
      const now = new Date().toISOString();
      if (pool) {
        await ensureSchema();
        const { rows } = await pool.query<{
          id: string;
          project_id: string;
          target_type: VerificationTargetType;
          target_id: string;
          target_title: string;
          assignee_email: string;
          assignee_name: string;
          assigned_by: string;
          status: VerificationStatus;
          note: string;
          email_sent: boolean;
          created_at: Date | string;
          updated_at: Date | string;
        }>(
          `UPDATE vitryc_assignments
           SET status = $3, note = COALESCE($4, note), updated_at = $5
           WHERE project_id = $1 AND id = $2
           RETURNING *`,
          [projectId, assignmentId, status, note ?? null, now],
        );
        const r = rows[0];
        if (!r) throw new Error("Verification assignment not found.");
        return {
          id: r.id,
          projectId: r.project_id,
          targetType: r.target_type,
          targetId: r.target_id,
          targetTitle: r.target_title,
          assigneeEmail: r.assignee_email,
          assigneeName: r.assignee_name,
          assignedBy: r.assigned_by,
          status: r.status,
          note: r.note,
          emailSent: Boolean(r.email_sent),
          createdAt: r.created_at instanceof Date ? r.created_at.toISOString() : String(r.created_at),
          updatedAt: r.updated_at instanceof Date ? r.updated_at.toISOString() : String(r.updated_at),
        };
      }
      const existing = assignMem.get(assignmentId);
      if (!existing || existing.projectId !== projectId) {
        throw new Error("Verification assignment not found.");
      }
      const updated: VerificationAssignment = {
        ...existing,
        status,
        note: note !== undefined && note !== null ? note.trim().slice(0, 500) : existing.note,
        updatedAt: now,
      };
      assignMem.set(assignmentId, updated);
      return updated;
    },

    async close(): Promise<void> {
      if (pool) await pool.end();
    },
  };
}
