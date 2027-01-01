/**
 * GraphQL domain module: Executions, Counterfactual Forks, Diffs, Auditing & Playbooks.
 */
import { GraphQLError } from "graphql";
import type {
  EngineComparison,
  EnginePreventionFinding,
  EngineRecordReview,
  EngineRun,
  EngineSpan,
} from "../worker.ts";
import { builder, callOrgEngine, requireMaintainer, resolveOrgScope } from "./builder.ts";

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

export const ExecutionRunType = builder.objectRef<EngineRun>("ExecutionRun").implement({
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

const AutoLocalizeTrialType = builder
  .objectRef<EngineAutoLocalizeTrial>("AutoLocalizeTrial")
  .implement({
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

const AutoLocalizeResultType = builder
  .objectRef<EngineAutoLocalizeResult>("AutoLocalizeResult")
  .implement({
    description: "Automated suspect ranking and guarded counterfactual confirmation for multi-step traces.",
    fields: (t) => ({
      run_id: t.exposeID("run_id"),
      span_count: t.exposeInt("span_count"),
      suspects: t.field({ type: [FixSuggestionType], resolve: (r) => r.suspects }),
      tested: t.field({ type: [AutoLocalizeTrialType], resolve: (r) => r.tested }),
      confirmed: t.field({ type: AutoLocalizeTrialType, nullable: true, resolve: (r) => r.confirmed }),
    }),
  });

builder.queryFields((t) => ({
  runs: t.field({
    type: [ExecutionRunType],
    description: "Recorded DevTools agent executions and forked replays for this organization.",
    resolve: (_root, _args, ctx) => callOrgEngine<EngineRun[]>(ctx, "list_runs"),
  }),
  run: t.field({
    type: ExecutionRunType,
    description: "Detailed execution run including full recorded span payloads.",
    args: { id: t.arg.id({ required: true }) },
    resolve: (_root, args, ctx) => callOrgEngine<EngineRun>(ctx, "get_run", { id: String(args.id) }),
  }),
  compareRuns: t.field({
    type: RunComparisonType,
    description: "Side-by-side comparison between an original run and a forked experiment.",
    args: {
      original: t.arg.id({ required: true }),
      experiment: t.arg.id({ required: true }),
    },
    resolve: (_root, args, ctx) =>
      callOrgEngine<EngineComparison>(ctx, "compare_runs", {
        original: String(args.original),
        experiment: String(args.experiment),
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
  suggestFixes: t.field({
    type: [FixSuggestionType],
    description: "Rank suspect upstream spans and propose concrete overrides for a trace.",
    args: {
      runId: t.arg.id({ required: true }),
      limit: t.arg.int({ required: false }),
    },
    resolve: (_root, args, ctx) =>
      callOrgEngine<EngineFixSuggestion[]>(ctx, "suggest_fixes", {
        runId: String(args.runId),
        limit: args.limit ?? 5,
      }),
  }),
  auditRun: t.field({
    type: "String",
    description:
      "Zero-runner counterfactual audit report (phase breakdown, two-stage action attribution, and ranked-context/invariance presets) for any run.",
    args: { runId: t.arg.id({ required: true }) },
    resolve: (_root, args, ctx) =>
      callOrgEngine<string>(ctx, "audit_run", { runId: String(args.runId) }),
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
}));

builder.mutationFields((t) => ({
  seedSampleRun: t.field({
    type: ExecutionRunType,
    description:
      "Seed a sample broken release-agent trace in local-first mode so local workspaces can try Auto-Localize and 0-write forks immediately.",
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
      requireMaintainer(ctx, "delete executions");
      const res = await callOrgEngine<{ deleted: number }>(ctx, "delete_run", {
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
    args: { parentRunId: t.arg.id({ required: true }) },
    resolve: async (_root, args, ctx) => {
      requireMaintainer(ctx, "delete forks");
      const res = await callOrgEngine<{ deleted: number }>(ctx, "delete_forks", {
        parentRunId: String(args.parentRunId),
      });
      if (res.deleted > 0) ctx.events.publish(ctx.project, "runs.deleted");
      return res.deleted;
    },
  }),
  pruneExpiredRuns: t.field({
    type: "Int",
    description:
      "Prune runs older than the active organization's plan retention window (14d Free / 90d Team / 365d Enterprise).",
    args: { retentionDays: t.arg.int({ required: false }) },
    resolve: async (_root, args, ctx) => {
      requireMaintainer(ctx, "prune executions");
      const billing = await ctx.billing.getOrgBilling(ctx.identity.organizationId ?? ctx.project);
      const plan = ctx.billing.listPlans().find((p) => p.id === billing.planId);
      const days = args.retentionDays ?? plan?.retentionDays ?? 14;
      const res = await ctx.worker.call<{ deleted: number }>({
        op: "prune_runs",
        db: ctx.db,
        organizationId: resolveOrgScope(ctx),
        retentionDays: days,
      });
      if (res.deleted > 0) ctx.events.publish(ctx.project, "runs.pruned");
      return res.deleted;
    },
  }),
  autoLocalize: t.field({
    type: AutoLocalizeResultType,
    description:
      "Automatically rank suspect steps and run guarded forks (0 live writes) to confirm which step fixes the violation.",
    args: {
      runId: t.arg.id({ required: true }),
      maxCandidates: t.arg.int({ required: false }),
    },
    resolve: async (_root, args, ctx) => {
      const result = await callOrgEngine<EngineAutoLocalizeResult>(ctx, "auto_localize", {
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
      const result = await callOrgEngine<string>(ctx, "attribute_run", {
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
      const result = await callOrgEngine<string>(ctx, "run_tool_robustness_audit", {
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
      const result = await callOrgEngine<string>(ctx, "run_context_audit", {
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
      const result = await callOrgEngine<{ run: EngineRun; comparison: EngineComparison }>(
        ctx,
        "fork_run",
        {
          runId: String(args.runId),
          fromSpan: args.input.fromSpan,
          overridesJson: args.input.overridesJson,
          allowSideEffects: args.input.allowSideEffects === true,
          name: args.input.name ?? undefined,
        },
      );
      ctx.events.publish(ctx.project, "run.forked");
      return result;
    },
  }),
}));
