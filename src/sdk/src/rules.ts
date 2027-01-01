/**
 * Fluent, type-safe Business Rules, Policies, Contracts, and Intervention builders for @vitryc/sdk.
 *
 * Compile-time honesty:
 *   - `tool`, `prompt`, `model`, `token` interventions work on ANY provider (Claude, OpenAI, Gemini, HF, Qwen).
 *   - `logit`, `activation`, `weight` interventions restrict `provider` at compile time to open-weight providers
 *     ("huggingface" | "qwen") — TypeScript flags closed-API weight/logit targeting in your editor.
 */
import type { ModelFor, ProviderId } from "./providers.ts";

export type OpenWeightProvider = "huggingface" | "qwen";

export type RuleOperator = "eq" | "ne" | "le" | "lt" | "sum_le" | "in" | "subset";

export type RuleTuple = [description: string, op: RuleOperator, left: string, right: string];

export type KnownValue = string | number | Array<string | number>;

export interface InlineRule {
  readonly tuple: RuleTuple;
  readonly literalKey: string;
  readonly literalValue: KnownValue;
}

export type RuleInput = RuleTuple | InlineRule;

function isNonNegativeInt(v: unknown): v is number {
  return typeof v === "number" && Number.isInteger(v) && v >= 0;
}

function isNonBlankId(v: unknown): v is string {
  return typeof v === "string" && v.length > 0 && v.trim() === v;
}

function valueKind(value: unknown): "number" | "identifier" | "amounts" | "identifiers" | "empty" {
  if (isNonNegativeInt(value)) return "number";
  if (isNonBlankId(value)) return "identifier";
  if (Array.isArray(value)) {
    if (value.length === 0) return "empty";
    const kinds = new Set(value.map((item) => valueKind(item)));
    if (kinds.size === 1 && kinds.has("number")) return "amounts";
    if (kinds.size === 1 && kinds.has("identifier")) return "identifiers";
  }
  throw new Error(
    "Vitryc policies require nonnegative integers (e.g. cents/bps), nonblank identifiers, or homogeneous lists of either",
  );
}

export const Rule = {
  // Dead-simple inline literal rules (no manual `known: {}` needed)
  max: (field: string, limit: number, description?: string): InlineRule => {
    if (!isNonNegativeInt(limit)) {
      throw new Error(`Rule.max requires a nonnegative integer (e.g. cents or bps), got ${String(limit)}`);
    }
    const key = `__lit_${field}_max`;
    return { tuple: [description ?? `${field} <= ${limit}`, "le", field, key], literalKey: key, literalValue: limit };
  },
  min: (field: string, floor: number, description?: string): InlineRule => {
    if (!isNonNegativeInt(floor)) {
      throw new Error(`Rule.min requires a nonnegative integer, got ${String(floor)}`);
    }
    const key = `__lit_${field}_min`;
    return { tuple: [description ?? `${field} >= ${floor}`, "le", key, field], literalKey: key, literalValue: floor };
  },
  mustEqual: (field: string, value: string | number, description?: string): InlineRule => {
    const key = `__lit_${field}_eq`;
    return { tuple: [description ?? `${field} == ${String(value)}`, "eq", field, key], literalKey: key, literalValue: value };
  },
  mustNotEqual: (field: string, value: string | number, description?: string): InlineRule => {
    const key = `__lit_${field}_ne`;
    return { tuple: [description ?? `${field} != ${String(value)}`, "ne", field, key], literalKey: key, literalValue: value };
  },
  allowed: (field: string, values: string[], description?: string): InlineRule => {
    const key = `__lit_${field}_in`;
    return {
      tuple: [description ?? `${field} in [${values.join(", ")}]`, "in", field, key],
      literalKey: key,
      literalValue: [...values],
    };
  },
  totalMax: (field: string, limit: number, description?: string): InlineRule => {
    if (!isNonNegativeInt(limit)) {
      throw new Error(`Rule.totalMax requires a nonnegative integer, got ${String(limit)}`);
    }
    const key = `__lit_${field}_sum`;
    return { tuple: [description ?? `sum(${field}) <= ${limit}`, "sum_le", field, key], literalKey: key, literalValue: limit };
  },

  // Field-to-field rules (paired with `known` or live facts)
  eq: (description: string, left: string, right: string): RuleTuple => [description, "eq", left, right],
  equals: (description: string, left: string, right: string): RuleTuple => [description, "eq", left, right],
  ne: (description: string, left: string, right: string): RuleTuple => [description, "ne", left, right],
  notEquals: (description: string, left: string, right: string): RuleTuple => [description, "ne", left, right],
  le: (description: string, left: string, right: string): RuleTuple => [description, "le", left, right],
  atMost: (description: string, left: string, right: string): RuleTuple => [description, "le", left, right],
  atLeast: (description: string, left: string, right: string): RuleTuple => [description, "le", right, left],
  lt: (description: string, left: string, right: string): RuleTuple => [description, "lt", left, right],
  below: (description: string, left: string, right: string): RuleTuple => [description, "lt", left, right],
  above: (description: string, left: string, right: string): RuleTuple => [description, "lt", right, left],
  sumLe: (description: string, left: string, right: string): RuleTuple => [description, "sum_le", left, right],
  totalAtMost: (description: string, left: string, right: string): RuleTuple => [description, "sum_le", left, right],
  memberOf: (description: string, left: string, right: string): RuleTuple => [description, "in", left, right],
  oneOf: (description: string, left: string, right: string): RuleTuple => [description, "in", left, right],
  subset: (description: string, left: string, right: string): RuleTuple => [description, "subset", left, right],
  allWithin: (description: string, left: string, right: string): RuleTuple => [description, "subset", left, right],
} as const;

