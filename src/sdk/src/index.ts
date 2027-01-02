/**
 * @vitryc/sdk — Zero-dependency TypeScript SDK for AI Agent DevTools & Verification.
 *
 * Core 5-verb front door:
 *   - `guard(target, opts)` — guard tools, agents, or LLM clients (auto-detects providers)
 *   - `record(name, fn)`    — record reads, model calls, and write attempts
 *   - `replay(run, fn, o)`  — fork from any step at 0 live writes
 *   - `check(run, fn, o)`   — verify rules + explain why it acted + catch hidden pairs & faults
 *   - `compare(a, b)`       — diff two runs side by side across phases
 *
 * Clean submodules:
 *   - `@vitryc/sdk/rules`     — typed `policy<TFacts>()`, `Rule`, `.extend()`
 *   - `@vitryc/sdk/providers` — `instrument()`, `vitrycMiddleware()`, `MODEL_CATALOG`
 *   - `@vitryc/sdk/research`  — `walshBanzhafDegree2`, `toolRobustnessAudit`, `attributeAction`
 */
import { AsyncLocalStorage } from "node:async_hooks";
import { randomUUID } from "node:crypto";
import {
  MODEL_CATALOG,
  type InstrumentConfig,
  type ModelFor,
  type ProviderId,
} from "./providers.ts";

export { MODEL_CATALOG, type InstrumentConfig, type ModelFor, type ProviderId };
import { coercePolicy, definePolicy, type PolicyShorthand } from "./rules.ts";
export {
  Rule,
  coercePolicy,
  defineContract,
  defineIntervention,
  definePolicy,
  extractRunFacts,
  policies,
  policy,
  type CompiledPolicy,
  type ContractSpec,
  type EvaluatedPolicyVerdict,
  type FieldConstraint,
  type FieldConstraintObject,
  type InlineRule,
  type InterventionSpec,
  type KnownValue,
  type OpenWeightProvider,
  type OperatorTuple,
  type PolicyCheckResult,
  type PolicyKey,
  type PolicyShorthand,
  type PolicySpec,
  type RequirementSpec,
  type RuleInput,
  type RuleOperator,
  type RuleTuple,
  type RunLikeForPolicy,
  type TypedFieldConstraint,
  type TypedPolicyShorthand,
} from "./rules.ts";
export {
  alignSteps,
  attributeAction,
  audit,
  classifyStepPhase,
  compareRuns,
  invarianceAudit,
  rankedContextAudit,
  toolRobustnessAudit,
  walshBanzhafDegree2,
  type ActionAttributionReport,
  type AlignedStep,
  type AlignmentKind,
  type AttributionAtom,
  type AttributionComponent,
  type BehavioralShift,
  type InvarianceAuditReport,
  type PairwiseInteraction,
  type RankedContextAuditReport,
  type RunComparisonReport,
  type SemanticPhase,
  type ToolRobustnessAuditReport,
  type UnifiedAuditReport,
  type WalshBanzhafSummary,
} from "./audit.ts";

export {
  check,
  compare,
  guard,
  record,
  replay,
  type CheckOptions,
  type GuardOptions,
  type PlainCheckResult,
  type PlainCheckSummary,
  type ReplayOptions,
} from "./simple.ts";

export type StepKind = "model" | "tool" | "retrieval" | "agent";
export type SideEffect = "read" | "write" | "external";
export type StepStatus = "ok" | "replayed" | "blocked" | "error";

export interface RecordedStep {
  seq: number;
  name: string;
  kind: StepKind;
  effect: SideEffect;
  status: StepStatus;
  provider?: string;
  model?: string;
  input: unknown;
  output: unknown;
  overridden: boolean;
  error?: string;
  latencyMs: number;
}

export interface RecordedRun {
  id: string;
  name: string;
  mode: "recorded" | "fork";
  parentRunId: string | null;
  forkedFromStep: number | null;
  decision: unknown;
  steps: RecordedStep[];
}

