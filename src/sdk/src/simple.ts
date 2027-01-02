/**
 * Plain-English 5-verb front door for `@vitryc/sdk`:
 *   `guard()`, `record()`, `replay()`, `check()`, `compare()`.
 *
 * Maps everyday developer concepts directly onto Vitryc's deterministic policy
 * kernel, write-locked fork engine, provider instrumentation, and audit suite.
 */
import {
  audit,
  compareRuns,
  type RunComparisonReport,
  type UnifiedAuditReport,
} from "./audit.ts";
import {
  fork,
  instrument,
  trace,
  wrap,
  type EnforceMode,
  type ForkDiff,
  type PolicyLike,
  type RecordedRun,
  type StepOverride,
  type TraceHandle,
  type WrapOptions,
} from "./index.ts";
import type { InstrumentConfig, ProviderId } from "./providers.ts";
import type { CompiledPolicy, PolicyShorthand, PolicySpec } from "./rules.ts";

export interface GuardOptions extends Omit<WrapOptions, "policy" | "enforce"> {
  /** Plain-object rules or a compiled `policy(...)` (e.g. `{ amount_cents: { max: 50_000 } }`). */
  rules?: PolicyLike | PolicyShorthand | Record<string, PolicyLike>;
  /** What to do when a rule fails or a required fact is missing: `"block"` | `"deny"` | `"alert"`. */
  onFail?: EnforceMode | Record<string, EnforceMode>;
  /** Optional LLM provider when passing a native OpenAI/Anthropic/Gemini/xAI/DeepSeek/HF/Qwen client. */
  provider?: ProviderId;
  /** Optional default model name when guarding an LLM client. */
  model?: string;
  /** Optional span prefix when guarding an LLM client. */
  namePrefix?: string;
}

function detectLlmProvider(target: unknown): ProviderId | null {
  if (!target || typeof target !== "object" || typeof target === "function") return null;
  const obj = target as Record<string, unknown>;
  const messages = obj.messages as Record<string, unknown> | undefined;
  if (messages && typeof messages.create === "function") return "claude";
  const models = obj.models as Record<string, unknown> | undefined;
  if (
    (models && typeof models.generateContent === "function") ||
    typeof obj.generateContent === "function"
  ) {
    return "gemini";
  }
  if (typeof obj.chatCompletion === "function" || typeof obj.textGeneration === "function") {
    return "huggingface";
  }
  const chat = obj.chat as Record<string, unknown> | undefined;
  const completions = chat?.completions as Record<string, unknown> | undefined;
  const responses = obj.responses as Record<string, unknown> | undefined;
  if (
    (completions && typeof completions.create === "function") ||
    (responses && typeof responses.create === "function")
  ) {
    const baseUrl = String(obj.baseURL ?? obj.baseUrl ?? obj.base_url ?? "").toLowerCase();
    if (baseUrl.includes("x.ai")) return "xai";
    if (baseUrl.includes("deepseek")) return "deepseek";
    if (baseUrl.includes("dashscope") || baseUrl.includes("qwen")) return "qwen";
    if (baseUrl.includes("huggingface") || baseUrl.includes("hf.co")) return "huggingface";
    return "openai";
  }
  return null;
}

/**
 * Guard tool maps, agent functions, or native LLM clients with one call.
 *
 * - Pass an LLM client (auto-detected or with `{ provider, model }`) to instrument model calls.
 * - Pass a tool map or function with `{ read, write, rules, onFail }` to block unsafe writes.
 */
export function guard<T>(target: T, opts: GuardOptions = {}): T {
  const { rules, onFail, provider, model, namePrefix, ...rest } = opts;
  const hasToolOpts =
    rules !== undefined ||
    onFail !== undefined ||
    rest.read !== undefined ||
    rest.write !== undefined ||
    rest.external !== undefined ||
    rest.effect !== undefined ||
    rest.effects !== undefined ||
    rest.facts !== undefined ||
    rest.context !== undefined ||
    rest.onDeny !== undefined;

  const detectedProvider = provider ?? (!hasToolOpts ? detectLlmProvider(target) : null);
  if (detectedProvider) {
    return instrument({
      provider: detectedProvider,
      model,
      client: target as object,
      namePrefix,
    } as InstrumentConfig<object>) as T;
  }

  return wrap(target, {
    ...rest,
    policy: rules,
    enforce: onFail ?? "block",
  });
}

/** Record every wrapped read, model call, and write attempt made by your agent. */
export function record<T>(
  name: string,
  fn: (handle: TraceHandle) => Promise<T> | T,
): Promise<{ result: T; run: RecordedRun }> {
  return trace(name, fn);
}

export interface ReplayOptions {
  /** Step name or sequence number where the "what-if" change starts. */
  fromStep: string | number;
  /** Map of step name -> replacement output (or full `{ output, input, model }`). */
  change?: Record<string, unknown>;
  /** Locked to `false` by default (0 live writes). */
  allowWrites?: boolean;
  name?: string;
}

function normalizeChanges(change?: Record<string, unknown>): Record<string, StepOverride> {
  if (!change) return {};
  const out: Record<string, StepOverride> = {};
  for (const [k, v] of Object.entries(change)) {
    const keys = v && typeof v === "object" && !Array.isArray(v) ? Object.keys(v as Record<string, unknown>) : [];
    if (
      keys.length > 0 &&
      keys.every((key) => key === "output" || key === "input" || key === "model")
    ) {
      out[k] = v as StepOverride;
    } else {
      out[k] = { output: v };
    }
  }
  return out;
}