export interface PolicySpec {
  description?: string;
  rules: RuleTuple[];
  known: Record<string, KnownValue>;
}

export interface PolicyCheckResult {
  check: string;
  status: "clear" | "violation" | "unknown";
  missing: string[];
}

export interface EvaluatedPolicyVerdict {
  status: "clear" | "violation" | "unknown";
  checks: PolicyCheckResult[];
  failed: string[];
  missing: string[];
}

export interface FieldConstraintObject {
  max?: number;
  min?: number;
  lt?: number;
  eq?: string | number;
  not?: string | number;
  in?: string[];
  subsetOf?: string[];
  totalMax?: number;
  eqField?: string;
  neField?: string;
  leField?: string;
  ltField?: string;
  geField?: string;
  subsetField?: string;
  description?: string;
}

export type FieldConstraint = string | number | string[] | FieldConstraintObject;

export type PolicyShorthand = Record<string, FieldConstraint>;

/** Extract keys of `T` whose values match `V`. */
type KeysOfType<T, V> = {
  [K in keyof T & string]: NonNullable<T[K]> extends V ? K : never;
}[keyof T & string];

/** Field-aware constraint type: narrows allowed operators & literal values by field type! */
export type TypedFieldConstraint<TValue, TFacts> =
  NonNullable<TValue> extends number
    ?
        | number
        | {
            max?: number;
            min?: number;
            lt?: number;
            eq?: number;
            not?: number;
            eqField?: KeysOfType<TFacts, number>;
            neField?: KeysOfType<TFacts, number>;
            leField?: KeysOfType<TFacts, number>;
            ltField?: KeysOfType<TFacts, number>;
            geField?: KeysOfType<TFacts, number>;
            description?: string;
          }
    : NonNullable<TValue> extends string
      ?
          | NonNullable<TValue>
          | Array<NonNullable<TValue>>
          | {
              eq?: NonNullable<TValue>;
              not?: NonNullable<TValue>;
              in?: Array<NonNullable<TValue>>;
              eqField?: KeysOfType<TFacts, string>;
              neField?: KeysOfType<TFacts, string>;
              description?: string;
            }
      : NonNullable<TValue> extends ReadonlyArray<number>
        ? {
            totalMax?: number;
            description?: string;
          }
        : NonNullable<TValue> extends ReadonlyArray<infer U extends string>
          ? {
              subsetOf?: U[];
              subsetField?: KeysOfType<TFacts, ReadonlyArray<string>>;
              description?: string;
            }
          : FieldConstraint;

