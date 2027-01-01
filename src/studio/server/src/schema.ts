/**
 * Resolver-Driven GraphQL Schema built with Pothos (@pothos/core).
 *
 * Single source of truth for Query, Mutation, and Subscription (GraphQL-over-SSE)
 * plus embedded SDL documentation via printSchema(schema).
 */
import type { IncomingMessage } from "node:http";
import SchemaBuilder from "@pothos/core";
import { GraphQLError, printSchema } from "graphql";
import type {
  AlertDispatchResult,
  AlertSettings,
  AlertStore,
  VerificationAssignment,
  VerificationStatus,
  VerificationTargetType,
} from "./alerts.ts";
import type {
  ApiKeySummary,
  AuthIdentity,
  OrgInvitationSummary,
  OrgMemberSummary,
  OrgSummary,
  OrgTeamSummary,
  StudioAuth,
} from "./auth.ts";
import type { BillingPlan, OrgBillingState, PlanId, StudioBilling } from "./billing.ts";
import { getStudioOrigin } from "./config.ts";
import type { CloudCaseStore } from "./cases.ts";
import type { ProjectEvent, ProjectEventBus } from "./events.ts";
import type { GitHubAppClient, GitHubAppStatus } from "./github_app.ts";
import {
  getOpenWeightStatus,
  runOpenWeightProbe,
  type LayerSweepPoint,
  type OpenWeightProbeResult,
  type OpenWeightStatus,
} from "./huggingface.ts";
import type { StudioProjectRecord, StudioProjectStore } from "./projects.ts";
import type {
  EngineComparison,
  EnginePreventionFinding,
  EngineRecordReview,
  EngineRun,
  EngineSpan,
  PythonEngineWorker,
} from "./worker.ts";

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

export interface EngineFixSuggestion {
  span_id: string;
  seq: number;
  name: string;
  kind: string;
  effect: string;
  score: number;
  reasons: string[];
  currentOutputJson: string | null;
  suggestedOverrideJson: string | null;
}

export interface EngineAutoLocalizeTrial {
  span_id: string;
  seq: number;
  name: string;
  fork_run_id: string;
  original_decision: string | null;
  fork_decision: string | null;
  original_evidence: string | null;
  fork_evidence: string | null;
  replayed_steps: number;
  blocked_writes: number;
  resolved: boolean;
}

export interface EngineAutoLocalizeResult {
  run_id: string;
  span_count: number;
  suspects: EngineFixSuggestion[];
  tested: EngineAutoLocalizeTrial[];
  confirmed: EngineAutoLocalizeTrial | null;
}

const builder = new SchemaBuilder<{
  Context: StudioContext;
  DefaultFieldNullability: false;
}>({
  defaultFieldNullability: false,
});

const ExecutionSpanType = builder.objectRef<EngineSpan>("ExecutionSpan").implement({
  description: "One recorded step (model, tool, retrieval, or evidence) in an agent execution.",
  fields: (t) => ({
    id: t.exposeID("id"),
    seq: t.exposeInt("seq"),
    parent_id: t.exposeID("parent_id", { nullable: true }),
    name: t.exposeString("name"),
    kind: t.exposeString("kind"),
    effect: t.exposeString("effect"),
    status: t.exposeString("status"),
    model: t.exposeString("model", { nullable: true }),
    error: t.exposeString("error", { nullable: true }),
    input_tokens: t.exposeInt("input_tokens"),
    output_tokens: t.exposeInt("output_tokens"),
    latency_ms: t.exposeFloat("latency_ms"),
    replayed_from_span_id: t.exposeID("replayed_from_span_id", { nullable: true }),
    overridden: t.exposeBoolean("overridden"),
    inputJson: t.exposeString("inputJson", { nullable: true }),
    outputJson: t.exposeString("outputJson", { nullable: true }),
    contextJson: t.exposeString("contextJson", { nullable: true }),
  }),
});

const PreventionFindingType = builder
  .objectRef<EnginePreventionFinding>("PreventionFinding")
  .implement({
    description: "Historical panel prevention check associated with a record review.",
    fields: (t) => ({
      status: t.exposeString("status"),
      case: t.exposeString("case"),
      arm: t.exposeString("arm"),
      change: t.exposeString("change"),
      cases: t.exposeInt("cases"),
      trials: t.exposeInt("trials"),
    }),
  });

const RecordReviewType = builder.objectRef<EngineRecordReview>("RecordReview").implement({
  description: "Operator-provisioned independent record review recomputed on the server.",
  fields: (t) => ({
    state: t.exposeString("state"),
    origin: t.exposeString("origin", { nullable: true }),
    source: t.exposeString("source", { nullable: true }),
    field: t.exposeString("field", { nullable: true }),
    op: t.exposeString("op", { nullable: true }),
    witness: t.exposeString("witness", { nullable: true }),
    corroboration: t.exposeString("corroboration", { nullable: true }),
    prevention: t.field({
      type: PreventionFindingType,
      nullable: true,
      resolve: (r) => r.prevention ?? null,
    }),
    revision: t.exposeString("revision", { nullable: true }),
    coverage: t.exposeString("coverage", { nullable: true }),
    claim: t.exposeString("claim", { nullable: true }),
    fact: t.exposeString("fact", { nullable: true }),
    reason: t.exposeString("reason", { nullable: true }),
    reference: t.exposeString("reference", { nullable: true }),
    verdict: t.exposeString("verdict", { nullable: true }),
    at: t.exposeString("at", { nullable: true }),
    known: t.exposeString("known", { nullable: true }),
    canonical: t.exposeString("canonical", { nullable: true }),
  }),
});