export interface StepOverride {
  output?: unknown;
  model?: string;
  input?: unknown;
}

export interface ForkOptions {
  fromStep: number | string;
  overrides?: Record<string | number, StepOverride>;
  allowSideEffects?: boolean;
  name?: string;
}

export interface ForkDiff {
  originalRunId: string;
  forkRunId: string;
  replayedSteps: number;
  blockedWrites: number;
  divergedSteps: number;
  decisionChanged: boolean;
  originalDecision: unknown;
  forkDecision: unknown;
}

export class SideEffectBlockedError extends Error {
  readonly stepName: string;
  readonly effect: SideEffect;

  constructor(stepName: string, effect: SideEffect) {
    super(
      `Blocked live ${effect} tool "${stepName}" during forked replay. Pass allowSideEffects: true or provide an override.`,
    );
    this.name = "SideEffectBlockedError";
    this.stepName = stepName;
    this.effect = effect;
  }
}

interface ReplayPlan {
  source: RecordedRun;
  forkSeq: number;
  overrides: Record<string, StepOverride>;
  allowSideEffects: boolean;
}

interface ActiveTrace {
  run: RecordedRun;
  nextSeq: number;
  replay: ReplayPlan | null;
}

const traceStorage = new AsyncLocalStorage<ActiveTrace>();

function cloneSafe<T>(value: T): T {
  try {
    return structuredClone(value);
  } catch {
    return JSON.parse(JSON.stringify(value ?? null)) as T;
  }
}

function resolveOverride(
  plan: ReplayPlan,
  seq: number,
  name: string,
): StepOverride | undefined {
  return plan.overrides[String(seq)] ?? plan.overrides[name];
}

async function runStep<T>(opts: {
  name: string;
  kind: StepKind;
  effect: SideEffect;
  provider?: string;
  model?: string;
  input: unknown;
  execute: (effectiveInput: unknown, effectiveModel?: string) => Promise<T> | T;
}): Promise<T> {
  const active = traceStorage.getStore();
  if (!active) {
    return await opts.execute(opts.input, opts.model);
  }

  const seq = active.nextSeq++;
  const started = performance.now();
  const plan = active.replay;

  // 1. Replay prefix step before fork point in 0 ms
  if (plan && seq < plan.forkSeq) {
    const prev = plan.source.steps.find((s) => s.seq === seq);
    if (prev && prev.name === opts.name) {
      const output = cloneSafe(prev.output) as T;
      active.run.steps.push({
        seq,
        name: opts.name,
        kind: opts.kind,
        effect: opts.effect,
        status: "replayed",
        provider: prev.provider ?? opts.provider,
        model: prev.model ?? opts.model,
        input: cloneSafe(prev.input),
        output,
        overridden: false,
        latencyMs: 0,
      });
      return output;
    }
  }

  // 2. Apply mock output override or input/model override at or after fork point
  const override = plan && seq >= plan.forkSeq ? resolveOverride(plan, seq, opts.name) : undefined;
  if (override && "output" in override) {
    const output = cloneSafe(override.output) as T;
    active.run.steps.push({
      seq,
      name: opts.name,
      kind: opts.kind,
      effect: opts.effect,
      status: "ok",
      provider: opts.provider,
      model: override.model ?? opts.model,
      input: cloneSafe(override.input ?? opts.input),
      output,
      overridden: true,
      latencyMs: 0,
    });
    return output;
  }

  // 3. Fail-closed side-effect guard during forked replay
  if (plan && (opts.effect === "write" || opts.effect === "external") && !plan.allowSideEffects) {
    const blocked = new SideEffectBlockedError(opts.name, opts.effect);
    active.run.steps.push({
      seq,
      name: opts.name,
      kind: opts.kind,
      effect: opts.effect,
      status: "blocked",
      provider: opts.provider,
      model: override?.model ?? opts.model,
      input: cloneSafe(override?.input ?? opts.input),
      output: null,
      overridden: Boolean(override),
      error: blocked.message,
      latencyMs: performance.now() - started,
    });
    throw blocked;
  }

  // 4. Execute live with optional model/input override
  const effectiveModel = override?.model ?? opts.model;
  const effectiveInput = override && "input" in override ? override.input : opts.input;
  try {
    const result = await opts.execute(effectiveInput, effectiveModel);
    active.run.steps.push({
      seq,
      name: opts.name,
      kind: opts.kind,
      effect: opts.effect,
      status: "ok",
      provider: opts.provider,
      model: effectiveModel,
      input: cloneSafe(effectiveInput),
      output: cloneSafe(result),
      overridden: Boolean(override),
      latencyMs: performance.now() - started,
    });
    return result;
  } catch (err) {
    active.run.steps.push({
      seq,
      name: opts.name,
      kind: opts.kind,
      effect: opts.effect,
      status: "error",
      provider: opts.provider,
      model: effectiveModel,
      input: cloneSafe(effectiveInput),
      output: null,
      overridden: Boolean(override),
      error: err instanceof Error ? err.message : String(err),
      latencyMs: performance.now() - started,
    });
    throw err;
  }
}