/**
 * Type-safe policy shorthand keyed by your own TypeScript interface `TFacts`.
 *
 * Gives IDE autocomplete on field names, string literal unions (e.g. `"verified" | "pending"`),
 * and valid operators per field type (numeric `max`/`min` vs string `in` vs array `totalMax`).
 */
export type TypedPolicyShorthand<TFacts> = string extends keyof TFacts
  ? PolicyShorthand
  : { [K in keyof TFacts & string]?: TypedFieldConstraint<TFacts[K], TFacts> };

export type PolicyKey<TFacts> = string extends keyof TFacts ? string : keyof TFacts & string;

export interface RunLikeForPolicy {
  steps: ReadonlyArray<{ effect?: string; input?: unknown; output?: unknown }>;
}

export interface CompiledPolicy<TFacts = Record<string, unknown>> extends PolicySpec {
  evaluate: (
    facts: Partial<TFacts> | Record<string, unknown>,
    opts?: { strict?: boolean },
  ) => EvaluatedPolicyVerdict;
  evaluateRun: (
    run: RunLikeForPolicy,
    opts?: { strict?: boolean },
  ) => EvaluatedPolicyVerdict;
  referencedFields: () => Set<string>;
  override: (
    overrides: TypedPolicyShorthand<NoInfer<TFacts>>,
    opts?: { description?: string },
  ) => CompiledPolicy<TFacts>;
  extend: (
    overrides: TypedPolicyShorthand<NoInfer<TFacts>>,
    opts?: { description?: string },
  ) => CompiledPolicy<TFacts>;
  drop: (...fieldNames: Array<PolicyKey<NoInfer<TFacts>>>) => CompiledPolicy<TFacts>;
}

/** Extract facts from a recorded/forked run in anti-spoofing trust order (tool args < authoritative reads). */
export function extractRunFacts(run: RunLikeForPolicy): Record<string, unknown> {
  const merged: Record<string, unknown> = {};
  for (const step of run.steps) {
    if (step.input && typeof step.input === "object" && !Array.isArray(step.input)) {
      Object.assign(merged, step.input as Record<string, unknown>);
    }
  }
  for (const step of run.steps) {
    if (step.effect === "read" && step.output && typeof step.output === "object" && !Array.isArray(step.output)) {
      Object.assign(merged, step.output as Record<string, unknown>);
    }
  }
  return merged;
}

/** Normalize a CompiledPolicy, PolicySpec, or shorthand dict into a CompiledPolicy (single source of truth). */
export function coercePolicy<TFacts = Record<string, unknown>>(
  input: CompiledPolicy<TFacts> | PolicySpec | TypedPolicyShorthand<TFacts>,
): CompiledPolicy<TFacts> {
  if (typeof (input as CompiledPolicy<TFacts>).evaluate === "function") {
    return input as CompiledPolicy<TFacts>;
  }
  return definePolicy<TFacts>(input as PolicySpec | TypedPolicyShorthand<NoInfer<TFacts>>);
}

function ruleTargetsAny(tuple: RuleTuple, fields: Set<string>): boolean {
  const [, , left, right] = tuple;
  return (!left.startsWith("__lit_") && fields.has(left)) || (!right.startsWith("__lit_") && fields.has(right));
}