const EvidenceSourceType = builder
  .objectRef<{ name: string; at: string; seen: string }>("EvidenceSource")
  .implement({
    fields: (t) => ({
      name: t.exposeString("name"),
      at: t.exposeString("at"),
      seen: t.exposeString("seen"),
    }),
  });

const ExperimentQuestionType = builder
  .objectRef<{
    subject: string;
    contract: string;
    positive: string;
    negative: string;
    at: number;
    known: number;
  }>("ExperimentQuestion")
  .implement({
    fields: (t) => ({
      subject: t.exposeString("subject"),
      contract: t.exposeString("contract"),
      positive: t.exposeString("positive"),
      negative: t.exposeString("negative"),
      at: t.exposeInt("at"),
      known: t.exposeInt("known"),
    }),
  });

const ReferenceFindingType = builder
  .objectRef<{
    status: string;
    contract_pin: string;
    target: string;
    failed: string[];
    missing: string[];
  }>("ReferenceFinding")
  .implement({
    fields: (t) => ({
      status: t.exposeString("status"),
      contract_pin: t.exposeString("contract_pin"),
      target: t.exposeString("target"),
      failed: t.exposeStringList("failed"),
      missing: t.exposeStringList("missing"),
    }),
  });

const ChangeAxesType = builder
  .objectRef<{ decision: boolean | null; support: boolean | null; path: boolean | null }>(
    "ChangeAxes",
  )
  .implement({
    fields: (t) => ({
      decision: t.exposeBoolean("decision", { nullable: true }),
      support: t.exposeBoolean("support", { nullable: true }),
      path: t.exposeBoolean("path", { nullable: true }),
    }),
  });

const ExperimentRunType = builder
  .objectRef<{
    run: string;
    decision: string | null;
    support: string;
    measured: boolean;
    status: string;
    replayed: number;
    changed: { decision: boolean | null; support: boolean | null; path: boolean | null } | null;
  }>("ExperimentRun")
  .implement({
    fields: (t) => ({
      run: t.exposeID("run"),
      decision: t.exposeString("decision", { nullable: true }),
      support: t.exposeString("support"),
      measured: t.exposeBoolean("measured"),
      status: t.exposeString("status"),
      replayed: t.exposeInt("replayed"),
      changed: t.field({
        type: ChangeAxesType,
        nullable: true,
        resolve: (r) => r.changed ?? null,
      }),
    }),
  });

const DifferentialType = builder
  .objectRef<{
    sources: Array<{ name: string; at: string; seen: string }>;
    question: {
      subject: string;
      contract: string;
      positive: string;
      negative: string;
      at: number;
      known: number;
    };
    reference: {
      status: string;
      contract_pin: string;
      target: string;
      failed: string[];
      missing: string[];
    };
    runs: Array<{
      run: string;
      decision: string | null;
      support: string;
      measured: boolean;
      status: string;
      replayed: number;
      changed: { decision: boolean | null; support: boolean | null; path: boolean | null } | null;
    }>;
    models: string[];
    runnable: boolean;
  }>("Differential")
  .implement({
    description: "Independent differential support report when configured by the operator.",
    fields: (t) => ({
      sources: t.field({ type: [EvidenceSourceType], resolve: (d) => d.sources }),
      question: t.field({ type: ExperimentQuestionType, resolve: (d) => d.question }),
      reference: t.field({ type: ReferenceFindingType, resolve: (d) => d.reference }),
      runs: t.field({ type: [ExperimentRunType], resolve: (d) => d.runs }),
      models: t.exposeStringList("models"),
      runnable: t.exposeBoolean("runnable"),
    }),
  });

const ExecutionRunType = builder.objectRef<EngineRun>("ExecutionRun").implement({
  description: "Recorded agent execution or guarded forked replay captured by Vitryc.",
  fields: (t) => ({
    id: t.exposeID("id"),
    name: t.exposeString("name"),
    mode: t.exposeString("mode"),
    status: t.exposeString("status"),
    parent_run_id: t.exposeID("parent_run_id", { nullable: true }),
    forked_from_span_id: t.exposeID("forked_from_span_id", { nullable: true }),
    evidence_status: t.exposeString("evidence_status", { nullable: true }),
    started_at: t.exposeString("started_at"),
    finished_at: t.exposeString("finished_at", { nullable: true }),
    latency_ms: t.exposeFloat("latency_ms"),
    input_tokens: t.exposeInt("input_tokens"),
    output_tokens: t.exposeInt("output_tokens"),
    span_count: t.exposeInt("span_count"),
    decisionJson: t.exposeString("decisionJson", { nullable: true }),
    evidenceJson: t.exposeString("evidenceJson", { nullable: true }),
    overridesJson: t.exposeString("overridesJson", { nullable: true }),
    recordReview: t.field({
      type: RecordReviewType,
      nullable: true,
      description: "Independent operator-provisioned record review when configured for this run.",
      resolve: (run) => run.recordReview ?? null,
    }),
    spans: t.field({
      type: [ExecutionSpanType],
      resolve: (run) => run.spans,
    }),
  }),
});