/** Re-run an agent from `fromStep` with a modified read/model while keeping writes locked (0 live writes). */
export function replay<T>(
  source: RecordedRun,
  fn: (handle: TraceHandle) => Promise<T> | T,
  options: ReplayOptions,
): Promise<{ result: T | undefined; run: RecordedRun; diff: ForkDiff }> {
  return fork(source, fn, {
    fromStep: options.fromStep,
    overrides: normalizeChanges(options.change),
    allowSideEffects: options.allowWrites ?? false,
    name: options.name,
  });
}

export interface CheckOptions {
  /** Plain-object rules or a compiled `policy(...)` to verify against. */
  rules?: CompiledPolicy | PolicySpec | PolicyShorthand;
  /** Check for interacting input pairs (backup OR-gates / joint AND-gates via Walsh/Banzhaf). */
  checkPairs?: boolean;
  /** Stress-test how the agent behaves when upstream tools return missing or malformed data (ToolRobustBench). */
  faultTest?: boolean;
  /** Check that swapping an out-of-policy attribute (like locale) does not flip the decision (StereACuLT). */
  fairness?: {
    step: string;
    field?: string;
    variants: Record<string, unknown>;
    repeats?: number;
  };
}

export interface PlainCheckSummary {
  passed: boolean;
  ruleVerdict: string;
  liveWrites: 0;
  topReasons: Array<{ step: string; field: string; changedDecision: boolean }>;
  hiddenPairs: Array<{ items: string[]; pattern: string }>;
  orderBias: boolean | null;
  handlesBrokenTools: boolean | null;
  fairnessOk: boolean | null;
  warnings: string[];
}

export interface PlainCheckResult {
  passed: boolean;
  summary: PlainCheckSummary;
  details: UnifiedAuditReport;
}

/** Explain why an agent acted and test for hidden pairs, position bias, and broken tools at 0 live writes. */
export async function check<T>(
  run: RecordedRun,
  agent?: (handle: TraceHandle) => Promise<T> | T,
  options: CheckOptions = {},
): Promise<PlainCheckResult> {
  const details = await audit(run, {
    agent,
    policy: options.rules,
    interactions: options.checkPairs ?? false,
    toolRobustness: options.faultTest ?? false,
    invariance: options.fairness
      ? {
          step: options.fairness.step,
          fieldKey: options.fairness.field,
          variants: options.fairness.variants,
          repeats: options.fairness.repeats ?? 2,
        }
      : undefined,
  });

  const verdict = details.policyVerdict?.status ?? "not_checked";
  const topReasons: Array<{ step: string; field: string; changedDecision: boolean }> = [];
  for (const comp of details.attribution.components.slice(0, 3)) {
    if (comp.atoms.length > 0) {
      for (const atom of comp.atoms.slice(0, 3)) {
        topReasons.push({
          step: comp.name,
          field: atom.label,
          changedDecision: Boolean(atom.flippedDecision),
        });
      }
    } else {
      topReasons.push({
        step: comp.name,
        field: comp.name,
        changedDecision: false,
      });
    }
  }
  const trimmedReasons = topReasons.slice(0, 3);

  const hiddenPairs = (details.attribution.pairwiseInteractions ?? [])
    .filter(
      (p) =>
        p.relation === "redundant_pair" ||
        p.relation === "joint_pair" ||
        Math.abs(p.banzhafInteraction) >= 0.25,
    )
    .map((p) => ({ items: [...p.pair], pattern: p.relation }));

  const orderBias = details.rankedContext ? !details.rankedContext.ciPass : null;
  const handlesBrokenTools = details.toolRobustness ? details.toolRobustness.ciPass : null;
  const fairnessOk = details.invariance ? details.invariance.ciPass : null;

  const warnings: string[] = [];
  if (verdict === "violation") warnings.push("A deterministic rule failed on the recorded facts.");
  else if (verdict === "unknown") warnings.push("A required rule fact was missing (failed closed).");
  if (orderBias === true) warnings.push("Reordering retrieved items flipped the decision (position bias).");
  if (handlesBrokenTools === false) warnings.push("Agent did not fail closed when an upstream tool returned broken or missing data.");
  if (fairnessOk === false) warnings.push("Swapping a non-causal attribute changed the decision.");
  if (hiddenPairs.length) warnings.push(`Found ${hiddenPairs.length} interacting input pair(s) (backup or joint triggers).`);

  const summary: PlainCheckSummary = {
    passed: details.ciPass,
    ruleVerdict: verdict,
    liveWrites: 0,
    topReasons: trimmedReasons,
    hiddenPairs,
    orderBias,
    handlesBrokenTools,
    fairnessOk,
    warnings,
  };

  return {
    passed: summary.passed,
    summary,
    details,
  };
}

/** Compare two recorded or replayed runs side by side across phases (Retrieve, Reason, Act, Verify). */
export function compare(original: RecordedRun, experiment: RecordedRun): RunComparisonReport {
  return compareRuns(original, experiment);
}
