/**
 * GraphQL domain module: Viewer, Better Auth Organizations, Team RBAC, API Keys,
 * Multi-Project Control Plane, Billing, and Postgres 17 / Electric Sync Status.
 */
import { GraphQLError } from "graphql";
import type {
  ApiKeySummary,
  OrgInvitationSummary,
  OrgMemberSummary,
  OrgSummary,
  OrgTeamSummary,
} from "../auth.ts";
import type { BillingPlan, OrgBillingState, PlanId } from "../billing.ts";
import type { StudioProjectRecord } from "../projects.ts";
import { builder, callOrgEngine, resolveOrgScope } from "./builder.ts";

const ElectricStatusType = builder
  .objectRef<{ enabled: boolean; origin: string | null; tables: string[] }>("ElectricStatus")
  .implement({
    description: "Live status of the Electric SQL Postgres 17 sync connection (https://electric.ax/).",
    fields: (t) => ({
      enabled: t.exposeBoolean("enabled"),
      origin: t.exposeString("origin", { nullable: true }),
      tables: t.exposeStringList("tables"),
    }),
  });

const DatabaseStatusType = builder
  .objectRef<{
    backend: string;
    targetRedacted: string;
    schemaVersion: number;
    runCount: number;
    electricEnabled: boolean;
    electricOrigin: string | null;
    syncedTables: string[];
    authBackend: string;
    preferred: boolean;
  }>("DatabaseStatus")
  .implement({
    description: "Active Vitryc database backend (Postgres 17 + Electric Sync preferred, or lightweight fallback).",
    fields: (t) => ({
      backend: t.exposeString("backend"),
      targetRedacted: t.exposeString("targetRedacted"),
      schemaVersion: t.exposeInt("schemaVersion"),
      runCount: t.exposeInt("runCount"),
      electricEnabled: t.exposeBoolean("electricEnabled"),
      electricOrigin: t.exposeString("electricOrigin", { nullable: true }),
      syncedTables: t.exposeStringList("syncedTables"),
      authBackend: t.exposeString("authBackend"),
      preferred: t.exposeBoolean("preferred"),
    }),
  });

const DatabaseProbeResultType = builder
  .objectRef<{
    ok: boolean;
    backend: string;
    targetRedacted: string;
    database: string;
    serverVersion: string;
    walLevel: string;
    electricReady: boolean;
    latencyMs: number;
  }>("DatabaseProbeResult")
  .implement({
    description: "Read-only connection check against any standalone or managed PostgreSQL URL.",
    fields: (t) => ({
      ok: t.exposeBoolean("ok"),
      backend: t.exposeString("backend"),
      targetRedacted: t.exposeString("targetRedacted"),
      database: t.exposeString("database"),
      serverVersion: t.exposeString("serverVersion"),
      walLevel: t.exposeString("walLevel"),
      electricReady: t.exposeBoolean("electricReady"),
      latencyMs: t.exposeFloat("latencyMs"),
    }),
  });

const BillingPlanType = builder.objectRef<BillingPlan>("BillingPlan").implement({
  description: "Vitryc subscription plan tier.",
  fields: (t) => ({
    id: t.exposeID("id"),
    name: t.exposeString("name"),
    priceMonthlyUsd: t.exposeInt("priceMonthlyUsd"),
    trialDays: t.exposeInt("trialDays"),
    monthlyRunLimit: t.exposeInt("monthlyRunLimit"),
    retentionDays: t.exposeInt("retentionDays"),
    features: t.exposeStringList("features"),
  }),
});

const OrgBillingStateType = builder.objectRef<OrgBillingState>("OrgBillingState").implement({
  description: "Active billing plan and Stripe status for the current organization.",
  fields: (t) => ({
    organizationId: t.exposeID("organizationId"),
    planId: t.exposeString("planId"),
    status: t.exposeString("status"),
    stripeConfigured: t.exposeBoolean("stripeConfigured"),
    updatedAt: t.exposeString("updatedAt"),
  }),
});

const CheckoutSessionType = builder
  .objectRef<{ url: string; sessionId: string }>("CheckoutSession")
  .implement({
    description: "Stripe Checkout URL for upgrading an organization plan.",
    fields: (t) => ({
      url: t.exposeString("url"),
      sessionId: t.exposeString("sessionId"),
    }),
  });

