/**
 * Better Auth integration for Vitryc Studio (TypeScript GraphQL + Frontend).
 *
 * Plugins:
 *   - organization(): multi-tenant organizations, member roles, active-org scoping
 *   - apiKey(): scoped `vitryc_` API keys for CLI, SDKs, MCP, and CI
 *
 * Local-First Default:
 *   - `localFirst` defaults to `true` (overridable via `vitryc.json` studio.local_first
 *     or `VITRYC_LOCAL_MODE=0`).
 *   - On loopback in local-first mode, a local owner + default organization are
 *     bootstrapped once and `POST /api/auth/local-session` issues a real Better Auth
 *     HttpOnly session cookie so Studio opens with zero token copy-pasting.
 */
import { createHash, randomBytes, timingSafeEqual } from "node:crypto";
import { existsSync, readFileSync } from "node:fs";
import type { IncomingMessage } from "node:http";
import { resolve } from "node:path";
import { DatabaseSync } from "node:sqlite";
import { apiKey } from "@better-auth/api-key";
import { betterAuth } from "better-auth";
import { getMigrations } from "better-auth/db/migration";
import { fromNodeHeaders, toNodeHandler } from "better-auth/node";
import { organization } from "better-auth/plugins";
import { Pool } from "pg";
import { sendVitrycInviteEmail } from "./email.ts";

export interface AuthConfig {
  /** Path to SQLite auth database (or `:memory:` for tests). Ignored when `databaseUrl` is set. */
  authDbPath?: string;
  /** Optional PostgreSQL 17 connection string (`VITRYC_STUDIO_DSN`). */
  databaseUrl?: string | null;
  /** Public base URL for Better Auth cookies & callbacks. */
  baseURL?: string;
  /** Secret for signing session cookies; auto-generated per instance if omitted. */
  secret?: string;
  /** Local-first zero-friction default on loopback. Defaults to true unless overridden. */
  localFirst?: boolean;
  /** Default organization display name when bootstrapping local-first mode. */
  defaultOrgName?: string;
  /** Optional legacy static bearer token for backward-compatible scripts/tests. */
  legacyToken?: string;
}

export interface AuthIdentity {
  authenticated: boolean;
  mode: "session" | "api-key" | "legacy-token" | "local-first" | "anonymous";
  userId: string | null;
  email: string | null;
  name: string;
  organizationId: string | null;
  organizationSlug: string | null;
  role: string;
  apiKeyId?: string | null;
}

export interface ApiKeySummary {
  id: string;
  name: string | null;
  prefix: string | null;
  start: string | null;
  enabled: boolean;
  createdAt: string;
  expiresAt: string | null;
  role: string;
  organizationId: string | null;
}

export interface OrgSummary {
  id: string;
  name: string;
  slug: string;
  role: string;
}

const LOCAL_EMAIL = "local@vitryc.local";
const LOCAL_NAME = "Local Owner";
const LOCAL_ORG_SLUG = "vitryc-local";

function slugify(input: string): string {
  const clean = input
    .toLowerCase()
    .trim()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "")
    .slice(0, 48);
  return clean || "vitryc-org";
}

function safeHeaderEquals(actual: string | undefined, expected: string): boolean {
  if (!actual) return false;
  const a = createHash("sha256").update(actual, "utf8").digest();
  const b = createHash("sha256").update(expected, "utf8").digest();
  return timingSafeEqual(a, b);
}

export function isLoopbackAddress(remoteAddress: string | undefined): boolean {
  if (!remoteAddress) return true;
  return (
    remoteAddress === "127.0.0.1" ||
    remoteAddress === "::1" ||
    remoteAddress === "::ffff:127.0.0.1"
  );
}

export function isLocalRequest(req: IncomingMessage): boolean {
  const host = (req.headers.host ?? "").toLowerCase();
  const hostLocal =
    host === "" ||
    host === "127.0.0.1" ||
    host.startsWith("127.0.0.1:") ||
    host === "localhost" ||
    host.startsWith("localhost:") ||
    host === "[::1]" ||
    host.startsWith("[::1]:");
  if (!hostLocal) return false;
  // Direct host loopback, or Docker port-forwarded loopback (`127.0.0.1:PORT:PORT`)
  const remote = req.socket?.remoteAddress;
  if (isLoopbackAddress(remote)) return true;
  return Boolean(
    remote &&
      /^(::ffff:)?(172\.(1[6-9]|2\d|3[0-1])\.|192\.168\.|10\.)/.test(remote) &&
      process.env.VITRYC_STUDIO_BIND === "0.0.0.0",
  );
}