export interface TraceHandle {
  setDecision(decision: unknown): void;
  readonly run: RecordedRun;
}

/** Record an agent execution into an immutable local `RecordedRun`. */
export async function trace<T>(
  name: string,
  fn: (handle: TraceHandle) => Promise<T> | T,
): Promise<{ result: T; run: RecordedRun }> {
  const run: RecordedRun = {
    id: randomUUID(),
    name,
    mode: "recorded",
    parentRunId: null,
    forkedFromStep: null,
    decision: null,
    steps: [],
  };
  const active: ActiveTrace = { run, nextSeq: 0, replay: null };
  const handle: TraceHandle = {
    run,
    setDecision(decision: unknown) {
      run.decision = cloneSafe(decision);
    },
  };
  const result = await traceStorage.run(active, () => fn(handle));
  if (run.decision === null) run.decision = cloneSafe(result);
  return { result, run };
}

/**
 * Fork a recorded execution from `fromStep` with instant prefix replay and
 * fail-closed side-effect blocking (`allowSideEffects: false` by default).
 */
export async function fork<T>(
  source: RecordedRun,
  fn: (handle: TraceHandle) => Promise<T> | T,
  options: ForkOptions,
): Promise<{ result: T | undefined; run: RecordedRun; diff: ForkDiff }> {
  if (options.allowSideEffects !== undefined && typeof options.allowSideEffects !== "boolean") {
    throw new TypeError("allowSideEffects must be a boolean");
  }
  const outer = traceStorage.getStore();
  // Monotonic guard inheritance: nested forks can never escalate side-effect permission
  const allowSideEffects =
    Boolean(options.allowSideEffects) && (outer?.replay ? outer.replay.allowSideEffects : true);

  let forkSeq: number;
  if (typeof options.fromStep === "number") {
    forkSeq = options.fromStep;
  } else {
    const match = source.steps.find((s) => s.name === options.fromStep);
    if (!match) throw new Error(`Unknown step "${options.fromStep}" in run ${source.id}`);
    forkSeq = match.seq;
  }

  const normalizedOverrides: Record<string, StepOverride> = {};
  for (const [k, v] of Object.entries(options.overrides ?? {})) {
    normalizedOverrides[String(k)] = v;
  }

  const run: RecordedRun = {
    id: randomUUID(),
    name: options.name ?? `${source.name}:fork`,
    mode: "fork",
    parentRunId: source.id,
    forkedFromStep: forkSeq,
    decision: null,
    steps: [],
  };

  const active: ActiveTrace = {
    run,
    nextSeq: 0,
    replay: {
      source,
      forkSeq,
      overrides: normalizedOverrides,
      allowSideEffects,
    },
  };
  const handle: TraceHandle = {
    run,
    setDecision(decision: unknown) {
      run.decision = cloneSafe(decision);
    },
  };

  let result: T | undefined;
  let caught: unknown;
  try {
    result = await traceStorage.run(active, () => fn(handle));
    if (run.decision === null) run.decision = cloneSafe(result);
  } catch (err) {
    if (err instanceof SideEffectBlockedError) {
      caught = err;
    } else {
      throw err;
    }
  }
  void caught;

  const replayedSteps = run.steps.filter((s) => s.status === "replayed").length;
  const blockedWrites = run.steps.filter((s) => s.status === "blocked").length;
  const divergedSteps = run.steps.filter((s) => s.status !== "replayed").length;

  return {
    result,
    run,
    diff: {
      originalRunId: source.id,
      forkRunId: run.id,
      replayedSteps,
      blockedWrites,
      divergedSteps,
      decisionChanged: JSON.stringify(source.decision) !== JSON.stringify(run.decision),
      originalDecision: source.decision,
      forkDecision: run.decision,
    },
  };
}