const OrganizationType = builder.objectRef<OrgSummary>("Organization").implement({
  description: "Better Auth organization workspace.",
  fields: (t) => ({
    id: t.exposeID("id"),
    name: t.exposeString("name"),
    slug: t.exposeString("slug"),
    role: t.exposeString("role"),
  }),
});

const OrgMemberType = builder.objectRef<OrgMemberSummary>("OrganizationMember").implement({
  description: "Active Better Auth organization member.",
  fields: (t) => ({
    id: t.exposeID("id"),
    userId: t.exposeID("userId"),
    name: t.exposeString("name"),
    email: t.exposeString("email"),
    role: t.exposeString("role"),
    createdAt: t.exposeString("createdAt"),
  }),
});

const OrgInvitationType = builder
  .objectRef<OrgInvitationSummary>("OrganizationInvitation")
  .implement({
    description: "Pending Better Auth organization invitation with shareable accept link.",
    fields: (t) => ({
      id: t.exposeID("id"),
      email: t.exposeString("email"),
      role: t.exposeString("role"),
      status: t.exposeString("status"),
      expiresAt: t.exposeString("expiresAt"),
      inviteUrl: t.exposeString("inviteUrl"),
      emailSent: t.boolean({ resolve: (inv) => Boolean(inv.emailSent) }),
    }),
  });

const OrgTeamType = builder.objectRef<OrgTeamSummary>("OrganizationTeam").implement({
  description: "Members, current actor permissions, and pending invitations for the active Better Auth organization.",
  fields: (t) => ({
    organizationId: t.exposeID("organizationId"),
    organizationName: t.exposeString("organizationName"),
    organizationSlug: t.exposeString("organizationSlug"),
    currentUserId: t.exposeID("currentUserId", { nullable: true }),
    currentUserRole: t.exposeString("currentUserRole"),
    canManageTeam: t.exposeBoolean("canManageTeam"),
    members: t.field({ type: [OrgMemberType], resolve: (o) => o.members }),
    invitations: t.field({ type: [OrgInvitationType], resolve: (o) => o.invitations }),
  }),
});

const ApiKeyRecordType = builder.objectRef<ApiKeySummary>("ApiKeyRecord").implement({
  description: "Scoped vitryc_ API key issued via the Better Auth apiKey plugin (secret never stored in plaintext).",
  fields: (t) => ({
    id: t.exposeID("id"),
    name: t.exposeString("name", { nullable: true }),
    prefix: t.exposeString("prefix", { nullable: true }),
    start: t.exposeString("start", { nullable: true }),
    enabled: t.exposeBoolean("enabled"),
    createdAt: t.exposeString("createdAt"),
    expiresAt: t.exposeString("expiresAt", { nullable: true }),
    role: t.exposeString("role"),
    organizationId: t.exposeID("organizationId", { nullable: true }),
  }),
});

const CreatedApiKeyType = builder
  .objectRef<{ key: string; record: ApiKeySummary }>("CreatedApiKey")
  .implement({
    description: "Newly generated Better Auth API key (the full key is returned once).",
    fields: (t) => ({
      key: t.exposeString("key"),
      record: t.field({ type: ApiKeyRecordType, resolve: (r) => r.record }),
    }),
  });

const ViewerType = builder
  .objectRef<{
    authenticated: boolean;
    mode: string;
    localFirst: boolean;
    userId: string | null;
    email: string | null;
    name: string;
    role: string;
    activeOrganizationId: string | null;
    activeOrganizationSlug: string | null;
    organizations: OrgSummary[];
  }>("Viewer")
  .implement({
    description: "Active authenticated viewer, Better Auth organizations, and local-first mode status.",
    fields: (t) => ({
      authenticated: t.exposeBoolean("authenticated"),
      mode: t.exposeString("mode"),
      localFirst: t.exposeBoolean("localFirst"),
      userId: t.exposeID("userId", { nullable: true }),
      email: t.exposeString("email", { nullable: true }),
      name: t.exposeString("name"),
      role: t.exposeString("role"),
      activeOrganizationId: t.exposeID("activeOrganizationId", { nullable: true }),
      activeOrganizationSlug: t.exposeString("activeOrganizationSlug", { nullable: true }),
      organizations: t.field({ type: [OrganizationType], resolve: (v) => v.organizations }),
    }),
  });