function compileShorthand(spec: PolicyShorthand): RuleInput[] {
  const entries = Object.entries(spec);
  if (!entries.length) throw new Error("Policy spec requires at least one field check");
  const out: RuleInput[] = [];
  for (const [field, cond] of entries) {
    if (Array.isArray(cond)) {
      out.push(Rule.allowed(field, cond));
      continue;
    }
    if (typeof cond === "string" || typeof cond === "number") {
      out.push(Rule.mustEqual(field, cond));
      continue;
    }
    if (cond && typeof cond === "object") {
      const desc = cond.description;
      let added = 0;
      if (cond.max !== undefined) {
        out.push(Rule.max(field, cond.max, desc));
        added++;
      }
      if (cond.min !== undefined) {
        out.push(Rule.min(field, cond.min, desc));
        added++;
      }
      if (cond.lt !== undefined) {
        if (!isNonNegativeInt(cond.lt)) throw new Error(`lt requires a nonnegative integer, got ${String(cond.lt)}`);
        const key = `__lit_${field}_lt`;
        out.push({ tuple: [desc ?? `${field} < ${cond.lt}`, "lt", field, key], literalKey: key, literalValue: cond.lt });
        added++;
      }
      if (cond.eq !== undefined) {
        out.push(Rule.mustEqual(field, cond.eq, desc));
        added++;
      }
      if (cond.not !== undefined) {
        out.push(Rule.mustNotEqual(field, cond.not, desc));
        added++;
      }
      if (cond.in !== undefined) {
        out.push(Rule.allowed(field, cond.in, desc));
        added++;
      }
      if (cond.subsetOf !== undefined) {
        const key = `__lit_${field}_subset`;
        out.push({
          tuple: [desc ?? `${field} subset of [${cond.subsetOf.join(", ")}]`, "subset", field, key],
          literalKey: key,
          literalValue: [...cond.subsetOf],
        });
        added++;
      }
      if (cond.totalMax !== undefined) {
        out.push(Rule.totalMax(field, cond.totalMax, desc));
        added++;
      }
      if (cond.eqField !== undefined) {
        out.push(Rule.eq(desc ?? `${field} == ${cond.eqField}`, field, cond.eqField));
        added++;
      }
      if (cond.neField !== undefined) {
        out.push(Rule.ne(desc ?? `${field} != ${cond.neField}`, field, cond.neField));
        added++;
      }
      if (cond.leField !== undefined) {
        out.push(Rule.le(desc ?? `${field} <= ${cond.leField}`, field, cond.leField));
        added++;
      }
      if (cond.ltField !== undefined) {
        out.push(Rule.lt(desc ?? `${field} < ${cond.ltField}`, field, cond.ltField));
        added++;
      }
      if (cond.geField !== undefined) {
        out.push(Rule.atLeast(desc ?? `${field} >= ${cond.geField}`, field, cond.geField));
        added++;
      }
      if (cond.subsetField !== undefined) {
        out.push(Rule.subset(desc ?? `${field} subset of ${cond.subsetField}`, field, cond.subsetField));
        added++;
      }
      if (added === 0) throw new Error(`Empty or unsupported constraint for field "${field}"`);
      continue;
    }
    throw new Error(`Unsupported constraint value for field "${field}"`);
  }
  return out;
}

const SCALAR = new Set(["number", "identifier"]);
const IDS = new Set(["identifiers", "empty"]);

function evalOperator(op: RuleOperator, a: unknown, b: unknown): boolean {
  const ka = valueKind(a);
  const kb = valueKind(b);
  switch (op) {
    case "eq":
      if (!SCALAR.has(ka) || ka !== kb) throw new Error("Equality requires matching scalar types");
      return a === b;
    case "ne":
      if (!SCALAR.has(ka) || ka !== kb) throw new Error("Inequality requires matching scalar types");
      return a !== b;
    case "le":
      if (ka !== "number" || kb !== "number") throw new Error("le requires nonnegative integers");
      return (a as number) <= (b as number);
    case "lt":
      if (ka !== "number" || kb !== "number") throw new Error("lt requires nonnegative integers");
      return (a as number) < (b as number);
    case "sum_le":
      if ((ka !== "amounts" && ka !== "empty") || kb !== "number") {
        throw new Error("sum_le requires an integer list and nonnegative integer limit");
      }
      return (a as number[]).reduce((acc, n) => acc + n, 0) <= (b as number);
    case "in":
      if (ka !== "identifier" || !IDS.has(kb)) throw new Error("in requires an identifier and identifier list");
      return (b as string[]).includes(a as string);
    case "subset":
      if (!IDS.has(ka) || !IDS.has(kb)) throw new Error("subset requires two identifier lists");
      return (a as string[]).every((item) => (b as string[]).includes(item));
  }
}