/** Declare a traced tool with explicit `read` vs `write` side-effect semantics. */
export function defineTool<TInput, TOutput>(opts: {
  name: string;
  kind?: StepKind;
  effect?: SideEffect;
  execute: (input: TInput) => Promise<TOutput> | TOutput;
}): (input: TInput) => Promise<TOutput> {
  return (input: TInput) =>
    runStep<TOutput>({
      name: opts.name,
      kind: opts.kind ?? "tool",
      effect: opts.effect ?? "read",
      input,
      execute: (effectiveInput) => opts.execute(effectiveInput as TInput),
    });
}

type AnyRecord = Record<string, unknown>;

function wrapMethod(
  owner: AnyRecord,
  key: string,
  meta: { spanName: string; provider: ProviderId; defaultModel?: string },
): boolean {
  const original = owner[key];
  if (typeof original !== "function") return false;
  if ((original as unknown as AnyRecord).__vitrycWrapped) return true;

  const bound = (original as (...args: unknown[]) => unknown).bind(owner);
  const wrapped = async (...args: unknown[]) => {
    const first = (args[0] && typeof args[0] === "object" ? (args[0] as AnyRecord) : {}) as AnyRecord;
    const reqModel = typeof first.model === "string" ? first.model : meta.defaultModel;
    return runStep({
      name: meta.spanName,
      kind: "model",
      effect: "read",
      provider: meta.provider,
      model: reqModel,
      input: first,
      execute: (effectiveInput, effectiveModel) => {
        if (args[0] && typeof args[0] === "object") {
          const nextReq = {
            ...(effectiveInput as AnyRecord),
            ...(effectiveModel ? { model: effectiveModel } : {}),
          };
          return bound(nextReq, ...args.slice(1));
        }
        return bound(...args);
      },
    });
  };
  (wrapped as unknown as AnyRecord).__vitrycWrapped = true;
  owner[key] = wrapped;
  return true;
}

/**
 * Unified, provider-typed instrumentation for Claude, OpenAI, Gemini, HuggingFace, and Qwen.
 *
 * Choosing `provider` immediately narrows `model` autocomplete to that provider's models.
 */
