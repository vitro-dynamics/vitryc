/**
 * Resolver-Driven GraphQL Schema built with Pothos (@pothos/core).
 *
 * Single source of truth for Query, Mutation, and Subscription (GraphQL-over-SSE)
 * plus embedded SDL documentation via printSchema(schema).
 */
import SchemaBuilder from "@pothos/core";
import { printSchema } from "graphql";
import type { ProjectEvent, ProjectEventBus } from "./events.ts";
import type { EngineComparison, EngineRun, EngineSpan, PythonEngineWorker } from "./worker.ts";

export interface StudioContext {
  project: string;
  db: string;
  electricOrigin: string | null;
  worker: PythonEngineWorker;
  events: ProjectEventBus;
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

builder.queryType({
  description: "Project-scoped read operations backed by the local Vitryc engine.",
  fields: (t) => ({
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
        tables: ["runs", "spans", "cases", "reviews"],
      }),
    }),
    runs: t.field({
      type: [ExecutionRunType],
      description: "Recorded DevTools agent executions and forked replays for this project.",
      resolve: (_root, _args, ctx) =>
        ctx.worker.call<EngineRun[]>({ op: "list_runs", db: ctx.db }),
    }),
    run: t.field({
      type: ExecutionRunType,
      description: "Detailed execution run including full recorded span payloads.",
      args: { id: t.arg.id({ required: true }) },
      resolve: (_root, args, ctx) =>
        ctx.worker.call<EngineRun>({ op: "get_run", db: ctx.db, id: String(args.id) }),
    }),
    compareRuns: t.field({
      type: RunComparisonType,
      description: "Side-by-side comparison between an original run and a forked experiment.",
      args: {
        original: t.arg.id({ required: true }),
        experiment: t.arg.id({ required: true }),
      },
      resolve: (_root, args, ctx) =>
        ctx.worker.call<EngineComparison>({
          op: "compare_runs",
          db: ctx.db,
          original: String(args.original),
          experiment: String(args.experiment),
        }),
    }),
  }),
});

builder.mutationType({
  description: "Project-scoped write operations (writes fail-closed unless explicitly opted in).",
  fields: (t) => ({
    forkRun: t.field({
      type: ForkRunResultType,
      description: "Fork a recorded agent run with cassette replay and fail-closed write guardrails.",
      args: {
        runId: t.arg.id({ required: true }),
        input: t.arg({ type: ForkRunInput, required: true }),
      },
      resolve: async (_root, args, ctx) => {
        const result = await ctx.worker.call<{ run: EngineRun; comparison: EngineComparison }>({
          op: "fork_run",
          db: ctx.db,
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
