/**
 * GraphQL domain module: GitHub App CI Check Reporting, Open-Weight Neural Lab
 * Probes (Hugging Face / vLLM), and SSE Project Event Subscriptions.
 */
import { GraphQLError } from "graphql";
import { getStudioOrigin } from "../config.ts";
import type { ProjectEvent } from "../events.ts";
import type { CiRecordReport, GitHubAppStatus } from "../github_app.ts";
import {
  getOpenWeightStatus,
  runOpenWeightProbe,
  type LayerSweepPoint,
  type OpenWeightProbeResult,
  type OpenWeightStatus,
} from "../huggingface.ts";
import type { EngineRun } from "../worker.ts";
import { builder, resolveOrgScope, type StudioContext } from "./builder.ts";

const GitHubAppStatusType = builder.objectRef<GitHubAppStatus>("GitHubAppStatus").implement({
  description: "Status of the branded vitryc[bot] GitHub App integration.",
  fields: (t) => ({
    configured: t.exposeBoolean("configured"),
    appId: t.exposeString("appId", { nullable: true }),
    studioUrl: t.exposeString("studioUrl"),
    installUrl: t.exposeString("installUrl"),
  }),
});

const CiReportResultType = builder
  .objectRef<{
    delivered: boolean;
    mode: string;
    checkRunId?: number;
    detailsUrl: string;
    title: string;
  }>("CiReportResult")
  .implement({
    description: "Result of publishing a branded vitryc[bot] GitHub Check Run & PR comment.",
    fields: (t) => ({
      delivered: t.exposeBoolean("delivered"),
      mode: t.exposeString("mode"),
      checkRunId: t.string({
        nullable: true,
        resolve: (r) => (r.checkRunId != null ? String(r.checkRunId) : null),
      }),
      detailsUrl: t.exposeString("detailsUrl"),
      title: t.exposeString("title"),
    }),
  });

const OpenWeightStatusType = builder.objectRef<OpenWeightStatus>("OpenWeightStatus").implement({
  description: "Server-side Hugging Face Inference Router readiness and supported open-weight providers.",
  fields: (t) => ({
    serverTokenConfigured: t.exposeBoolean("serverTokenConfigured"),
    defaultRouterUrl: t.exposeString("defaultRouterUrl"),
    supportedProviders: t.exposeStringList("supportedProviders"),
  }),
});

const LayerSweepPointType = builder.objectRef<LayerSweepPoint>("LayerSweepPoint").implement({
  description: "One layer recovery measurement point from an open-weight activation sweep.",
  fields: (t) => ({
    layer: t.exposeInt("layer"),
    recovery: t.exposeFloat("recovery"),
    baseline: t.exposeFloat("baseline"),
  }),
});

const OpenWeightProbeResultType = builder
  .objectRef<OpenWeightProbeResult>("OpenWeightProbeResult")
  .implement({
    description: "Server-side Hugging Face / vLLM clean vs. corrupted probe readout and layer sweep.",
    fields: (t) => ({
      live: t.exposeBoolean("live"),
      providerLabel: t.exposeString("providerLabel"),
      modelId: t.exposeString("modelId"),
      endpointUrl: t.exposeString("endpointUrl"),
      cleanOutput: t.exposeString("cleanOutput", { nullable: true }),
      corruptedOutput: t.exposeString("corruptedOutput", { nullable: true }),
      latencyMs: t.exposeInt("latencyMs"),
      promptTokens: t.exposeInt("promptTokens"),
      completionTokens: t.exposeInt("completionTokens"),
      baselineProb: t.exposeFloat("baselineProb"),
      patchedProb: t.exposeFloat("patchedProb"),
      delta: t.exposeFloat("delta"),
      layer: t.exposeInt("layer"),
      hook: t.exposeString("hook"),
      intervention: t.exposeString("intervention"),
      sweep: t.field({ type: [LayerSweepPointType], resolve: (res) => res.sweep }),
      note: t.exposeString("note"),
    }),
  });

const ProjectEventType = builder.objectRef<ProjectEvent>("ProjectEvent").implement({
  description: "Real-time event pushed over GraphQL-over-SSE when project state changes.",
  fields: (t) => ({
    revision: t.exposeInt("revision"),
    type: t.exposeString("type"),
    project: t.exposeID("project"),
  }),
});