export function instrument<TClient extends object>(config: InstrumentConfig<TClient>): TClient {
  const { provider, model, client, namePrefix } = config;
  if (!(provider in MODEL_CATALOG)) {
    throw new Error(`Unsupported provider "${String(provider)}"`);
  }
  const prefix = namePrefix ?? provider;
  const target = client as AnyRecord;
  let wrappedAny = false;

  // OpenAI / Qwen / HuggingFace OpenAI-compatible clients
  const chat = target.chat as AnyRecord | undefined;
  const completions = chat?.completions as AnyRecord | undefined;
  if (completions) {
    wrappedAny =
      wrapMethod(completions, "create", {
        spanName: `${prefix}.chat.completions`,
        provider,
        defaultModel: model,
      }) || wrappedAny;
  }
  const responses = target.responses as AnyRecord | undefined;
  if (responses) {
    wrappedAny =
      wrapMethod(responses, "create", {
        spanName: `${prefix}.responses`,
        provider,
        defaultModel: model,
      }) || wrappedAny;
  }

  // Anthropic / Claude
  const messages = target.messages as AnyRecord | undefined;
  if (messages) {
    wrappedAny =
      wrapMethod(messages, "create", {
        spanName: `${prefix}.messages`,
        provider,
        defaultModel: model,
      }) || wrappedAny;
  }

  // Google Gemini (@google/genai)
  const models = target.models as AnyRecord | undefined;
  if (models) {
    wrappedAny =
      wrapMethod(models, "generateContent", {
        spanName: `${prefix}.models.generateContent`,
        provider,
        defaultModel: model,
      }) || wrappedAny;
  }
  if (typeof target.generateContent === "function") {
    wrappedAny =
      wrapMethod(target, "generateContent", {
        spanName: `${prefix}.generateContent`,
        provider,
        defaultModel: model,
      }) || wrappedAny;
  }

  // HuggingFace InferenceClient
  if (typeof target.chatCompletion === "function") {
    wrappedAny =
      wrapMethod(target, "chatCompletion", {
        spanName: `${prefix}.chatCompletion`,
        provider,
        defaultModel: model,
      }) || wrappedAny;
  }
  if (typeof target.textGeneration === "function") {
    wrappedAny =
      wrapMethod(target, "textGeneration", {
        spanName: `${prefix}.textGeneration`,
        provider,
        defaultModel: model,
      }) || wrappedAny;
  }

  // DashScope / Qwen native client
  if (typeof target.call === "function") {
    wrappedAny =
      wrapMethod(target, "call", {
        spanName: `${prefix}.call`,
        provider,
        defaultModel: model,
      }) || wrappedAny;
  }

  if (!wrappedAny) {
    throw new TypeError(`Could not find a known inference method to instrument for provider "${provider}"`);
  }
  return client;
}

/**
 * Drop-in Vercel AI SDK `LanguageModelMiddleware` for `wrapLanguageModel({ model, middleware })`.
 *
 * Works with zero runtime dependency on `ai`; records every `doGenerate` / `doStream` call
 * into the active Vitryc `trace()` session and enables instant prefix replay during `fork()`.
 */
export function vitrycMiddleware<P extends ProviderId = ProviderId>(opts?: {
  name?: string;
  provider?: P;
  model?: ModelFor<P>;
}) {
  const spanName = opts?.name ?? (opts?.provider ? `${opts.provider}.generate` : "ai.generate");
  return {
    wrapGenerate: async <TResult>({
      doGenerate,
      params,
      model,
    }: {
      doGenerate: () => Promise<TResult>;
      params: unknown;
      model?: { modelId?: string; provider?: string };
    }): Promise<TResult> =>
      runStep<TResult>({
        name: spanName,
        kind: "model",
        effect: "read",
        provider: opts?.provider ?? model?.provider,
        model: opts?.model ?? model?.modelId,
        input: params,
        execute: () => doGenerate(),
      }),
    wrapStream: async <TResult>({
      doStream,
      params,
      model,
    }: {
      doStream: () => Promise<TResult>;
      params: unknown;
      model?: { modelId?: string; provider?: string };
    }): Promise<TResult> =>
      runStep<TResult>({
        name: `${spanName}.stream`,
        kind: "model",
        effect: "read",
        provider: opts?.provider ?? model?.provider,
        model: opts?.model ?? model?.modelId,
        input: params,
        execute: () => doStream(),
      }),
  };
}

export type EnforceMode = "block" | "deny" | "alert";

export interface PolicyVerdict {
  status: "clear" | "violation" | "unknown";
  failed?: string[];
  missing?: string[];
}