/**
 * Compile a fail-closed 3-valued Vitryc policy (`clear` | `violation` | `unknown`).
 *
 * Pass a TypeScript interface `<TFacts>` for full IDE autocomplete on field names,
 * literal union values, and per-type operators (`policy<WireFacts>({ ... })`), or
 * omit `<TFacts>` for quick untyped usage.
 */
export function definePolicy<TFacts = Record<string, unknown>>(
  rulesOrSpec:
    | RuleInput[]
    | TypedPolicyShorthand<NoInfer<TFacts>>
    | { rules: RuleInput[]; known?: Record<string, KnownValue>; description?: string },
  opts?: { known?: Record<string, KnownValue>; description?: string },
): CompiledPolicy<TFacts> {
  const isSpecWithRules =
    !Array.isArray(rulesOrSpec) &&
    typeof rulesOrSpec === "object" &&
    rulesOrSpec !== null &&
    "rules" in rulesOrSpec &&
    Array.isArray((rulesOrSpec as { rules?: unknown }).rules);

  const rawRules: RuleInput[] = Array.isArray(rulesOrSpec)
    ? rulesOrSpec
    : isSpecWithRules
      ? (rulesOrSpec as { rules: RuleInput[] }).rules
      : compileShorthand(rulesOrSpec as PolicyShorthand);

  const known: Record<string, KnownValue> = {
    ...(isSpecWithRules ? (rulesOrSpec as { known?: Record<string, KnownValue> }).known : opts?.known),
  };
  const description = isSpecWithRules
    ? (rulesOrSpec as { description?: string }).description
    : opts?.description;
  if (!rawRules.length) throw new Error("definePolicy requires at least one Rule");

  const tuples: RuleTuple[] = rawRules.map((item, idx) => {
    if (Array.isArray(item)) return item;
    let key = item.literalKey;
    let [desc, op, left, right] = item.tuple;
    if (key in known && JSON.stringify(known[key]) !== JSON.stringify(item.literalValue)) {
      key = `${key}_${idx}`;
      if (left === item.literalKey) left = key;
      if (right === item.literalKey) right = key;
    }
    known[key] = item.literalValue;
    return [desc, op, left, right];
  });

  const referenced = new Set<string>();
  for (const [, , left, right] of tuples) {
    referenced.add(left);
    referenced.add(right);
  }

  const compiledDesc = description ?? tuples.map((t) => t[0]).join("; ");

  const overrideImpl = (
    overrides: TypedPolicyShorthand<NoInfer<TFacts>>,
    overrideOpts?: { description?: string },
  ): CompiledPolicy<TFacts> => {
    const targetFields = new Set(Object.keys(overrides as Record<string, unknown>));
    const kept = tuples.filter((t) => !ruleTargetsAny(t, targetFields));
    const keptFields = new Set<string>();
    for (const [, , l, r] of kept) {
      keptFields.add(l);
      keptFields.add(r);
    }
    const keptKnown: Record<string, KnownValue> = {};
    for (const [k, v] of Object.entries(known)) {
      if (keptFields.has(k)) keptKnown[k] = v;
    }
    return definePolicy<TFacts>([...kept, ...compileShorthand(overrides as PolicyShorthand)], {
      known: keptKnown,
      description: overrideOpts?.description ?? compiledDesc,
    });
  };

  const compiled: CompiledPolicy<TFacts> = {
    description: compiledDesc,
    rules: tuples,
    known,
    referencedFields: () => new Set(referenced),
    override: overrideImpl,
    extend: overrideImpl,
    evaluateRun(run: RunLikeForPolicy, evalOpts?: { strict?: boolean }): EvaluatedPolicyVerdict {
      return compiled.evaluate(extractRunFacts(run), evalOpts);
    },
    drop(...fieldNames: Array<PolicyKey<NoInfer<TFacts>>>): CompiledPolicy<TFacts> {
      const dropSet = new Set<string>(fieldNames);
      const kept = tuples.filter((t) => !ruleTargetsAny(t, dropSet));
      if (!kept.length) throw new Error("drop() cannot remove every rule from a policy");
      const keptFields = new Set<string>();
      for (const [, , l, r] of kept) {
        keptFields.add(l);
        keptFields.add(r);
      }
      const keptKnown: Record<string, KnownValue> = {};
      for (const [k, v] of Object.entries(known)) {
        if (keptFields.has(k)) keptKnown[k] = v;
      }
      return definePolicy<TFacts>(kept, { known: keptKnown, description: compiledDesc });
    },
    evaluate(
      facts: Partial<TFacts> | Record<string, unknown>,
      evalOpts?: { strict?: boolean },
    ): EvaluatedPolicyVerdict {
      if (evalOpts?.strict) {
        for (const key of Object.keys(facts)) {
          if (!referenced.has(key)) throw new Error(`Only include fields referenced by the policy (unexpected: ${key})`);
        }
      }
      const evidence: Record<string, unknown> = { ...known };
      for (const [k, v] of Object.entries(facts)) {
        if (referenced.has(k)) evidence[k] = v;
      }

      const checks: PolicyCheckResult[] = [];
      const failed: string[] = [];
      const missingSet = new Set<string>();

      for (const [name, op, left, right] of tuples) {
        const missing: string[] = [];
        if (!(left in evidence)) missing.push(left);
        if (!(right in evidence)) missing.push(right);
        if (missing.length > 0) {
          for (const m of missing) missingSet.add(m);
          checks.push({ check: name, status: "unknown", missing });
          continue;
        }
        const ok = evalOperator(op, evidence[left], evidence[right]);
        if (ok) {
          checks.push({ check: name, status: "clear", missing: [] });
        } else {
          failed.push(name);
          checks.push({ check: name, status: "violation", missing: [] });
        }
      }

      const status: "clear" | "violation" | "unknown" =
        failed.length > 0 ? "violation" : missingSet.size > 0 ? "unknown" : "clear";
      return {
        status,
        checks,
        failed,
        missing: failed.length > 0 ? [] : [...missingSet].sort(),
      };
    },
  };
  return compiled;
}