/** Persist a GitHub Actions CI report into Cases, DevTools runs, org projects, and failure alerts. */
async function persistCiReport(ctx: StudioContext, parsed: CiRecordReport): Promise<void> {
  const orgSlug = ctx.identity.organizationSlug || ctx.project || "default";
  const repoLabel = parsed.repository || "github-actions";
  const repoShort = repoLabel.includes("/") ? repoLabel.split("/").pop()!.trim() : repoLabel.trim();
  const repoSlug = repoShort
    .toLowerCase()
    .replace(/[^a-z0-9._-]+/g, "-")
    .replace(/^-+|-+$/g, "")
    .slice(0, 48);

  const targetProjects = new Set<string>([orgSlug]);
  if (repoSlug && repoSlug !== "github-actions" && ctx.identity.organizationId) {
    const orgs = await ctx.auth.listOrganizations(ctx.req, ctx.identity).catch(() => []);
    const activeOrg =
      orgs.find((o) => o.id === ctx.identity.organizationId) ??
      orgs.find((o) => o.slug === orgSlug);
    const orgId = activeOrg?.id ?? ctx.identity.organizationId;
    const orgName = activeOrg?.name ?? orgSlug;
    const existing = await ctx.projects.listForOrganizations([orgId]).catch(() => []);
    if (!existing.some((p) => p.slug === repoSlug) && repoSlug !== orgSlug) {
      await ctx.projects
        .createProject({
          organizationId: orgId,
          organizationName: orgName,
          name: repoShort,
          slug: repoSlug,
          description: `Auto-connected GitHub CI telemetry for ${repoLabel}`,
          createdBy: "vitryc[bot]",
        })
        .catch(() => {});
    }
    targetProjects.add(repoSlug);
  }

  const shaShort = (parsed.commit || "head").slice(0, 7);
  const prSuffix = parsed.pr ? `PR #${parsed.pr}` : "CI";
  const policies = Array.isArray(parsed.policies) ? parsed.policies : [];
  const spans =
    policies.length > 0
      ? policies.map((pol) => ({
          name: pol.id || "policy-check",
          kind: "step" as const,
          status: pol.passed ? ("ok" as const) : ("error" as const),
          duration_ms: Math.round(pol.latency_ms ?? 0),
          input_tokens: typeof pol.input_tokens === "number" ? pol.input_tokens : null,
          output_tokens: typeof pol.output_tokens === "number" ? pol.output_tokens : null,
        }))
      : [
          {
            name: "vitryc.verify",
            kind: "step" as const,
            status: parsed.all_passed ? ("ok" as const) : ("error" as const),
            duration_ms: 0,
            input_tokens: null,
            output_tokens: null,
          },
        ];

  const capturePayload = {
    format: "vitryc-capture-1",
    run: `${repoLabel} ${prSuffix} (${shaShort})`,
    source: "github-actions",
    status: parsed.all_passed ? "ok" : "error",
    duration_ms: spans.reduce((acc, s) => acc + s.duration_ms, 0),
    spans,
  };

  for (const targetProject of targetProjects) {
    await ctx.cases.ingestCapture(targetProject, "vitryc[bot]", capturePayload);
    ctx.events.publish(targetProject, "ci.reported");
  }

  await ctx.worker
    .call<EngineRun>({
      op: "record_ci_run",
      db: ctx.db,
      organizationId: resolveOrgScope(ctx),
      record: parsed,
    })
    .catch(() => {});

  if (!parsed.all_passed) {
    const alertTarget = repoSlug && targetProjects.has(repoSlug) ? repoSlug : orgSlug;
    const origin = getStudioOrigin();
    void ctx.alerts
      .notifyViolation({
        projectId: alertTarget,
        organizationId: resolveOrgScope(ctx),
        kind: "ci_fail",
        title: `CI verification failed on ${repoLabel} ${prSuffix} (${shaShort})`,
        summary: `${policies.filter((p) => !p.passed).length || 1} policy check(s) failed with 0 live writes executed.`,
        studioUrl: `${origin}/#/${encodeURIComponent(alertTarget)}/cases`,
      })
      .catch(() => {});
  }
}

builder.queryFields((t) => ({
  githubAppStatus: t.field({
    type: GitHubAppStatusType,
    description: "Branded vitryc[bot] GitHub App configuration status and install URL.",
    resolve: (_root, _args, ctx) => ctx.githubApp.status(),
  }),
  openWeightStatus: t.field({
    type: OpenWeightStatusType,
    description: "Server-side Hugging Face Inference Router configuration and open-weight provider readiness.",
    resolve: () => getOpenWeightStatus(),
  }),
}));

builder.mutationFields((t) => ({
  reportCiCheck: t.field({
    type: CiReportResultType,
    description:
      "Report a Vitryc CI verification record over GraphQL to publish a branded vitryc[bot] GitHub Check Run & PR comment.",
    args: { recordJson: t.arg.string({ required: true }) },
    resolve: async (_root, args, ctx) => {
      const parsed = JSON.parse(args.recordJson) as CiRecordReport;
      const result = await ctx.githubApp.reportCheck(parsed);
      try {
        await persistCiReport(ctx, parsed);
      } catch {
        // Never fail GitHub Check Run reporting if optional case capture ingestion throws.
      }
      ctx.events.publish(ctx.project, "ci.reported");
      return result;
    },
  }),
  runOpenWeightProbe: t.field({
    type: OpenWeightProbeResultType,
    description:
      "Execute a server-side Hugging Face Inference Router or self-hosted open-weight clean vs. corrupted probe with layer recovery sweep.",
    args: {
      modelId: t.arg.string({ required: true }),
      endpointUrl: t.arg.string({ required: false }),
      cleanPrompt: t.arg.string({ required: true }),
      corruptedPrompt: t.arg.string({ required: true }),
      layer: t.arg.int({ required: true }),
      maxLayers: t.arg.int({ required: false }),
      hook: t.arg.string({ required: true }),
      intervention: t.arg.string({ required: true }),
      apiToken: t.arg.string({ required: false }),
    },
    resolve: async (_root, args) => {
      try {
        return await runOpenWeightProbe({
          modelId: args.modelId,
          endpointUrl: args.endpointUrl ?? null,
          cleanPrompt: args.cleanPrompt,
          corruptedPrompt: args.corruptedPrompt,
          layer: args.layer,
          maxLayers: args.maxLayers ?? undefined,
          hook: args.hook,
          intervention: args.intervention,
          apiToken: args.apiToken ?? null,
        });
      } catch (err) {
        throw new GraphQLError(err instanceof Error ? err.message : "Open-weight probe failed");
      }
    },
  }),
}));

builder.subscriptionFields((t) => ({
  projectEvents: t.field({
    type: ProjectEventType,
    description: "Live stream of revision and mutation notifications for the scoped project.",
    subscribe: (_root, _args, ctx) => ctx.events.subscribe(ctx.project),
    resolve: (event: ProjectEvent) => event,
  }),
}));