export interface PolicyDenial {
  blocked: true;
  status: "violation" | "unknown";
  tool: string;
  failed: string[];
  missing: string[];
  reason: string;
}

export type ContextSource = Record<string, unknown> | (() => Record<string, unknown>);
export type OnDenyHook = (toolName: string, denial: PolicyDenial) => unknown;

export interface PolicyLike {
  evaluate: (facts: Record<string, unknown>) => PolicyVerdict;
}

function formatDenialReason(toolName: string, verdict: PolicyVerdict): string {
  const detail = verdict.failed?.length
    ? `failed rules: ${verdict.failed.join(", ")}`
    : verdict.missing?.length
      ? `missing facts: ${verdict.missing.join(", ")}`
      : verdict.status;
  return `Policy ${verdict.status} before "${toolName}": ${detail}`;
}

export class PolicyViolationError extends Error {
  readonly toolName: string;
  readonly verdict: PolicyVerdict;

  constructor(toolName: string, verdict: PolicyVerdict) {
    super(formatDenialReason(toolName, verdict));
    this.name = "PolicyViolationError";
    this.toolName = toolName;
    this.verdict = verdict;
  }
}

export interface VitrycDefaults {
  enforce?: EnforceMode | Record<string, EnforceMode>;
  context?: ContextSource;
  onDeny?: OnDenyHook;
  onEvent?: (event: Record<string, unknown>) => void;
}

let defaultConfig: VitrycDefaults = {};

/** Configure app-wide `@vitryc/sdk` defaults once at startup (overridable per `wrap()` call). */
export function configure(cfg: VitrycDefaults): VitrycDefaults {
  defaultConfig = { ...defaultConfig, ...cfg };
  return { ...defaultConfig };
}

/** Reset global `configure()` defaults (useful in tests). */
export function resetConfig(): void {
  defaultConfig = {};
}

export interface WrapOptions {
  effect?: SideEffect;
  effects?: Record<string, SideEffect>;
  read?: string | string[];
  write?: string | string[];
  external?: string | string[];
  /** Fail-closed default: unmatched tools default to "write" (blocked in fork replay) unless overridden. */
  defaultEffect?: SideEffect;
  /** Optional deterministic policy (CompiledPolicy, shorthand dict, or { toolPattern: Policy }). */
  policy?: PolicyLike | PolicyShorthand | Record<string, PolicyLike>;
  /** "block" (throws), "deny" (returns structured refusal to LLM), "alert" (shadow), or per-tool map. */
  enforce?: EnforceMode | Record<string, EnforceMode>;
  /** Optional fact extractor; defaults to untrusted tool args < authoritative reads < trusted context. */
  facts?: (...args: unknown[]) => Record<string, unknown>;
  /** Unspoofable server-side context (e.g. actor role, tenantId, environment). */
  context?: ContextSource;
  /** Optional hook called on blocked/denied writes (e.g. HITL Slack approval queue). */
  onDeny?: OnDenyHook;
  /** Optional sink callback receiving policy verdicts and alerts. */
  onEvent?: (event: Record<string, unknown>) => void;
}

function matchGlob(name: string, patterns?: string | string[]): boolean {
  if (!patterns) return false;
  const list = Array.isArray(patterns) ? patterns : [patterns];
  return list.some((pat) => {
    if (pat === name) return true;
    const escaped = pat.replace(/[.+^${}()|[\]\\]/g, "\\$&").replace(/\*/g, ".*").replace(/\?/g, ".");
    return new RegExp(`^${escaped}$`).test(name);
  });
}

function resolveTsEffect(name: string, opts: WrapOptions = {}): SideEffect {
  if (opts.effect) return opts.effect;
  if (opts.effects?.[name]) return opts.effects[name];
  if (matchGlob(name, opts.write)) return "write";
  if (matchGlob(name, opts.external)) return "external";
  if (matchGlob(name, opts.read)) return "read";
  return opts.defaultEffect ?? "write";
}

