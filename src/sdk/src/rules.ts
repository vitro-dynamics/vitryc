/**
 * Fluent, type-safe Business Rules, Contracts, and Intervention builders for @vitryc/sdk.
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

export const Rule = {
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
  known: Record<string, string | number | Array<string | number>>;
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