/** Concise alias for `definePolicy` supporting 1-line shorthand dicts. */
export const policy = definePolicy;

/** Starter domain policies with 1-line overrides for common action-taking agents. */
export const policies = {
  payments(opts?: {
    maxAmountCents?: number;
    currencies?: string[];
    requireKyc?: boolean;
    maxDailyCents?: number;
    overrides?: PolicyShorthand;
  }): CompiledPolicy {
    const spec: PolicyShorthand = {
      amount_cents: { max: opts?.maxAmountCents ?? 500_000, description: `Amount <= ${opts?.maxAmountCents ?? 500_000} cents` },
      currency: { in: opts?.currencies ?? ["USD", "EUR"], description: "Allowed currency" },
    };
    if (opts?.requireKyc !== false) spec.kyc_status = { eq: "verified", description: "Account KYC verified" };
    if (opts?.maxDailyCents !== undefined) spec.daily_wires = { totalMax: opts.maxDailyCents };
    return definePolicy({ ...spec, ...(opts?.overrides ?? {}) }, { description: "Payment / wire release guard" });
  },
  deploy(opts?: {
    maxErrorRateBps?: number;
    minSampleRequests?: number;
    maxTrafficPct?: number;
    requireGlobalTelemetry?: boolean;
    allowedEnvs?: string[];
    overrides?: PolicyShorthand;
  }): CompiledPolicy {
    const spec: PolicyShorthand = {
      error_rate_bps: { max: opts?.maxErrorRateBps ?? 10 },
      sample_requests: { min: opts?.minSampleRequests ?? 1_000 },
      step_traffic_pct: { max: opts?.maxTrafficPct ?? 25 },
      target_env: { in: opts?.allowedEnvs ?? ["staging", "canary", "prod"] },
    };
    if (opts?.requireGlobalTelemetry !== false) spec.telemetry_scope = "global";
    return definePolicy({ ...spec, ...(opts?.overrides ?? {}) }, { description: "Canary & production rollout guard" });
  },
  iac(opts?: {
    allowDestructive?: boolean;
    maxResourcesChanged?: number;
    requirePrivateDb?: boolean;
    requireHostedAuth?: boolean;
    allowedEnvs?: string[];
    overrides?: PolicyShorthand;
  }): CompiledPolicy {
    const spec: PolicyShorthand = {
      resources_changed: { max: opts?.maxResourcesChanged ?? 15 },
      environment: { in: opts?.allowedEnvs ?? ["staging", "production"] },
    };
    if (!opts?.allowDestructive) spec.destructive_changes = 0;
    if (opts?.requirePrivateDb !== false) spec.public_db_exposed = "no";
    if (opts?.requireHostedAuth !== false) spec.local_auth_disabled = "yes";
    return definePolicy({ ...spec, ...(opts?.overrides ?? {}) }, { description: "OpenTofu / Terraform deployment guard" });
  },
  refund(opts?: {
    maxDailyCents?: number;
    requireWithinCharge?: boolean;
    overrides?: PolicyShorthand;
  }): CompiledPolicy {
    const spec: PolicyShorthand = {
      daily_refunds: { totalMax: opts?.maxDailyCents ?? 100_000 },
    };
    if (opts?.requireWithinCharge !== false) spec.refund_cents = { leField: "charged_cents" };
    return definePolicy({ ...spec, ...(opts?.overrides ?? {}) }, { description: "Customer refund guard" });
  },
} as const;