const StudioProjectType = builder.objectRef<StudioProjectRecord>("StudioProject").implement({
  description: "A project workspace scoped under a Better Auth organization control plane.",
  fields: (t) => ({
    id: t.exposeID("id"),
    organizationId: t.exposeString("organizationId"),
    organizationName: t.exposeString("organizationName"),
    slug: t.exposeString("slug"),
    name: t.exposeString("name"),
    description: t.exposeString("description"),
    createdBy: t.exposeString("createdBy"),
    createdAt: t.exposeString("createdAt"),
  }),
});

builder.queryFields((t) => ({
  viewer: t.field({
    type: ViewerType,
    description: "Active Better Auth viewer, organizations, and local-first mode status.",
    resolve: async (_root, _args, ctx) => {
      const organizations = await ctx.auth.listOrganizations(ctx.req, ctx.identity);
      return {
        authenticated: ctx.identity.authenticated,
        mode: ctx.identity.mode,
        localFirst: ctx.auth.localFirst,
        userId: ctx.identity.userId,
        email: ctx.identity.email,
        name: ctx.identity.name,
        role: ctx.identity.role,
        activeOrganizationId: ctx.identity.organizationId,
        activeOrganizationSlug: ctx.identity.organizationSlug,
        organizations,
      };
    },
  }),
  apiKeys: t.field({
    type: [ApiKeyRecordType],
    description: "Active Better Auth API keys for this viewer/organization.",
    resolve: (_root, _args, ctx) => ctx.auth.listApiKeys(ctx.req, ctx.identity),
  }),
  organizationTeam: t.field({
    type: OrgTeamType,
    nullable: true,
    description: "Active Better Auth organization members, role capabilities, and pending invitations.",
    args: { organization: t.arg.string({ required: false }) },
    resolve: (_root, args, ctx) =>
      ctx.auth.getOrganizationTeam(ctx.req, ctx.identity, args.organization),
  }),
  orgProjects: t.field({
    type: [StudioProjectType],
    description: "Projects managed under the active organization control plane.",
    resolve: async (_root, _args, ctx) => {
      const orgs = await ctx.auth.listOrganizations(ctx.req, ctx.identity);
      const ids = orgs.map((o) => o.id);
      if (ctx.identity.organizationId && !ids.includes(ctx.identity.organizationId)) {
        ids.push(ctx.identity.organizationId);
      }
      return ctx.projects.listForOrganizations(ids);
    },
  }),
  billingPlans: t.field({
    type: [BillingPlanType],
    description: "Available Vitryc pricing tiers (Free Local, Team Cloud, Enterprise VPC).",
    resolve: (_root, _args, ctx) => ctx.billing.listPlans(),
  }),
  billingStatus: t.field({
    type: OrgBillingStateType,
    description: "Active plan & Stripe status for the current organization.",
    resolve: (_root, _args, ctx) =>
      ctx.billing.getOrgBilling(ctx.identity.organizationId ?? ctx.project),
  }),
  electricStatus: t.field({
    type: ElectricStatusType,
    description: "Live status of Electric Postgres Sync.",
    resolve: (_root, _args, ctx) => ({
      enabled: Boolean(ctx.electricOrigin),
      origin: ctx.electricOrigin,
      tables: ["vitryc_sync.runs", "vitryc_sync.spans", "studio_sync.revisions"],
    }),
  }),
  databaseStatus: t.field({
    type: DatabaseStatusType,
    description: "Active storage backend, redacted connection target, Electric sync status, and run count.",
    resolve: async (_root, _args, ctx) => {
      const status = await callOrgEngine<{
        backend: string;
        targetRedacted: string;
        schemaVersion: number;
        runCount: number;
      }>(ctx, "db_status");
      const isPg = status.backend === "postgres";
      return {
        backend: status.backend,
        targetRedacted: status.targetRedacted,
        schemaVersion: status.schemaVersion,
        runCount: status.runCount,
        electricEnabled: Boolean(ctx.electricOrigin) && isPg,
        electricOrigin: ctx.electricOrigin,
        syncedTables: isPg
          ? ["vitryc_sync.runs", "vitryc_sync.spans", "studio_sync.revisions"]
          : [],
        authBackend: isPg ? "postgres" : "sqlite",
        preferred: isPg,
      };
    },
  }),
}));

