/**
 * Multi-Project Control Plane Store (org-scoped projects under one Better Auth org).
 *
 * Allows a single organization (e.g. Vitro Dynamics Ltd) with one team roster
 * and RBAC model to manage multiple isolated projects (e.g. Vitryc, Sede) cleanly.
 * Persists to PostgreSQL 17 with a pure in-memory Map fallback for unit tests.
 */
import { randomUUID } from "node:crypto";
import { Pool } from "pg";

export interface StudioProjectRecord {
  id: string;
  organizationId: string;
  organizationName: string;
  slug: string;
  name: string;
  description: string;
  createdBy: string;
  createdAt: string;
}

export interface StudioProjectStore {
  listForOrganizations(orgIds: string[]): Promise<StudioProjectRecord[]>;
  createProject(input: {
    organizationId: string;
    organizationName: string;
    name: string;
    slug?: string | null;
    description?: string | null;
    createdBy: string;
  }): Promise<StudioProjectRecord>;
  deleteProject(organizationId: string, projectIdOrSlug: string): Promise<boolean>;
  close(): Promise<void>;
}

const SLUG_PATTERN = /^[a-z0-9][a-z0-9._-]{0,62}$/;

export function normalizeProjectSlug(name: string, explicitSlug?: string | null): string {
  const base = (explicitSlug?.trim() || name.trim())
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "")
    .slice(0, 48);
  const slug = base || `project-${randomUUID().slice(0, 6)}`;
  if (!SLUG_PATTERN.test(slug)) {
    throw new Error("Project slug must contain lowercase letters, numbers, or hyphens.");
  }
  return slug;
}

export function createProjectStore(opts: { databaseUrl?: string | null }): StudioProjectStore {
  const usePg = Boolean(opts.databaseUrl && /^postgres(ql)?:\/\//i.test(opts.databaseUrl));
  const pool = usePg ? new Pool({ connectionString: opts.databaseUrl!, max: 4 }) : null;
  const mem = new Map<string, StudioProjectRecord>();
  let readyPromise: Promise<void> | null = null;

  async function ensureSchema(): Promise<void> {
    if (!pool) return;
    if (!readyPromise) {
      readyPromise = pool
        .query(`
          CREATE TABLE IF NOT EXISTS vitryc_projects (
            id TEXT PRIMARY KEY,
            organization_id TEXT NOT NULL,
            organization_name TEXT NOT NULL,
            slug TEXT NOT NULL,
            name TEXT NOT NULL,
            description TEXT NOT NULL DEFAULT '',
            created_by TEXT NOT NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            UNIQUE (organization_id, slug)
          );
          CREATE INDEX IF NOT EXISTS idx_vitryc_projects_org ON vitryc_projects (organization_id);
        `)
        .then(() => undefined);
    }
    return readyPromise;
  }

  return {
    async listForOrganizations(orgIds: string[]): Promise<StudioProjectRecord[]> {
      const clean = [...new Set(orgIds.map((v) => v.trim()).filter(Boolean))];
      if (clean.length === 0) return [];
      if (pool) {
        await ensureSchema();
        const { rows } = await pool.query<{
          id: string;
          organization_id: string;
          organization_name: string;
          slug: string;
          name: string;
          description: string;
          created_by: string;
          created_at: Date | string;
        }>(
          `SELECT id, organization_id, organization_name, slug, name, description, created_by, created_at
           FROM vitryc_projects
           WHERE organization_id = ANY($1::text[])
           ORDER BY created_at ASC`,
          [clean],
        );
        return rows.map((r) => ({
          id: r.id,
          organizationId: r.organization_id,
          organizationName: r.organization_name,
          slug: r.slug,
          name: r.name,
          description: r.description,
          createdBy: r.created_by,
          createdAt: r.created_at instanceof Date ? r.created_at.toISOString() : String(r.created_at),
        }));
      }
      return [...mem.values()]
        .filter((p) => clean.includes(p.organizationId))
        .sort((a, b) => a.createdAt.localeCompare(b.createdAt));
    },

    async createProject(input): Promise<StudioProjectRecord> {
      const name = input.name.trim();
      if (!name) throw new Error("Project name is required.");
      const slug = normalizeProjectSlug(name, input.slug);
      const description = (input.description ?? "").trim().slice(0, 240);
      const id = randomUUID();
      const createdAt = new Date().toISOString();
      const record: StudioProjectRecord = {
        id,
        organizationId: input.organizationId,
        organizationName: input.organizationName,
        slug,
        name,
        description,
        createdBy: input.createdBy,
        createdAt,
      };
      if (pool) {
        await ensureSchema();
        try {
          await pool.query(
            `INSERT INTO vitryc_projects (id, organization_id, organization_name, slug, name, description, created_by, created_at)
             VALUES ($1, $2, $3, $4, $5, $6, $7, $8)`,
            [
              record.id,
              record.organizationId,
              record.organizationName,
              record.slug,
              record.name,
              record.description,
              record.createdBy,
              record.createdAt,
            ],
          );
        } catch (err) {
          const msg = err instanceof Error ? err.message : "";
          if (msg.includes("unique") || msg.includes("duplicate")) {
            throw new Error(`A project with slug "${slug}" already exists in this organization.`);
          }
          throw err;
        }
        return record;
      }
      for (const existing of mem.values()) {
        if (existing.organizationId === record.organizationId && existing.slug === record.slug) {
          throw new Error(`A project with slug "${slug}" already exists in this organization.`);
        }
      }
      mem.set(record.id, record);
      return record;
    },

    async deleteProject(organizationId: string, projectIdOrSlug: string): Promise<boolean> {
      if (pool) {
        await ensureSchema();
        const res = await pool.query(
          `DELETE FROM vitryc_projects WHERE organization_id = $1 AND (id = $2 OR slug = $2)`,
          [organizationId, projectIdOrSlug],
        );
        return (res.rowCount ?? 0) > 0;
      }
      for (const [id, rec] of mem.entries()) {
        if (rec.organizationId === organizationId && (rec.id === projectIdOrSlug || rec.slug === projectIdOrSlug)) {
          mem.delete(id);
          return true;
        }
      }
      return false;
    },

    async close(): Promise<void> {
      if (pool) await pool.end();
    },
  };
}