function resolveTsPolicy(
  name: string,
  pol?: PolicyLike | PolicyShorthand | Record<string, PolicyLike>,
): PolicyLike | undefined {
  if (!pol) return undefined;
  if (typeof (pol as PolicyLike).evaluate === "function") return pol as PolicyLike;
  const entries = Object.entries(pol);
  if (!entries.length) return undefined;
  const isToolMap = entries.every(([, v]) => v && typeof (v as PolicyLike).evaluate === "function");
  if (!isToolMap) {
    return coercePolicy(pol as PolicyShorthand);
  }
  const map = pol as Record<string, PolicyLike>;
  if (map[name]) return map[name];
  for (const [pat, item] of Object.entries(map)) {
    if (matchGlob(name, pat)) return item;
  }
  return undefined;
}

function resolveTsEnforce(name: string, enforce?: EnforceMode | Record<string, EnforceMode>): EnforceMode {
  if (!enforce) return "block";
  if (typeof enforce === "string") return enforce;
  if (enforce[name]) return enforce[name]!;
  for (const [pat, mode] of Object.entries(enforce)) {
    if (matchGlob(name, pat)) return mode;
  }
  return "block";
}

function evalTsContext(source?: ContextSource): Record<string, unknown> {
  if (!source) return {};
  return typeof source === "function" ? source() : source;
}

function extractTsFacts(args: unknown[], contextSources: ContextSource[]): Record<string, unknown> {
  const merged: Record<string, unknown> = {};
  // 1. Lowest trust: LLM-supplied write tool arguments
  for (const arg of args) {
    if (arg && typeof arg === "object" && !Array.isArray(arg)) {
      Object.assign(merged, arg as Record<string, unknown>);
    }
  }
  // 2. Authoritative upstream read outputs (cannot be spoofed by write args)
  const active = traceStorage.getStore();
  if (active) {
    for (const step of active.run.steps) {
      if (step.effect === "read" && step.output && typeof step.output === "object" && !Array.isArray(step.output)) {
        Object.assign(merged, step.output as Record<string, unknown>);
      }
    }
  }
  // 3. Highest trust: server-side trusted context
  for (const src of contextSources) {
    Object.assign(merged, evalTsContext(src));
  }
  return merged;
}

function executeWithPolicy<T>(
  name: string,
  effect: SideEffect,
  args: unknown[],
  opts: WrapOptions,
  fn: () => Promise<T> | T,
): Promise<T> | T {
  const activePolicy = effect === "read" ? undefined : resolveTsPolicy(name, opts.policy);
  if (activePolicy) {
    const enforce = resolveTsEnforce(name, opts.enforce ?? defaultConfig.enforce);
    const contextSources: ContextSource[] = [];
    if (defaultConfig.context) contextSources.push(defaultConfig.context);
    if (opts.context) contextSources.push(opts.context);
    const facts = opts.facts
      ? { ...opts.facts(...args), ...Object.assign({}, ...contextSources.map(evalTsContext)) }
      : extractTsFacts(args, contextSources);
    const verdict = activePolicy.evaluate(facts);
    const onEvent = opts.onEvent ?? defaultConfig.onEvent;
    onEvent?.({
      type: `policy.${verdict.status}`,
      name,
      status: verdict.status !== "clear" && (enforce === "block" || enforce === "deny") ? "blocked" : verdict.status,
      evidence_status: verdict.status,
      enforce,
      failed: verdict.failed ?? [],
      missing: verdict.missing ?? [],
    });
    if (verdict.status !== "clear" && (enforce === "block" || enforce === "deny")) {
      const denial: PolicyDenial = {
        blocked: true,
        status: verdict.status,
        tool: name,
        failed: verdict.failed ?? [],
        missing: verdict.missing ?? [],
        reason: formatDenialReason(name, verdict),
      };
      const onDeny = opts.onDeny ?? defaultConfig.onDeny;
      const hookResult = onDeny?.(name, denial);
      if (enforce === "deny") {
        return (hookResult !== undefined ? hookResult : denial) as unknown as T;
      }
      throw new PolicyViolationError(name, verdict);
    }
  }
  return fn();
}

