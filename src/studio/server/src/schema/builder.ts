/**
 * Shared Pothos SchemaBuilder, StudioContext, and DRY resolver helpers.
 *
 * Every domain module (`runs.ts`, `org.ts`, `alerts.ts`, `ci_neural.ts`)
 * registers its own types and fields against this single builder.
 */
import type { IncomingMessage } from "node:http";
import SchemaBuilder from "@pothos/core";
import { GraphQLError } from "graphql";
import type { AlertStore } from "../alerts.ts";
import type { AuthIdentity, StudioAuth } from "../auth.ts";
import type { StudioBilling } from "../billing.ts";
import type { CloudCaseStore } from "../cases.ts";
import type { ProjectEventBus } from "../events.ts";
import type { GitHubAppClient } from "../github_app.ts";
import type { StudioProjectStore } from "../projects.ts";
import type { PythonEngineWorker } from "../worker.ts";

export interface StudioContext {
  project: string;
  db: string;
  electricOrigin: string | null;
  worker: PythonEngineWorker;
  events: ProjectEventBus;
  auth: StudioAuth;
  billing: StudioBilling;
  cases: CloudCaseStore;
  projects: StudioProjectStore;
  alerts: AlertStore;
  githubApp: GitHubAppClient;
  identity: AuthIdentity;
  req: IncomingMessage;
}

export const builder = new SchemaBuilder<{
  Context: StudioContext;
  DefaultFieldNullability: false;
}>({
  defaultFieldNullability: false,
});

builder.queryType({
  description: "Project-scoped read operations backed by the local Vitryc engine.",
});

builder.mutationType({
  description: "Project-scoped write operations (writes fail-closed unless explicitly opted in).",
});

builder.subscriptionType({
  description: "Event-driven GraphQL subscriptions streamed over Server-Sent Events (zero polling).",
});

export function resolveOrgScope(ctx: StudioContext): string {
  if (ctx.auth.localFirst || ctx.identity.mode === "legacy-token") {
    return "default";
  }
  return ctx.identity.organizationId ?? ctx.project;
}

/**
 * Verified read aliases for the SAME authenticated organization (e.g., runs
 * recorded under the org slug before activeOrganizationId auto-activation).
 * Never derived from untrusted URL input.
 */
export function resolveOrgAliases(ctx: StudioContext): string[] {
  if (ctx.auth.localFirst || ctx.identity.mode === "legacy-token") {
    return [];
  }
  const primary = resolveOrgScope(ctx);
  const slug = ctx.identity.organizationSlug?.trim();
  return slug && slug !== primary ? [slug] : [];
}

export function requireMaintainer(ctx: StudioContext, action: string): void {
  if (ctx.identity.role !== "owner" && ctx.identity.role !== "reviewer") {
    throw new GraphQLError(`Only project owners or reviewers can ${action}.`);
  }
}

export async function callEngine<T>(
  ctx: StudioContext,
  payload: Record<string, unknown>,
): Promise<T> {
  try {
    return await ctx.worker.call<T>(payload);
  } catch (err) {
    const msg = err instanceof Error ? err.message : "Vitryc engine error";
    throw new GraphQLError(msg, {
      extensions: {
        code: msg.startsWith("Unknown run:") ? "NOT_FOUND" : "ENGINE_ERROR",
      },
    });
  }
}

/** DRY helper for org-scoped Python engine RPC calls. */
export function callOrgEngine<T>(
  ctx: StudioContext,
  op: string,
  extra: Record<string, unknown> = {},
): Promise<T> {
  return callEngine<T>(ctx, {
    op,
    db: ctx.db,
    organizationId: resolveOrgScope(ctx),
    aliasOrganizationIds: resolveOrgAliases(ctx),
    ...extra,
  });
}