const RunComparisonType = builder.objectRef<EngineComparison>("RunComparison").implement({
  description: "Side-by-side comparison between an original execution and a forked replay.",
  fields: (t) => ({
    original_run_id: t.exposeID("original_run_id"),
    experiment_run_id: t.exposeID("experiment_run_id"),
    mode: t.exposeString("mode"),
    forked_from_span_id: t.exposeID("forked_from_span_id", { nullable: true }),
    replayed_steps: t.exposeInt("replayed_steps"),
    diverged_steps: t.exposeInt("diverged_steps"),
    fingerprint: t.exposeString("fingerprint"),
    summaryJson: t.exposeString("summaryJson"),
    stepsJson: t.exposeString("stepsJson"),
  }),
});

const ForkRunResultType = builder
  .objectRef<{ run: EngineRun; comparison: EngineComparison }>("ForkRunResult")
  .implement({
    description: "Persisted guarded fork and original-vs-fork comparison.",
    fields: (t) => ({
      run: t.field({ type: ExecutionRunType, resolve: (r) => r.run }),
      comparison: t.field({ type: RunComparisonType, resolve: (r) => r.comparison }),
    }),
  });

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

const ProjectEventType = builder.objectRef<ProjectEvent>("ProjectEvent").implement({
  description: "Real-time event pushed over GraphQL-over-SSE when project state changes.",
  fields: (t) => ({
    revision: t.exposeInt("revision"),
    type: t.exposeString("type"),
    project: t.exposeID("project"),
  }),
});

const ForkRunInput = builder.inputType("ForkRunInput", {
  description: "Parameters for forking a recorded execution from a chosen step.",
  fields: (t) => ({
    fromSpan: t.string({ required: true }),
    overridesJson: t.string({ required: true }),
    allowSideEffects: t.boolean({ required: false, defaultValue: false }),
    name: t.string({ required: false }),
  }),
});

const DomainSummaryType = builder
  .objectRef<{
    id: string;
    industry: string;
    title: string;
    policyDescription: string;
    writeTool: string;
    evidenceSource: string;
  }>("DomainPlaybook")
  .implement({
    description: "Built-in high-impact domain verification playbook shipped with Vitryc.",
    fields: (t) => ({
      id: t.exposeID("id"),
      industry: t.exposeString("industry"),
      title: t.exposeString("title"),
      policyDescription: t.exposeString("policyDescription"),
      writeTool: t.exposeString("writeTool"),
      evidenceSource: t.exposeString("evidenceSource"),
    }),
  });