/**
 * Create a scoped Vitryc client with pre-bound defaults (zero module globals for DI / multi-tenant apps).
 */
export function createVitryc(defaults: VitrycDefaults) {
  return {
    wrap<T>(target: T, opts: WrapOptions = {}): T {
      const mergedContext: ContextSource | undefined =
        defaults.context && opts.context
          ? () => ({ ...evalTsContext(defaults.context), ...evalTsContext(opts.context) })
          : opts.context ?? defaults.context;
      return wrap(target, {
        ...defaults,
        ...opts,
        context: mergedContext,
      });
    },
    trace,
    fork,
  };
}

/**
 * 1-line drop-in wrapper for Vercel AI SDK tool maps, tool arrays, or functions.
 * Unmatched tools default fail-closed ("write") unless matched by `read` or `defaultEffect: "read"`.
 * Pass `policy` + `enforce: "block" | "alert"` to evaluate deterministic rules before live writes run.
 */
export function wrap<T>(target: T, opts: WrapOptions = {}): T {
  if (typeof target === "function") {
    const fn = target as (...args: unknown[]) => unknown;
    const name = fn.name || "wrapped_fn";
    const effect = resolveTsEffect(name, opts);
    return ((...args: unknown[]) =>
      runStep({
        name,
        kind: effect === "read" ? "retrieval" : "tool",
        effect,
        input: args.length === 1 ? args[0] : args,
        execute: () => executeWithPolicy(name, effect, args, opts, () => fn(...args)),
      })) as unknown as T;
  }

  if (Array.isArray(target)) {
    return target.map((item) => wrap(item, opts)) as unknown as T;
  }

  if (target && typeof target === "object") {
    const rec = target as Record<string, unknown>;
    if (typeof rec.execute === "function") {
      const name = typeof rec.name === "string" ? rec.name : "tool";
      const effect = resolveTsEffect(name, opts);
      const origExec = rec.execute as (...args: unknown[]) => unknown;
      return {
        ...rec,
        execute: (...args: unknown[]) =>
          runStep({
            name,
            kind: effect === "read" ? "retrieval" : "tool",
            effect,
            input: args.length === 1 ? args[0] : args,
            execute: () => executeWithPolicy(name, effect, args, opts, () => origExec.apply(rec, args)),
          }),
      } as unknown as T;
    }
    const out: Record<string, unknown> = {};
    for (const [key, value] of Object.entries(rec)) {
      if (typeof value === "function") {
        const effect = resolveTsEffect(key, opts);
        const fn = value as (...args: unknown[]) => unknown;
        out[key] = (...args: unknown[]) =>
          runStep({
            name: key,
            kind: effect === "read" ? "retrieval" : "tool",
            effect,
            input: args.length === 1 ? args[0] : args,
            execute: () => executeWithPolicy(key, effect, args, opts, () => fn(...args)),
          });
      } else if (value && typeof value === "object" && typeof (value as Record<string, unknown>).execute === "function") {
        const toolObj = value as Record<string, unknown>;
        const effect = resolveTsEffect(key, opts);
        const origExec = toolObj.execute as (...args: unknown[]) => unknown;
        out[key] = {
          ...toolObj,
          execute: (...args: unknown[]) =>
            runStep({
              name: key,
              kind: effect === "read" ? "retrieval" : "tool",
              effect,
              input: args.length === 1 ? args[0] : args,
              execute: () =>
                executeWithPolicy(key, effect, args, opts, () => origExec.apply(toolObj, args)),
            }),
        };
      } else {
        out[key] = value;
      }
    }
    return out as T;
  }

  return target;
}