export function readLocalFirstConfig(configPath?: string): {
  localFirst: boolean;
  defaultOrgName: string;
} {
  let localFirst = true;
  let defaultOrgName = "Vitryc Local";
  const path = configPath ?? process.env.VITRYC_CONFIG ?? resolve(process.cwd(), "vitryc.json");
  if (existsSync(path)) {
    try {
      const parsed = JSON.parse(readFileSync(path, "utf8")) as {
        studio?: { local_first?: unknown; organization?: unknown };
      };
      if (typeof parsed.studio?.local_first === "boolean") {
        localFirst = parsed.studio.local_first;
      }
      if (typeof parsed.studio?.organization === "string" && parsed.studio.organization.trim()) {
        defaultOrgName = parsed.studio.organization.trim();
      }
    } catch {
      // Ignore malformed optional config file and keep safe local-first default.
    }
  }
  const envFlag = process.env.VITRYC_LOCAL_MODE?.trim().toLowerCase();
  if (envFlag === "0" || envFlag === "false" || envFlag === "off") {
    localFirst = false;
  } else if (envFlag === "1" || envFlag === "true" || envFlag === "on") {
    localFirst = true;
  }
  return { localFirst, defaultOrgName };
}

export interface OrgMemberSummary {
  id: string;
  userId: string;
  name: string;
  email: string;
  role: string;
  createdAt: string;
}

export interface OrgInvitationSummary {
  id: string;
  email: string;
  role: string;
  status: string;
  expiresAt: string;
  inviteUrl: string;
  emailSent?: boolean;
}

export interface OrgTeamSummary {
  organizationId: string;
  organizationName: string;
  organizationSlug: string;
  currentUserId: string | null;
  currentUserRole: string;
  canManageTeam: boolean;
  members: OrgMemberSummary[];
  invitations: OrgInvitationSummary[];
}

export interface StudioAuth {
  readonly localFirst: boolean;
  readonly socialProviders: { google: boolean; github: boolean; microsoft: boolean };
  readonly handler: ReturnType<typeof toNodeHandler>;
  readonly ready: Promise<void>;
  getLocalBootstrap(): Promise<{
    userId: string;
    organizationId: string;
    organizationSlug: string;
    cookieHeaders: string[];
  }>;
  resolveRequest(req: IncomingMessage): Promise<AuthIdentity>;
  listOrganizations(req: IncomingMessage, identity: AuthIdentity): Promise<OrgSummary[]>;
  createOrganization(
    req: IncomingMessage,
    identity: AuthIdentity,
    name: string,
    slug?: string,
  ): Promise<OrgSummary>;
  setActiveOrganization(
    req: IncomingMessage,
    identity: AuthIdentity,
    organizationId: string,
  ): Promise<OrgSummary>;
  getOrganizationTeam(
    req: IncomingMessage,
    identity: AuthIdentity,
    organizationSlugOrId?: string | null,
  ): Promise<OrgTeamSummary | null>;
  inviteOrganizationMember(
    req: IncomingMessage,
    identity: AuthIdentity,
    email: string,
    role: "member" | "admin" | "owner",
    organizationSlugOrId?: string | null,
  ): Promise<OrgInvitationSummary>;
  updateOrganizationMemberRole(
    req: IncomingMessage,
    identity: AuthIdentity,
    memberId: string,
    role: "member" | "admin" | "owner",
    organizationSlugOrId?: string | null,
  ): Promise<boolean>;
  removeOrganizationMember(
    req: IncomingMessage,
    identity: AuthIdentity,
    memberIdOrEmail: string,
    organizationSlugOrId?: string | null,
  ): Promise<boolean>;
  cancelOrganizationInvitation(
    req: IncomingMessage,
    identity: AuthIdentity,
    invitationId: string,
  ): Promise<boolean>;
  resendOrganizationInvitation(
    req: IncomingMessage,
    identity: AuthIdentity,
    invitationId: string,
    organizationSlugOrId?: string | null,
  ): Promise<OrgInvitationSummary>;
  acceptOrganizationInvitation(
    req: IncomingMessage,
    identity: AuthIdentity,
    invitationId: string,
  ): Promise<boolean>;
  listApiKeys(req: IncomingMessage, identity: AuthIdentity): Promise<ApiKeySummary[]>;
  createApiKey(
    identity: AuthIdentity,
    opts: { name: string; role?: string; expiresInDays?: number | null },
  ): Promise<{ key: string; record: ApiKeySummary }>;
  revokeApiKey(req: IncomingMessage, identity: AuthIdentity, keyId: string): Promise<boolean>;
  close(): Promise<void>;
}