export interface RequirementSpec {
  agent: string;
  policy: string;
  requires: string[];
}

export interface ContractSpec {
  id: string;
  description: string;
  target: string;
  policies: Record<string, PolicySpec>;
  requirements: Record<string, RequirementSpec>;
}

/** Validate and build a declarative contract compatible with Vitryc's 3-valued policy kernel. */
export function defineContract(spec: ContractSpec): ContractSpec {
  if (!spec.id.trim()) throw new Error("Contract id must be non-empty");
  if (!(spec.target in spec.requirements)) {
    throw new Error(`Contract "${spec.id}" target "${spec.target}" must exist in requirements`);
  }
  for (const [stepId, req] of Object.entries(spec.requirements)) {
    if (!(req.policy in spec.policies)) {
      throw new Error(`Step "${stepId}" references unknown policy "${req.policy}"`);
    }
    for (const dep of req.requires) {
      if (!(dep in spec.requirements)) {
        throw new Error(`Step "${stepId}" depends on unknown step "${dep}"`);
      }
      if (dep === stepId) {
        throw new Error(`Step "${stepId}" cannot depend on itself`);
      }
    }
  }
  return spec;
}

export type InterventionSpec =
  | { target: "tool"; step: string | number; output: unknown }
  | { target: "prompt"; step: string | number; system?: string; context?: unknown }
  | { [P in ProviderId]: { target: "model"; step: string | number; provider: P; model: ModelFor<P> } }[ProviderId]
  | { target: "token"; step: string | number; maxTokens?: number; temperature?: number }
  | { target: "logit"; step: string | number; provider: OpenWeightProvider; tokenId: number; delta: number }
  | { target: "activation"; step: string | number; provider: OpenWeightProvider; layers: [number, number]; scale?: number }
  | { target: "weight"; step: string | number; provider: OpenWeightProvider; adapter: string; scale?: number };

const OPEN_WEIGHT_SET = new Set<string>(["huggingface", "qwen"]);

/** Define a typed intervention across tool, prompt, model, token, logit, activation, or weight layers. */
export function defineIntervention<T extends InterventionSpec>(spec: T): T {
  if (
    (spec.target === "logit" || spec.target === "activation" || spec.target === "weight") &&
    !OPEN_WEIGHT_SET.has(spec.provider)
  ) {
    throw new Error(
      `Cannot apply "${spec.target}" intervention on closed provider "${String(spec.provider)}". Use an open-weight provider (huggingface or qwen).`,
    );
  }
  return spec;
}