const ContractSummaryType = builder
  .objectRef<{ id: string; description: string; target: string }>("BusinessContract")
  .implement({
    description: "Declarative, fail-closed business-rule contract registered in the Vitryc policy kernel.",
    fields: (t) => ({
      id: t.exposeID("id"),
      description: t.exposeString("description"),
      target: t.exposeString("target"),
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
      emailSent: t.boolean({
        resolve: (inv) => Boolean(inv.emailSent),
      }),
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

const FixSuggestionType = builder.objectRef<EngineFixSuggestion>("FixSuggestion").implement({
  description: "Ranked suspect upstream step and concrete suggested counterfactual override for a trace.",
  fields: (t) => ({
    span_id: t.exposeID("span_id"),
    seq: t.exposeInt("seq"),
    name: t.exposeString("name"),
    kind: t.exposeString("kind"),
    effect: t.exposeString("effect"),
    score: t.exposeInt("score"),
    reasons: t.exposeStringList("reasons"),
    currentOutputJson: t.exposeString("currentOutputJson", { nullable: true }),
    suggestedOverrideJson: t.exposeString("suggestedOverrideJson", { nullable: true }),
  }),
});

const AutoLocalizeTrialType = builder.objectRef<EngineAutoLocalizeTrial>("AutoLocalizeTrial").implement({
  description: "One guarded counterfactual fork executed during automated localization (0 live writes).",
  fields: (t) => ({
    span_id: t.exposeID("span_id"),
    seq: t.exposeInt("seq"),
    name: t.exposeString("name"),
    fork_run_id: t.exposeID("fork_run_id"),
    original_decision: t.exposeString("original_decision", { nullable: true }),
    fork_decision: t.exposeString("fork_decision", { nullable: true }),
    original_evidence: t.exposeString("original_evidence", { nullable: true }),
    fork_evidence: t.exposeString("fork_evidence", { nullable: true }),
    replayed_steps: t.exposeInt("replayed_steps"),
    blocked_writes: t.exposeInt("blocked_writes"),
    resolved: t.exposeBoolean("resolved"),
  }),
});

const AutoLocalizeResultType = builder.objectRef<EngineAutoLocalizeResult>("AutoLocalizeResult").implement({
  description: "Automated suspect ranking and guarded counterfactual confirmation for multi-step traces.",
  fields: (t) => ({
    run_id: t.exposeID("run_id"),
    span_count: t.exposeInt("span_count"),
    suspects: t.field({ type: [FixSuggestionType], resolve: (r) => r.suspects }),
    tested: t.field({ type: [AutoLocalizeTrialType], resolve: (r) => r.tested }),
    confirmed: t.field({ type: AutoLocalizeTrialType, nullable: true, resolve: (r) => r.confirmed }),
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
      sweep: t.field({
        type: [LayerSweepPointType],
        resolve: (res) => res.sweep,
      }),
      note: t.exposeString("note"),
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

const AlertSettingsType = builder.objectRef<AlertSettings>("AlertSettings").implement({
  description: "Violation email, webhook, Sentry DSN, and browser push notification rules for a project.",
  fields: (t) => ({
    projectId: t.exposeString("projectId"),
    organizationId: t.exposeString("organizationId"),
    emailEnabled: t.exposeBoolean("emailEnabled"),
    recipients: t.exposeStringList("recipients"),
    webhookUrl: t.exposeString("webhookUrl"),
    sentryDsn: t.exposeString("sentryDsn"),
    onViolation: t.exposeBoolean("onViolation"),
    onCiFail: t.exposeBoolean("onCiFail"),
    browserPush: t.exposeBoolean("browserPush"),
    updatedAt: t.exposeString("updatedAt"),
  }),
});

const AlertDispatchResultType = builder
  .objectRef<AlertDispatchResult>("AlertDispatchResult")
  .implement({
    description: "Delivery result from dispatching a violation or test alert.",
    fields: (t) => ({
      emailSent: t.exposeBoolean("emailSent"),
      webhookSent: t.exposeBoolean("webhookSent"),
      sentrySent: t.exposeBoolean("sentrySent"),
      recipientsNotified: t.exposeInt("recipientsNotified"),
      note: t.exposeString("note"),
    }),
  });

const VerificationAssignmentType = builder
  .objectRef<VerificationAssignment>("VerificationAssignment")
  .implement({
    description: "Teammate verification review assignment on a case or execution run.",
    fields: (t) => ({
      id: t.exposeID("id"),
      projectId: t.exposeString("projectId"),
      targetType: t.exposeString("targetType"),
      targetId: t.exposeString("targetId"),
      targetTitle: t.exposeString("targetTitle"),
      assigneeEmail: t.exposeString("assigneeEmail"),
      assigneeName: t.exposeString("assigneeName"),
      assignedBy: t.exposeString("assignedBy"),
      status: t.exposeString("status"),
      note: t.exposeString("note"),
      emailSent: t.exposeBoolean("emailSent"),
      createdAt: t.exposeString("createdAt"),
      updatedAt: t.exposeString("updatedAt"),
    }),
  });

function resolveOrgScope(ctx: StudioContext): string {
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
function resolveOrgAliases(ctx: StudioContext): string[] {
  if (ctx.auth.localFirst || ctx.identity.mode === "legacy-token") {
    return [];
  }
  const primary = resolveOrgScope(ctx);
  const slug = ctx.identity.organizationSlug?.trim();
  return slug && slug !== primary ? [slug] : [];
}

async function callEngine<T>(ctx: StudioContext, payload: Record<string, unknown>): Promise<T> {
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

builder.queryType({
  description: "Project-scoped read operations backed by the local Vitryc engine.",
  fields: (t) => ({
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
    githubAppStatus: t.field({
      type: GitHubAppStatusType,
      description: "Branded vitryc[bot] GitHub App configuration status and install URL.",
      resolve: (_root, _args, ctx) => ctx.githubApp.status(),
    }),
    suggestFixes: t.field({
      type: [FixSuggestionType],
      description: "Rank suspect upstream spans and propose concrete overrides for a trace.",
      args: {
        runId: t.arg.id({ required: true }),
        limit: t.arg.int({ required: false }),
      },
      resolve: (_root, args, ctx) =>
        callEngine<EngineFixSuggestion[]>(ctx, {
          op: "suggest_fixes",
          db: ctx.db,
          organizationId: resolveOrgScope(ctx),
          aliasOrganizationIds: resolveOrgAliases(ctx),
          runId: String(args.runId),
          limit: args.limit ?? 5,
        }),
    }),
    auditRun: t.field({
      type: "String",
      description:
        "Zero-runner counterfactual audit report (phase breakdown, two-stage action attribution, and ranked-context/invariance presets) for any run.",
      args: {
        runId: t.arg.id({ required: true }),
      },
      resolve: (_root, args, ctx) =>
        callEngine<string>(ctx, {
          op: "audit_run",
          db: ctx.db,
          organizationId: resolveOrgScope(ctx),
          aliasOrganizationIds: resolveOrgAliases(ctx),
          runId: String(args.runId),
        }),
    }),
    contracts: t.field({
      type: [ContractSummaryType],
      description: "Declarative business-rule contracts available for verification.",
      resolve: (_root, _args, ctx) =>
        ctx.worker.call<Array<{ id: string; description: string; target: string }>>({
          op: "list_contracts",
        }),
    }),
    domains: t.field({
      type: [DomainSummaryType],
      description: "All 10 built-in high-impact domain verification playbooks.",
      resolve: (_root, _args, ctx) =>
        ctx.worker.call<
          Array<{
            id: string;
            industry: string;
            title: string;
            policyDescription: string;
            writeTool: string;
            evidenceSource: string;
          }>
        >({ op: "list_domains" }),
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
        const status = await callEngine<{
          backend: string;
          targetRedacted: string;
          schemaVersion: number;
          runCount: number;
        }>(ctx, {
          op: "db_status",
          db: ctx.db,
          organizationId: resolveOrgScope(ctx),
          aliasOrganizationIds: resolveOrgAliases(ctx),
        });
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
    organizationTeam: t.field({
      type: OrgTeamType,
      nullable: true,
      description: "Active Better Auth organization members, role capabilities, and pending invitations.",
      args: {
        organization: t.arg.string({ required: false }),
      },
      resolve: (_root, args, ctx) =>
        ctx.auth.getOrganizationTeam(ctx.req, ctx.identity, args.organization),
    }),
    runs: t.field({
      type: [ExecutionRunType],
      description: "Recorded DevTools agent executions and forked replays for this organization.",
      resolve: (_root, _args, ctx) =>
        callEngine<EngineRun[]>(ctx, {
          op: "list_runs",
          db: ctx.db,
          organizationId: resolveOrgScope(ctx),
          aliasOrganizationIds: resolveOrgAliases(ctx),
        }),
    }),
    run: t.field({
      type: ExecutionRunType,
      description: "Detailed execution run including full recorded span payloads.",
      args: { id: t.arg.id({ required: true }) },
      resolve: (_root, args, ctx) =>
        callEngine<EngineRun>(ctx, {
          op: "get_run",
          db: ctx.db,
          organizationId: resolveOrgScope(ctx),
          aliasOrganizationIds: resolveOrgAliases(ctx),
          id: String(args.id),
        }),
    }),
    differential: t.field({
      type: DifferentialType,
      nullable: true,
      description: "Null unless the recording matches an independent experiment question configured by the operator.",
      args: {
        runId: t.arg.id({ required: true }),
        branches: t.arg.idList({ required: false, defaultValue: [] }),
        at: t.arg.int({ required: false }),
        known: t.arg.int({ required: false }),
      },
      resolve: () => null,
    }),
    compareRuns: t.field({
      type: RunComparisonType,
      description: "Side-by-side comparison between an original run and a forked experiment.",
      args: {
        original: t.arg.id({ required: true }),
        experiment: t.arg.id({ required: true }),
      },
      resolve: (_root, args, ctx) =>
        callEngine<EngineComparison>(ctx, {
          op: "compare_runs",
          db: ctx.db,
          organizationId: resolveOrgScope(ctx),
          aliasOrganizationIds: resolveOrgAliases(ctx),
          original: String(args.original),
          experiment: String(args.experiment),
        }),
    }),
    openWeightStatus: t.field({
      type: OpenWeightStatusType,
      description: "Server-side Hugging Face Inference Router configuration and open-weight provider readiness.",
      resolve: () => getOpenWeightStatus(),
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
    alertSettings: t.field({
      type: AlertSettingsType,
      description: "Email, webhook, and browser alert settings for this project.",
      resolve: (_root, _args, ctx) =>
        ctx.alerts.getAlertSettings(ctx.project, resolveOrgScope(ctx)),
    }),
    verificationAssignments: t.field({
      type: [VerificationAssignmentType],
      description: "Teammate verification review assignments for cases and executions in this project.",
      args: {
        targetType: t.arg.string({ required: false }),
        targetId: t.arg.string({ required: false }),
      },
      resolve: (_root, args, ctx) =>
        ctx.alerts.listAssignments(ctx.project, {
          targetType: args.targetType ?? null,
          targetId: args.targetId ?? null,
        }),
    }),
  }),
});

builder.mutationType({
  description: "Project-scoped write operations (writes fail-closed unless explicitly opted in).",
  fields: (t) => ({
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
      args: {
        organizationId: t.arg.id({ required: true }),
      },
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
      args: {
        invitationId: t.arg.id({ required: true }),
      },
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
      args: {
        invitationId: t.arg.id({ required: true }),
      },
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
      args: {
        keyId: t.arg.id({ required: true }),
      },
      resolve: (_root, args, ctx) => ctx.auth.revokeApiKey(ctx.req, ctx.identity, String(args.keyId)),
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
      args: {
        returnUrl: t.arg.string({ required: true }),
      },
      resolve: async (_root, args, ctx) => {
        const res = await ctx.billing.createBillingPortalSession({
          organizationId: resolveOrgScope(ctx),
          returnUrl: args.returnUrl,
        });
        return res.url;
      },
    }),
    reportCiCheck: t.field({
      type: CiReportResultType,
      description: "Report a Vitryc CI verification record over GraphQL to publish a branded vitryc[bot] GitHub Check Run & PR comment.",
      args: {
        recordJson: t.arg.string({ required: true }),
      },
      resolve: async (_root, args, ctx) => {
        const parsed = JSON.parse(args.recordJson) as import("./github_app.ts").CiRecordReport;
        const result = await ctx.githubApp.reportCheck(parsed);
        // Automatically persist every CI verification report as a Studio Case in Postgres 17
        // and auto-register a repo-scoped project (e.g. "vitryc" for vitro-dynamics/vitryc)
        // under the authenticated organization so multi-project control planes populate immediately.
        try {
          const orgSlug = ctx.identity.organizationSlug || ctx.project || "default";
          const repoLabel = parsed.repository || "github-actions";
          const repoShort = repoLabel.includes("/")
            ? repoLabel.split("/").pop()!.trim()
            : repoLabel.trim();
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
          const totalDurationMs = spans.reduce((acc, s) => acc + s.duration_ms, 0);
          const capturePayload = {
            format: "vitryc-capture-1",
            run: `${repoLabel} ${prSuffix} (${shaShort})`,
            source: "github-actions",
            status: parsed.all_passed ? "ok" : "error",
            duration_ms: totalDurationMs,
            spans,
          };
          for (const targetProject of targetProjects) {
            await ctx.cases.ingestCapture(targetProject, "vitryc[bot]", capturePayload);
            ctx.events.publish(targetProject, "ci.reported");
          }
          // Also record a structured execution in vitryc_sync.runs so Controlled Experiments (DevTools)
          // displays live CI policy runs with exact timestamps alongside Overview & Cases.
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
        } catch {
          // Never fail GitHub Check Run reporting if optional case capture ingestion throws.
        }
        ctx.events.publish(ctx.project, "ci.reported");
        return result;
      },
    }),
    testDatabaseConnection: t.field({
      type: DatabaseProbeResultType,
      description: "Run a read-only SELECT 1 & WAL-level check against a PostgreSQL connection URL (never saved).",
      args: {
        dsn: t.arg.string({ required: true }),
      },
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
    seedSampleRun: t.field({
      type: ExecutionRunType,
      description: "Seed a sample broken release-agent trace in local-first mode so local workspaces can try Auto-Localize and 0-write forks immediately.",
      resolve: async (_root, _args, ctx) => {
        if (!ctx.auth.localFirst) {
          throw new GraphQLError(
            "Sample demo traces are disabled in hosted Cloud Studio. Connect your agent SDK or GitHub Actions CI to inspect real system executions.",
          );
        }
        const result = await ctx.worker.call<EngineRun>({
          op: "seed_sample_run",
          db: ctx.db,
          organizationId: resolveOrgScope(ctx),
        });
        ctx.events.publish(ctx.project, "run.seeded");
        return result;
      },
    }),
    deleteRun: t.field({
      type: "Int",
      description: "Delete a recorded execution or fork (and optionally its child forks) within the active organization.",
      args: {
        runId: t.arg.id({ required: true }),
        includeForks: t.arg.boolean({ required: false }),
      },
      resolve: async (_root, args, ctx) => {
        if (ctx.identity.role !== "owner" && ctx.identity.role !== "reviewer") {
          throw new GraphQLError("Only project owners or reviewers can delete executions.");
        }
        const res = await ctx.worker.call<{ deleted: number }>({
          op: "delete_run",
          db: ctx.db,
          organizationId: resolveOrgScope(ctx),
          aliasOrganizationIds: resolveOrgAliases(ctx),
          runId: String(args.runId),
          includeForks: args.includeForks ?? true,
        });
        if (res.deleted > 0) ctx.events.publish(ctx.project, "runs.deleted");
        return res.deleted;
      },
    }),
    deleteForks: t.field({
      type: "Int",
      description: "Delete all experimental forks derived from a recorded run while preserving the original run.",
      args: {
        parentRunId: t.arg.id({ required: true }),
      },
      resolve: async (_root, args, ctx) => {
        if (ctx.identity.role !== "owner" && ctx.identity.role !== "reviewer") {
          throw new GraphQLError("Only project owners or reviewers can delete forks.");
        }
        const res = await ctx.worker.call<{ deleted: number }>({
          op: "delete_forks",
          db: ctx.db,
          organizationId: resolveOrgScope(ctx),
          aliasOrganizationIds: resolveOrgAliases(ctx),
          parentRunId: String(args.parentRunId),
        });
        if (res.deleted > 0) ctx.events.publish(ctx.project, "runs.deleted");
        return res.deleted;
      },
    }),
    pruneExpiredRuns: t.field({
      type: "Int",
      description: "Prune runs older than the active organization's plan retention window (14d Free / 90d Team / 365d Enterprise).",
      args: {
        retentionDays: t.arg.int({ required: false }),
      },
      resolve: async (_root, args, ctx) => {
        if (ctx.identity.role !== "owner" && ctx.identity.role !== "reviewer") {
          throw new GraphQLError("Only project owners or reviewers can prune executions.");
        }
        const orgId = resolveOrgScope(ctx);
        const billing = await ctx.billing.getOrgBilling(ctx.identity.organizationId ?? ctx.project);
        const plan = ctx.billing.listPlans().find((p) => p.id === billing.planId);
        const days = args.retentionDays ?? plan?.retentionDays ?? 14;
        const res = await ctx.worker.call<{ deleted: number }>({
          op: "prune_runs",
          db: ctx.db,
          organizationId: orgId,
          retentionDays: days,
        });
        if (res.deleted > 0) ctx.events.publish(ctx.project, "runs.pruned");
        return res.deleted;
      },
    }),
    autoLocalize: t.field({
      type: AutoLocalizeResultType,
      description: "Automatically rank suspect steps and run guarded forks (0 live writes) to confirm which step fixes the violation.",
      args: {
        runId: t.arg.id({ required: true }),
        maxCandidates: t.arg.int({ required: false }),
      },
      resolve: async (_root, args, ctx) => {
        const result = await callEngine<EngineAutoLocalizeResult>(ctx, {
          op: "auto_localize",
          db: ctx.db,
          organizationId: resolveOrgScope(ctx),
          aliasOrganizationIds: resolveOrgAliases(ctx),
          runId: String(args.runId),
          maxCandidates: args.maxCandidates ?? 3,
        });
        ctx.events.publish(ctx.project, "run.localized");
        return result;
      },
    }),
    attributeRun: t.field({
      type: "String",
      description:
        "Run live write-locked Stage 2 atomic field/document/sentence attribution (plus optional degree-2 Walsh/Banzhaf pairwise interactions) with 0 live writes.",
      args: {
        runId: t.arg.id({ required: true }),
        interactions: t.arg.boolean({ required: false }),
      },
      resolve: async (_root, args, ctx) => {
        const result = await callEngine<string>(ctx, {
          op: "attribute_run",
          db: ctx.db,
          organizationId: resolveOrgScope(ctx),
          aliasOrganizationIds: resolveOrgAliases(ctx),
          runId: String(args.runId),
          interactions: Boolean(args.interactions ?? false),
        });
        ctx.events.publish(ctx.project, "run.audited");
        return result;
      },
    }),
    runToolRobustnessAudit: t.field({
      type: "String",
      description:
        "Run a write-locked ToolRobustBench stage-wise fault audit (missing field, malformed payload, schema drift) with 0 live writes.",
      args: {
        runId: t.arg.id({ required: true }),
        spanId: t.arg.id({ required: false }),
      },
      resolve: async (_root, args, ctx) => {
        const result = await callEngine<string>(ctx, {
          op: "run_tool_robustness_audit",
          db: ctx.db,
          organizationId: resolveOrgScope(ctx),
          aliasOrganizationIds: resolveOrgAliases(ctx),
          runId: String(args.runId),
          ...(args.spanId ? { spanId: String(args.spanId) } : {}),
        });
        ctx.events.publish(ctx.project, "run.audited");
        return result;
      },
    }),
    runContextAudit: t.field({
      type: "String",
      description:
        "Run a write-locked ranked-context susceptibility audit (order control, top-1 demote, mirrored swap) on a trace.",
      args: {
        runId: t.arg.id({ required: true }),
        spanId: t.arg.id({ required: false }),
      },
      resolve: async (_root, args, ctx) => {
        const result = await callEngine<string>(ctx, {
          op: "run_context_audit",
          db: ctx.db,
          organizationId: resolveOrgScope(ctx),
          aliasOrganizationIds: resolveOrgAliases(ctx),
          runId: String(args.runId),
          ...(args.spanId ? { spanId: String(args.spanId) } : {}),
        });
        ctx.events.publish(ctx.project, "run.audited");
        return result;
      },
    }),
    forkRun: t.field({
      type: ForkRunResultType,
      description: "Fork a recorded agent run with cassette replay and fail-closed write guardrails.",
      args: {
        runId: t.arg.id({ required: true }),
        input: t.arg({ type: ForkRunInput, required: true }),
      },
      resolve: async (_root, args, ctx) => {
        const result = await callEngine<{ run: EngineRun; comparison: EngineComparison }>(ctx, {
          op: "fork_run",
          db: ctx.db,
          organizationId: resolveOrgScope(ctx),
          aliasOrganizationIds: resolveOrgAliases(ctx),
          runId: String(args.runId),
          fromSpan: args.input.fromSpan,
          overridesJson: args.input.overridesJson,
          allowSideEffects: args.input.allowSideEffects === true,
          name: args.input.name ?? undefined,
        });
        ctx.events.publish(ctx.project, "run.forked");
        return result;
      },
    }),
    runOpenWeightProbe: t.field({
      type: OpenWeightProbeResultType,
      description: "Execute a server-side Hugging Face Inference Router or self-hosted open-weight clean vs. corrupted probe with layer recovery sweep.",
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
      args: {
        projectIdOrSlug: t.arg.string({ required: true }),
      },
      resolve: async (_root, args, ctx) => {
        const orgId = ctx.identity.organizationId ?? resolveOrgScope(ctx);
        return ctx.projects.deleteProject(orgId, args.projectIdOrSlug);
      },
    }),
    updateAlertSettings: t.field({
      type: AlertSettingsType,
      description: "Save violation email, webhook, Sentry DSN, and browser alert settings for this project.",
      args: {
        emailEnabled: t.arg.boolean({ required: false }),
        recipients: t.arg.stringList({ required: false }),
        webhookUrl: t.arg.string({ required: false }),
        sentryDsn: t.arg.string({ required: false }),
        onViolation: t.arg.boolean({ required: false }),
        onCiFail: t.arg.boolean({ required: false }),
        browserPush: t.arg.boolean({ required: false }),
      },
      resolve: async (_root, args, ctx) => {
        try {
          const saved = await ctx.alerts.updateAlertSettings({
            projectId: ctx.project,
            organizationId: resolveOrgScope(ctx),
            emailEnabled: args.emailEnabled ?? undefined,
            recipients: args.recipients ?? undefined,
            webhookUrl: args.webhookUrl ?? undefined,
            sentryDsn: args.sentryDsn ?? undefined,
            onViolation: args.onViolation ?? undefined,
            onCiFail: args.onCiFail ?? undefined,
            browserPush: args.browserPush ?? undefined,
          });
          ctx.events.publish(ctx.project, "alerts.updated");
          return saved;
        } catch (err) {
          throw new GraphQLError(err instanceof Error ? err.message : "Invalid alert settings");
        }
      },
    }),
    sendTestAlert: t.field({
      type: AlertDispatchResultType,
      description: "Dispatch a test violation alert to configured email recipients and webhook URL.",
      resolve: async (_root, _args, ctx) => {
        const origin = getStudioOrigin();
        return ctx.alerts.notifyViolation({
          projectId: ctx.project,
          organizationId: resolveOrgScope(ctx),
          kind: "test",
          title: `Test alert from ${ctx.project}`,
          summary: `Triggered by ${ctx.identity.email || ctx.identity.name || "owner"} to verify Vitryc alert delivery.`,
          studioUrl: `${origin}/#/${encodeURIComponent(ctx.project)}/connect?tab=alerts`,
        });
      },
    }),
    assignVerification: t.field({
      type: VerificationAssignmentType,
      description: "Assign a case or execution run to a teammate for independent verification review.",
      args: {
        targetType: t.arg.string({ required: true }),
        targetId: t.arg.string({ required: true }),
        targetTitle: t.arg.string({ required: true }),
        assigneeEmail: t.arg.string({ required: true }),
        assigneeName: t.arg.string({ required: false }),
        note: t.arg.string({ required: false }),
      },
      resolve: async (_root, args, ctx) => {
        const targetType: VerificationTargetType = args.targetType === "run" ? "run" : "case";
        const origin = getStudioOrigin();
        const view = targetType === "run" ? "devtools" : "case";
        const studioUrl = `${origin}/#/${encodeURIComponent(ctx.project)}/${view}/${encodeURIComponent(args.targetId)}`;
        try {
          const rec = await ctx.alerts.createAssignment({
            projectId: ctx.project,
            targetType,
            targetId: args.targetId,
            targetTitle: args.targetTitle,
            assigneeEmail: args.assigneeEmail,
            assigneeName: args.assigneeName ?? null,
            assignedBy: ctx.identity.name || ctx.identity.email || "owner",
            note: args.note ?? null,
            studioUrl,
          });
          ctx.events.publish(ctx.project, "verification.assigned");
          return rec;
        } catch (err) {
          throw new GraphQLError(err instanceof Error ? err.message : "Could not assign verification");
        }
      },
    }),
    updateVerificationStatus: t.field({
      type: VerificationAssignmentType,
      description: "Update the status of a teammate verification review assignment (pending, verified, or rejected).",
      args: {
        assignmentId: t.arg.id({ required: true }),
        status: t.arg.string({ required: true }),
        note: t.arg.string({ required: false }),
      },
      resolve: async (_root, args, ctx) => {
        const status: VerificationStatus =
          args.status === "verified" || args.status === "rejected" ? args.status : "pending";
        try {
          const rec = await ctx.alerts.updateAssignmentStatus(
            ctx.project,
            String(args.assignmentId),
            status,
            args.note ?? null,
          );
          ctx.events.publish(ctx.project, "verification.updated");
          return rec;
        } catch (err) {
          throw new GraphQLError(err instanceof Error ? err.message : "Could not update verification");
        }
      },
    }),
  }),
});

builder.subscriptionType({
  description: "Event-driven GraphQL subscriptions streamed over Server-Sent Events (zero polling).",
  fields: (t) => ({
    projectEvents: t.field({
      type: ProjectEventType,
      description: "Live stream of revision and mutation notifications for the scoped project.",
      subscribe: (_root, _args, ctx) => ctx.events.subscribe(ctx.project),
      resolve: (event: ProjectEvent) => event,
    }),
  }),
});

export const schema = builder.toSchema();
export const schemaSdl = printSchema(schema) + "\n";