export function createStudioAuth(cfg: AuthConfig = {}): StudioAuth {
  const localFirst = cfg.localFirst ?? true;
  const defaultOrgName = cfg.defaultOrgName?.trim() || "Vitryc Local";
  const secret =
    cfg.secret ??
    process.env.BETTER_AUTH_SECRET ??
    createHash("sha256")
      .update(`vitryc-local-secret:${cfg.authDbPath ?? ":memory:"}:${randomBytes(16).toString("hex")}`)
      .digest("hex");
  const baseURL = cfg.baseURL ?? process.env.BETTER_AUTH_URL ?? "http://127.0.0.1:8129";

  let sqliteDb: DatabaseSync | null = null;
  let pgPool: Pool | null = null;
  let database: DatabaseSync | Pool;

  if (cfg.databaseUrl) {
    pgPool = new Pool({ connectionString: cfg.databaseUrl });
    database = pgPool;
  } else {
    sqliteDb = new DatabaseSync(cfg.authDbPath ?? ":memory:");
    database = sqliteDb;
  }

  const trustedOrigins = [
    ...new Set(
      [
        baseURL,
        process.env.VITRYC_STUDIO_URL?.trim(),
        "https://studio.vitryc.app",
        "https://vitryc.app",
        "https://*.code.run",
        "http://127.0.0.1:*",
        "http://localhost:*",
      ].filter((x): x is string => Boolean(x)),
    ),
  ];

  const googleClientId = process.env.GOOGLE_CLIENT_ID?.trim() || "";
  const googleClientSecret = process.env.GOOGLE_CLIENT_SECRET?.trim() || "";
  const githubClientId = process.env.GITHUB_CLIENT_ID?.trim() || "";
  const githubClientSecret = process.env.GITHUB_CLIENT_SECRET?.trim() || "";
  const microsoftClientId = process.env.MICROSOFT_CLIENT_ID?.trim() || "";
  const microsoftClientSecret = process.env.MICROSOFT_CLIENT_SECRET?.trim() || "";
  const microsoftTenantId = process.env.MICROSOFT_TENANT_ID?.trim() || "common";

  const socialProvidersConfig: Record<string, Record<string, string>> = {};
  if (googleClientId && googleClientSecret) {
    socialProvidersConfig.google = {
      clientId: googleClientId,
      clientSecret: googleClientSecret,
    };
  }
  if (githubClientId && githubClientSecret) {
    socialProvidersConfig.github = {
      clientId: githubClientId,
      clientSecret: githubClientSecret,
    };
  }
  if (microsoftClientId && microsoftClientSecret) {
    socialProvidersConfig.microsoft = {
      clientId: microsoftClientId,
      clientSecret: microsoftClientSecret,
      tenantId: microsoftTenantId,
    };
  }
  const socialProviders = {
    google: Boolean(socialProvidersConfig.google),
    github: Boolean(socialProvidersConfig.github),
    microsoft: Boolean(socialProvidersConfig.microsoft),
  };

  const auth = betterAuth({
    database,
    baseURL,
    secret,
    emailAndPassword: {
      enabled: true,
      autoSignIn: true,
    },
    ...(Object.keys(socialProvidersConfig).length > 0
      ? { socialProviders: socialProvidersConfig }
      : {}),
    trustedOrigins,
    plugins: [
      organization({
        allowUserToCreateOrganization: true,
      }),
      apiKey({
        defaultPrefix: "vitryc_",
        enableMetadata: true,
        rateLimit: {
          enabled: false,
        },
      }),
    ],
  });

  const expectedLegacy = cfg.legacyToken ? `Bearer ${cfg.legacyToken}` : null;
  const localPassword = createHash("sha256")
    .update(`vitryc-local-owner:${secret}`)
    .digest("hex")
    .slice(0, 32);

  let localOwner: {
    userId: string;
    organizationId: string;
    organizationSlug: string;
  } | null = null;

  const ready = (async () => {
    const { runMigrations } = await getMigrations(auth.options);
    await runMigrations();
    if (localFirst) {
      await ensureLocalOwner();
    }
  })();

  async function signInLocalOwner(): Promise<{ userId: string; cookieHeaders: string[] }> {
    try {
      const signed = await auth.api.signInEmail({
        body: { email: LOCAL_EMAIL, password: localPassword },
        asResponse: true,
      });
      if (signed.ok) {
        const body = (await signed.json()) as { user: { id: string } };
        return { userId: body.user.id, cookieHeaders: signed.headers.getSetCookie() };
      }
    } catch {
      // Fall through to sign-up on first launch.
    }
    const created = await auth.api.signUpEmail({
      body: { email: LOCAL_EMAIL, password: localPassword, name: LOCAL_NAME },
      asResponse: true,
    });
    const body = (await created.json()) as { user: { id: string } };
    return { userId: body.user.id, cookieHeaders: created.headers.getSetCookie() };
  }

  async function ensureLocalOwner(): Promise<{
    userId: string;
    organizationId: string;
    organizationSlug: string;
    cookieHeaders: string[];
  }> {
    const { userId, cookieHeaders } = await signInLocalOwner();
    const cookieHeader = cookieHeaders.map((c) => c.split(";")[0]).join("; ");
    const headers = new Headers(cookieHeader ? { cookie: cookieHeader } : {});

    const existing = (await auth.api.listOrganizations({ headers })) as
      | Array<{ id: string; name: string; slug: string }>
      | undefined;
    let org = existing?.find((o) => o.slug === LOCAL_ORG_SLUG) ?? existing?.[0];
    if (!org) {
      org = (await auth.api.createOrganization({
        body: { name: defaultOrgName, slug: LOCAL_ORG_SLUG },
        headers,
      })) as { id: string; name: string; slug: string };
    }
    await auth.api.setActiveOrganization({
      body: { organizationId: org.id },
      headers,
    });
    localOwner = {
      userId,
      organizationId: org.id,
      organizationSlug: org.slug,
    };
    return { ...localOwner, cookieHeaders };
  }

  /** Resolve verified organization (id, slug, name) for a user or explicit orgId in Cloud/PG or SQLite mode. */
  async function lookupOrgRecord(
    userId: string | null,
    orgId: string | null,
  ): Promise<{ id: string; slug: string; name: string } | null> {
    try {
      if (pgPool) {
        if (orgId) {
          const r = await pgPool.query<{ id: string; slug: string; name: string }>(
            `SELECT id, slug, name FROM "organization" WHERE id = $1 LIMIT 1`,
            [orgId],
          );
          if (r.rows[0]) return r.rows[0];
        }
        if (userId) {
          const r = await pgPool.query<{ id: string; slug: string; name: string }>(
            `SELECT o.id, o.slug, o.name FROM "organization" o
             INNER JOIN "member" m ON m."organizationId" = o.id
             WHERE m."userId" = $1
             ORDER BY o."createdAt" ASC LIMIT 1`,
            [userId],
          );
          if (r.rows[0]) return r.rows[0];
        }
      } else if (sqliteDb) {
        if (orgId) {
          const row = sqliteDb
            .prepare(`SELECT id, slug, name FROM organization WHERE id = ? LIMIT 1`)
            .get(orgId) as { id?: string; slug?: string; name?: string } | undefined;
          if (row?.id && row?.slug) return { id: row.id, slug: row.slug, name: row.name || row.slug };
        }
        if (userId) {
          const row = sqliteDb
            .prepare(
              `SELECT o.id, o.slug, o.name FROM organization o
               INNER JOIN member m ON m.organizationId = o.id
               WHERE m.userId = ?
               ORDER BY o.createdAt ASC LIMIT 1`,
            )
            .get(userId) as { id?: string; slug?: string; name?: string } | undefined;
          if (row?.id && row?.slug) return { id: row.id, slug: row.slug, name: row.name || row.slug };
        }
      }
    } catch {
      // Ignore before migrations complete.
    }
    return null;
  }

  async function resolveRequest(req: IncomingMessage): Promise<AuthIdentity> {
    await ready;
    const headers = fromNodeHeaders(req.headers);

    // 1. Better Auth API Key (x-api-key or Authorization: Bearer vitryc_...)
    const authHeader = req.headers.authorization;
    const headerApiKey =
      (typeof req.headers["x-api-key"] === "string" ? req.headers["x-api-key"].trim() : "") ||
      (authHeader?.startsWith("Bearer vitryc_") ? authHeader.slice(7).trim() : "");

    if (headerApiKey) {
      const verification = (await auth.api.verifyApiKey({
        body: { key: headerApiKey },
      })) as {
        valid: boolean;
        key?: {
          id: string;
          userId?: string;
          referenceId?: string;
          name?: string | null;
          metadata?: Record<string, unknown> | null;
        } | null;
      };
      if (verification.valid && verification.key) {
        const meta = verification.key.metadata ?? {};
        const keyUserId = verification.key.userId ?? verification.key.referenceId ?? null;
        const metaOrgId =
          typeof meta.organizationId === "string"
            ? meta.organizationId
            : localOwner?.organizationId ?? null;
        const metaOrgSlug =
          typeof meta.organizationSlug === "string"
            ? meta.organizationSlug
            : localOwner?.organizationSlug ?? null;
        const resolvedOrg =
          metaOrgId && metaOrgSlug
            ? { id: metaOrgId, slug: metaOrgSlug }
            : await lookupOrgRecord(keyUserId, metaOrgId);
        const role = typeof meta.role === "string" ? meta.role : "owner";
        return {
          authenticated: true,
          mode: "api-key",
          userId: keyUserId,
          email: null,
          name: verification.key.name || "API Key",
          organizationId: resolvedOrg?.id ?? metaOrgId,
          organizationSlug: resolvedOrg?.slug ?? metaOrgSlug,
          role,
          apiKeyId: verification.key.id,
        };
      }
      return {
        authenticated: false,
        mode: "anonymous",
        userId: null,
        email: null,
        name: "Anonymous",
        organizationId: null,
        organizationSlug: null,
        role: "anonymous",
      };
    }

    // 2. Better Auth session cookie
    const session = (await auth.api.getSession({ headers })) as {
      user: { id: string; email: string; name: string };
      session: { activeOrganizationId?: string | null };
    } | null;
    if (session?.user) {
      const activeOrgId = session.session.activeOrganizationId ?? localOwner?.organizationId ?? null;
      const resolvedOrg = await lookupOrgRecord(session.user.id, activeOrgId);
      return {
        authenticated: true,
        mode: "session",
        userId: session.user.id,
        email: session.user.email,
        name: session.user.name,
        organizationId: resolvedOrg?.id ?? activeOrgId,
        organizationSlug: resolvedOrg?.slug ?? localOwner?.organizationSlug ?? null,
        role: "owner",
      };
    }

    // 3. Optional legacy static token (constant-time)
    if (expectedLegacy) {
      if (safeHeaderEquals(authHeader, expectedLegacy)) {
        return {
          authenticated: true,
          mode: "legacy-token",
          userId: localOwner?.userId ?? "legacy-owner",
          email: LOCAL_EMAIL,
          name: LOCAL_NAME,
          organizationId: localOwner?.organizationId ?? null,
          organizationSlug: localOwner?.organizationSlug ?? LOCAL_ORG_SLUG,
          role: "owner",
        };
      }
      // When a legacy static token is explicitly configured and localFirst is disabled, reject.
      if (!localFirst) {
        return {
          authenticated: false,
          mode: "anonymous",
          userId: null,
          email: null,
          name: "Anonymous",
          organizationId: null,
          organizationSlug: null,
          role: "anonymous",
        };
      }
    }

    // 4. Local-first zero-friction loopback default (only when no invalid credentials were supplied)
    if (localFirst && !authHeader && isLocalRequest(req)) {
      if (!localOwner) await ensureLocalOwner();
      return {
        authenticated: true,
        mode: "local-first",
        userId: localOwner?.userId ?? null,
        email: LOCAL_EMAIL,
        name: LOCAL_NAME,
        organizationId: localOwner?.organizationId ?? null,
        organizationSlug: localOwner?.organizationSlug ?? LOCAL_ORG_SLUG,
        role: "owner",
      };
    }

    return {
      authenticated: false,
      mode: "anonymous",
      userId: null,
      email: null,
      name: "Anonymous",
      organizationId: null,
      organizationSlug: null,
      role: "anonymous",
    };
  }

  async function headersForIdentity(
    req: IncomingMessage,
    identity: AuthIdentity,
  ): Promise<Headers> {
    if (identity.mode === "session") {
      return fromNodeHeaders(req.headers);
    }
    const { cookieHeaders } = await ensureLocalOwner();
    const cookieHeader = cookieHeaders.map((c) => c.split(";")[0]).join("; ");
    return new Headers(cookieHeader ? { cookie: cookieHeader } : {});
  }

  function toKeySummary(raw: Record<string, unknown>): ApiKeySummary {
    const meta = (raw.metadata && typeof raw.metadata === "object"
      ? raw.metadata
      : {}) as Record<string, unknown>;
    return {
      id: String(raw.id ?? ""),
      name: typeof raw.name === "string" ? raw.name : null,
      prefix: typeof raw.prefix === "string" ? raw.prefix : "vitryc_",
      start: typeof raw.start === "string" ? raw.start : null,
      enabled: raw.enabled !== false,
      createdAt:
        raw.createdAt instanceof Date
          ? raw.createdAt.toISOString()
          : String(raw.createdAt ?? new Date().toISOString()),
      expiresAt:
        raw.expiresAt instanceof Date
          ? raw.expiresAt.toISOString()
          : typeof raw.expiresAt === "string"
            ? raw.expiresAt
            : null,
      role: typeof meta.role === "string" ? meta.role : "owner",
      organizationId: typeof meta.organizationId === "string" ? meta.organizationId : null,
    };
  }

  return {
    localFirst,
    socialProviders,
    handler: toNodeHandler(auth),
    ready,
    async getLocalBootstrap() {
      await ready;
      return ensureLocalOwner();
    },
    resolveRequest,
    async listOrganizations(req, identity) {
      await ready;
      const headers = await headersForIdentity(req, identity);
      const list = (await auth.api.listOrganizations({ headers })) as
        | Array<{ id: string; name: string; slug: string }>
        | undefined;
      return (list ?? []).map((o) => ({
        id: o.id,
        name: o.name,
        slug: o.slug,
        role: identity.role,
      }));
    },
    async createOrganization(req, identity, name, slug) {
      await ready;
      const headers = await headersForIdentity(req, identity);
      const cleanName = name.trim();
      if (!cleanName) throw new Error("Organization name is required");
      const created = (await auth.api.createOrganization({
        body: { name: cleanName, slug: slug?.trim() ? slugify(slug) : slugify(cleanName) },
        headers,
      })) as { id: string; name: string; slug: string };
      return { id: created.id, name: created.name, slug: created.slug, role: "owner" };
    },
    async setActiveOrganization(req, identity, organizationId) {
      await ready;
      const headers = await headersForIdentity(req, identity);
      const updated = (await auth.api.setActiveOrganization({
        body: { organizationId },
        headers,
      })) as { id: string; name: string; slug: string };
      if (localOwner && identity.userId === localOwner.userId) {
        localOwner = {
          userId: localOwner.userId,
          organizationId: updated.id,
          organizationSlug: updated.slug,
        };
      }
      return { id: updated.id, name: updated.name, slug: updated.slug, role: identity.role };
    },
    async getOrganizationTeam(req, identity, organizationSlugOrId) {
      await ready;
      const headers = await headersForIdentity(req, identity);
      const list = (await auth.api.listOrganizations({ headers })) as
        | Array<{ id: string; name: string; slug: string }>
        | undefined;
      const orgs = list ?? [];
      const matched = organizationSlugOrId
        ? orgs.find((o) => o.id === organizationSlugOrId || o.slug === organizationSlugOrId)
        : undefined;
      const orgId =
        matched?.id ??
        identity.organizationId ??
        orgs[0]?.id ??
        localOwner?.organizationId ??
        undefined;
      if (!orgId) return null;
      if (!identity.organizationId || (matched && matched.id !== identity.organizationId)) {
        await auth.api.setActiveOrganization({ body: { organizationId: orgId }, headers }).catch(() => {});
      }
      const full = (await auth.api.getFullOrganization({
        query: { organizationId: orgId },
        headers,
      })) as {
        id?: string;
        name?: string;
        slug?: string;
        members?: Array<Record<string, unknown>>;
        invitations?: Array<Record<string, unknown>>;
      } | null;
      if (!full?.id) return null;
      const origin = (process.env.VITRYC_STUDIO_URL?.trim() || baseURL).replace(/\/+$/, "");
      const orgSlug = full.slug || matched?.slug || "default";
      const members: OrgMemberSummary[] = (full.members ?? []).map((m) => {
        const u = (m.user ?? {}) as Record<string, unknown>;
        return {
          id: String(m.id ?? ""),
          userId: String(m.userId ?? u.id ?? ""),
          name: String(u.name ?? u.email ?? "Member"),
          email: String(u.email ?? ""),
          role: String(m.role ?? "member"),
          createdAt:
            m.createdAt instanceof Date
              ? m.createdAt.toISOString()
              : String(m.createdAt ?? new Date().toISOString()),
        };
      });
      const currentMember = members.find(
        (m) =>
          (identity.userId && m.userId === identity.userId) ||
          (identity.email && m.email.toLowerCase() === identity.email.toLowerCase()),
      );
      const currentUserRole = currentMember?.role ?? (identity.mode === "local-first" ? "owner" : "member");
      const canManageTeam = currentUserRole === "owner" || currentUserRole === "admin";
      const invitations: OrgInvitationSummary[] = (full.invitations ?? [])
        .filter((inv) => String(inv.status ?? "pending") === "pending")
        .map((inv) => {
          const id = String(inv.id ?? "");
          return {
            id,
            email: String(inv.email ?? ""),
            role: String(inv.role ?? "member"),
            status: String(inv.status ?? "pending"),
            expiresAt:
              inv.expiresAt instanceof Date
                ? inv.expiresAt.toISOString()
                : String(inv.expiresAt ?? ""),
            inviteUrl: `${origin}/#/${encodeURIComponent(orgSlug)}/connect?tab=access&invite=${encodeURIComponent(id)}`,
          };
        });
      return {
        organizationId: full.id,
        organizationName: full.name ?? "Workspace",
        organizationSlug: orgSlug,
        currentUserId: identity.userId ?? currentMember?.userId ?? null,
        currentUserRole,
        canManageTeam,
        members,
        invitations,
      };
    },
    async inviteOrganizationMember(req, identity, email, role, organizationSlugOrId) {
      await ready;
      const cleanEmail = email.trim().toLowerCase();
      if (!cleanEmail || !cleanEmail.includes("@")) {
        throw new Error("Enter a valid teammate email address.");
      }
      const team = await this.getOrganizationTeam(req, identity, organizationSlugOrId);
      if (!team) {
        throw new Error("No active organization found for your account.");
      }
      if (!team.canManageTeam) {
        throw new Error("Only organization Owners and Admins can invite new members.");
      }
      if (role === "owner" && team.currentUserRole !== "owner") {
        throw new Error("Only an Owner can invite another Owner.");
      }
      if (team.members.some((m) => m.email.toLowerCase() === cleanEmail)) {
        throw new Error(`${cleanEmail} is already a member of ${team.organizationName}.`);
      }
      const headers = await headersForIdentity(req, identity);
      const created = (await auth.api.createInvitation({
        body: {
          email: cleanEmail,
          role,
          organizationId: team.organizationId,
        },
        headers,
      })) as Record<string, unknown>;
      const id = String(created.id ?? "");
      const origin = (process.env.VITRYC_STUDIO_URL?.trim() || baseURL).replace(/\/+$/, "");
      const inviteUrl = `${origin}/#/${encodeURIComponent(team.organizationSlug)}/connect?tab=access&invite=${encodeURIComponent(id)}`;
      const delivery = await sendVitrycInviteEmail({
        to: cleanEmail,
        organizationName: team.organizationName,
        inviterName: identity.name || identity.email || "A teammate",
        inviterEmail: identity.email,
        role: String(created.role ?? role),
        inviteUrl,
      });
      return {
        id,
        email: String(created.email ?? cleanEmail),
        role: String(created.role ?? role),
        status: String(created.status ?? "pending"),
        expiresAt:
          created.expiresAt instanceof Date
            ? created.expiresAt.toISOString()
            : String(created.expiresAt ?? ""),
        inviteUrl,
        emailSent: delivery.sent,
      };
    },
    async updateOrganizationMemberRole(req, identity, memberId, role, organizationSlugOrId) {
      await ready;
      const team = await this.getOrganizationTeam(req, identity, organizationSlugOrId);
      if (!team) throw new Error("No active organization found.");
      if (!team.canManageTeam) {
        throw new Error("Only organization Owners and Admins can change roles.");
      }
      const target = team.members.find((m) => m.id === memberId);
      if (!target) throw new Error("Member not found in this organization.");
      if ((target.role === "owner" || role === "owner") && team.currentUserRole !== "owner") {
        throw new Error("Only an Owner can assign or modify Owner roles.");
      }
      if (target.role === "owner" && role !== "owner") {
        const ownerCount = team.members.filter((m) => m.role === "owner").length;
        if (ownerCount <= 1) {
          throw new Error(
            "At least one Owner must remain in the organization. Promote another member to Owner first.",
          );
        }
      }
      const headers = await headersForIdentity(req, identity);
      await auth.api.updateMemberRole({
        body: {
          memberId,
          role,
          organizationId: team.organizationId,
        },
        headers,
      });
      return true;
    },
    async removeOrganizationMember(req, identity, memberIdOrEmail, organizationSlugOrId) {
      await ready;
      const team = await this.getOrganizationTeam(req, identity, organizationSlugOrId);
      if (!team) throw new Error("No active organization found.");
      if (!team.canManageTeam) {
        throw new Error("Only organization Owners and Admins can remove members.");
      }
      const target = team.members.find(
        (m) => m.id === memberIdOrEmail || m.email.toLowerCase() === memberIdOrEmail.toLowerCase(),
      );
      if (target?.role === "owner") {
        if (team.currentUserRole !== "owner") {
          throw new Error("Only an Owner can remove another Owner.");
        }
        const ownerCount = team.members.filter((m) => m.role === "owner").length;
        if (ownerCount <= 1) {
          throw new Error("Cannot remove the last Owner from the organization.");
        }
      }
      const headers = await headersForIdentity(req, identity);
      await auth.api.removeMember({
        body: {
          memberIdOrEmail,
          organizationId: team.organizationId,
        },
        headers,
      });
      return true;
    },
    async cancelOrganizationInvitation(req, identity, invitationId) {
      await ready;
      const headers = await headersForIdentity(req, identity);
      await auth.api.cancelInvitation({
        body: { invitationId },
        headers,
      });
      return true;
    },
    async resendOrganizationInvitation(req, identity, invitationId, organizationSlugOrId) {
      await ready;
      const team = await this.getOrganizationTeam(req, identity, organizationSlugOrId);
      if (!team) throw new Error("No active organization found.");
      if (!team.canManageTeam) {
        throw new Error("Only organization Owners and Admins can resend invitations.");
      }
      const prev = team.invitations.find((inv) => inv.id === invitationId);
      if (!prev) throw new Error("Pending invitation not found.");
      const headers = await headersForIdentity(req, identity);
      await auth.api.cancelInvitation({ body: { invitationId }, headers }).catch(() => {});
      const role =
        prev.role === "owner" || prev.role === "admin" || prev.role === "member"
          ? prev.role
          : "member";
      return this.inviteOrganizationMember(req, identity, prev.email, role, team.organizationId);
    },
    async acceptOrganizationInvitation(req, identity, invitationId) {
      await ready;
      const headers = await headersForIdentity(req, identity);
      await auth.api.acceptInvitation({
        body: { invitationId },
        headers,
      });
      return true;
    },
    async listApiKeys(req, identity) {
      await ready;
      const userId = identity.userId ?? localOwner?.userId;
      if (!userId) return [];
      const headers = await headersForIdentity(req, identity);
      const res = (await auth.api.listApiKeys({
        query: {},
        headers,
      })) as { apiKeys?: Array<Record<string, unknown>> } | Array<Record<string, unknown>>;
      const items = Array.isArray(res) ? res : (res?.apiKeys ?? []);
      return items.map(toKeySummary);
    },
    async createApiKey(identity, opts) {
      await ready;
      const userId = identity.userId ?? localOwner?.userId;
      if (!userId) throw new Error("Authenticated user required to create an API key");
      const name = opts.name.trim();
      if (!name) throw new Error("API key name is required");
      const expiresIn =
        opts.expiresInDays && opts.expiresInDays > 0 ? Math.floor(opts.expiresInDays * 86400) : undefined;
      const created = (await auth.api.createApiKey({
        body: {
          name,
          userId,
          prefix: "vitryc_",
          ...(expiresIn ? { expiresIn } : {}),
          metadata: {
            organizationId: identity.organizationId ?? localOwner?.organizationId ?? null,
            organizationSlug: identity.organizationSlug ?? localOwner?.organizationSlug ?? null,
            role: opts.role ?? "owner",
          },
        },
      })) as Record<string, unknown> & { key: string };
      return { key: created.key, record: toKeySummary(created) };
    },
    async revokeApiKey(req, identity, keyId) {
      await ready;
      const headers = await headersForIdentity(req, identity);
      await auth.api.deleteApiKey({
        body: { keyId },
        headers,
      });
      return true;
    },
    async close() {
      if (sqliteDb) sqliteDb.close();
      if (pgPool) await pgPool.end();
    },
  };
}
