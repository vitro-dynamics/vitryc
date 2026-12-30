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

export interface CompiledPolicy extends PolicySpec {
  evaluate: (facts: Record<string, unknown>, opts?: { strict?: boolean }) => EvaluatedPolicyVerdict;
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
 * Accepts either inline rules (`Rule.max`, `Rule.mustEqual`, `Rule.allowed`) or
 * field-to-field rules with `known`. Ready to pass directly to `wrap(tools, { policy })`.
 */
export function definePolicy(
  rulesOrSpec: RuleInput[] | { rules: RuleInput[]; known?: Record<string, KnownValue>; description?: string },
  opts?: { known?: Record<string, KnownValue>; description?: string },
): CompiledPolicy {
  const rawRules = Array.isArray(rulesOrSpec) ? rulesOrSpec : rulesOrSpec.rules;
  const known: Record<string, KnownValue> = {
    ...(Array.isArray(rulesOrSpec) ? opts?.known : rulesOrSpec.known),
  };
  const description = Array.isArray(rulesOrSpec) ? opts?.description : rulesOrSpec.description;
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

  return {
    description: description ?? tuples.map((t) => t[0]).join("; "),
    rules: tuples,
    known,
    evaluate(facts: Record<string, unknown>, evalOpts?: { strict?: boolean }): EvaluatedPolicyVerdict {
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
}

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