builder.mutationFields((t) => ({
  createOrganization: t.field({
    type: OrganizationType,
    description: "Create a new Better Auth organization workspace.",
    args: {
      name: t.arg.string({ required: true }),
      slug: t.arg.string({ required: false }),
    },
    resolve: (_root, args, ctx) =>
      ctx.auth.createOrganization(ctx.req, ctx.identity, args.name, args.slug ?? undefined),
  }),
  setActiveOrganization: t.field({
    type: OrganizationType,
    description: "Switch the active Better Auth organization for this session.",
    args: { organizationId: t.arg.id({ required: true }) },
    resolve: (_root, args, ctx) =>
      ctx.auth.setActiveOrganization(ctx.req, ctx.identity, String(args.organizationId)),
  }),
  inviteOrganizationMember: t.field({
    type: OrgInvitationType,
    description: "Invite a teammate to the active organization by email.",
    args: {
      email: t.arg.string({ required: true }),
      role: t.arg.string({ required: false }),
      organization: t.arg.string({ required: false }),
    },
    resolve: (_root, args, ctx) => {
      const role =
        args.role === "owner" || args.role === "admin" || args.role === "member"
          ? args.role
          : "member";
      return ctx.auth.inviteOrganizationMember(
        ctx.req,
        ctx.identity,
        args.email,
        role,
        args.organization,
      );
    },
  }),
  updateOrganizationMemberRole: t.field({
    type: "Boolean",
    description: "Update an active organization member's role.",
    args: {
      memberId: t.arg.id({ required: true }),
      role: t.arg.string({ required: true }),
      organization: t.arg.string({ required: false }),
    },
    resolve: (_root, args, ctx) => {
      if (args.role !== "owner" && args.role !== "admin" && args.role !== "member") {
        throw new Error("Role must be owner, admin, or member");
      }
      return ctx.auth.updateOrganizationMemberRole(
        ctx.req,
        ctx.identity,
        String(args.memberId),
        args.role,
        args.organization,
      );
    },
  }),
  removeOrganizationMember: t.field({
    type: "Boolean",
    description: "Remove a member from the active organization.",
    args: {
      memberIdOrEmail: t.arg.string({ required: true }),
      organization: t.arg.string({ required: false }),
    },
    resolve: (_root, args, ctx) =>
      ctx.auth.removeOrganizationMember(
        ctx.req,
        ctx.identity,
        args.memberIdOrEmail,
        args.organization,
      ),
  }),
  cancelOrganizationInvitation: t.field({
    type: "Boolean",
    description: "Revoke a pending organization invitation.",
    args: { invitationId: t.arg.id({ required: true }) },
    resolve: (_root, args, ctx) =>
      ctx.auth.cancelOrganizationInvitation(ctx.req, ctx.identity, String(args.invitationId)),
  }),
  resendOrganizationInvitation: t.field({
    type: OrgInvitationType,
    description: "Revoke and re-issue a pending invitation with a fresh expiry and shareable link.",
    args: {
      invitationId: t.arg.id({ required: true }),
      organization: t.arg.string({ required: false }),
    },
    resolve: (_root, args, ctx) =>
      ctx.auth.resendOrganizationInvitation(
        ctx.req,
        ctx.identity,
        String(args.invitationId),
        args.organization,
      ),
  }),
  acceptOrganizationInvitation: t.field({
    type: "Boolean",
    description: "Accept a pending organization invitation.",
    args: { invitationId: t.arg.id({ required: true }) },
    resolve: (_root, args, ctx) =>
      ctx.auth.acceptOrganizationInvitation(ctx.req, ctx.identity, String(args.invitationId)),
  }),
  createApiKey: t.field({
    type: CreatedApiKeyType,
    description: "Generate a new scoped vitryc_ API key via Better Auth apiKey plugin.",
    args: {
      name: t.arg.string({ required: true }),
      role: t.arg.string({ required: false }),
      expiresInDays: t.arg.int({ required: false }),
    },
    resolve: (_root, args, ctx) =>
      ctx.auth.createApiKey(ctx.identity, {
        name: args.name,
        role: args.role ?? "owner",
        expiresInDays: args.expiresInDays ?? null,
      }),
  }),
  revokeApiKey: t.field({
    type: "Boolean",
    description: "Revoke a Better Auth API key immediately.",
    args: { keyId: t.arg.id({ required: true }) },
    resolve: (_root, args, ctx) => ctx.auth.revokeApiKey(ctx.req, ctx.identity, String(args.keyId)),
  }),
  createProject: t.field({
    type: StudioProjectType,
    description: "Create a new isolated project under the active Better Auth organization control plane.",
    args: {
      name: t.arg.string({ required: true }),
      slug: t.arg.string({ required: false }),
      description: t.arg.string({ required: false }),
    },
    resolve: async (_root, args, ctx) => {
      const orgs = await ctx.auth.listOrganizations(ctx.req, ctx.identity);
      const activeOrg =
        orgs.find((o) => o.id === ctx.identity.organizationId) ??
        orgs.find((o) => o.slug === ctx.identity.organizationSlug) ??
        orgs[0];
      const orgId = activeOrg?.id ?? resolveOrgScope(ctx);
      const orgName = activeOrg?.name ?? "Vitryc Cloud";
      try {
        const rec = await ctx.projects.createProject({
          organizationId: orgId,
          organizationName: orgName,
          name: args.name,
          slug: args.slug ?? null,
          description: args.description ?? null,
          createdBy: ctx.identity.email || ctx.identity.name || "owner",
        });
        ctx.events.publish(ctx.project, "project.created");
        return rec;
      } catch (err) {
        throw new GraphQLError(err instanceof Error ? err.message : "Could not create project");
      }
    },
  }),
  deleteProject: t.field({
    type: "Boolean",
    description: "Remove a custom project from the active organization.",
    args: { projectIdOrSlug: t.arg.string({ required: true }) },
    resolve: async (_root, args, ctx) => {
      const orgId = ctx.identity.organizationId ?? resolveOrgScope(ctx);
      return ctx.projects.deleteProject(orgId, args.projectIdOrSlug);
    },
  }),
  createCheckoutSession: t.field({
    type: CheckoutSessionType,
    description: "Create a Stripe Checkout session to upgrade the active organization.",
    args: {
      planId: t.arg.string({ required: true }),
      successUrl: t.arg.string({ required: true }),
      cancelUrl: t.arg.string({ required: true }),
    },
    resolve: (_root, args, ctx) => {
      if (args.planId !== "team" && args.planId !== "enterprise") {
        throw new Error("planId must be 'team' or 'enterprise'");
      }
      return ctx.billing.createCheckoutSession({
        organizationId: resolveOrgScope(ctx),
        organizationSlug: ctx.identity.organizationSlug,
        email: ctx.identity.email,
        planId: args.planId as PlanId,
        successUrl: args.successUrl,
        cancelUrl: args.cancelUrl,
      });
    },
  }),
  createBillingPortalUrl: t.field({
    type: "String",
    description: "Create a Stripe Customer Portal URL to manage subscriptions and invoices.",
    args: { returnUrl: t.arg.string({ required: true }) },
    resolve: async (_root, args, ctx) => {
      const res = await ctx.billing.createBillingPortalSession({
        organizationId: resolveOrgScope(ctx),
        returnUrl: args.returnUrl,
      });
      return res.url;
    },
  }),
  testDatabaseConnection: t.field({
    type: DatabaseProbeResultType,
    description: "Run a read-only SELECT 1 & WAL-level check against a PostgreSQL connection URL (never saved).",
    args: { dsn: t.arg.string({ required: true }) },
    resolve: (_root, args, ctx) =>
      ctx.worker.call<{
        ok: boolean;
        backend: string;
        targetRedacted: string;
        database: string;
        serverVersion: string;
        walLevel: string;
        electricReady: boolean;
        latencyMs: number;
      }>({ op: "test_db", dsn: args.dsn }),
  }),
}));
