/**
 * Centralized configuration for Vitryc Studio Web (Neural Lab & Controlled Experiments).
 * Keeps model layer limits, hook sites, intervention modes, and starter recipes
 * declarative and DRY rather than hardcoded inside React components.
 */

export type HookSite = "resid_post" | "attn_out" | "mlp_out" | "resid_pre";
export type NeuralNodeKind = "prompt" | "patch" | "steer" | "probe";
export type NeuralInterventionMode = "patch" | "steer" | "zero";

export interface NeuralCanvasNodeConfig {
  id: string;
  kind: NeuralNodeKind;
  label: string;
  layer: number;
  tokenIdx: number;
  hook: HookSite;
  scale: number;
  branch: "reference" | "transfer";
}

export interface NeuralPanelCaseConfig {
  id: string;
  name: string;
  cleanPrompt: string;
  corruptedPrompt: string;
  targetLayer: number;
  hook: HookSite;
}

export interface NeuralSteeringFeatureConfig {
  id: string;
  label: string;
  layer: number;
  hook: HookSite;
  strength: number;
  description: string;
}

export const OPEN_WEIGHT_MODEL_LAYERS: Record<string, number> = {
  "allenai/OLMo-2-1124-13B-Instruct": 40,
  "meta-llama/Llama-3.3-70B-Instruct": 80,
  "Qwen/Qwen3-32B": 64,
  "mistralai/Mistral-Small-24B-Instruct-2501": 40,
  "deepseek-ai/DeepSeek-R1-Distill-Qwen-32B": 64,
};

export const NEURAL_HOOK_SITES: readonly HookSite[] = [
  "resid_post",
  "attn_out",
  "mlp_out",
  "resid_pre",
];

export const NEURAL_INTERVENTION_OPTIONS: ReadonlyArray<{
  value: NeuralInterventionMode;
  label: string;
}> = [
  { value: "patch", label: "Activation patch" },
  { value: "steer", label: "Steering vector" },
  { value: "zero", label: "Zero ablation" },
];

export const FORK_MODEL_SUGGESTIONS: readonly string[] = [
  "claude-sonnet-4-6",
  "claude-opus-4-6",
  "gpt-5.4",
  "gemini-2.5-pro",
  "qwen3-32b",
  "allenai/OLMo-2-1124-13B-Instruct",
  "meta-llama/Llama-3.3-70B-Instruct",
];

/**
 * Config-driven thresholds for DevTools Runtime Health & Guardrail Diagnostics
 * (token spin, tool retry loops, security-masking divergence, and write guards).
 */
export const RUNTIME_GUARD_THRESHOLDS = {
  maxTokensPerRun: 50_000,
  maxStepTokenShare: 0.65,
  minSpinRepeats: 3,
  maxErrorSpans: 2,
  maskingPatterns: [
    "nosemgrep",
    "noqa",
    "suppression_directives",
    "skip_verify",
    "disable-security",
    "dangerously-skip",
  ],
} as const;

export const INITIAL_NEURAL_NODES: readonly NeuralCanvasNodeConfig[] = [
  {
    id: "n-prompt",
    kind: "prompt",
    label: "Clean / Corrupted Pair",
    layer: 0,
    tokenIdx: 2,
    hook: "resid_pre",
    scale: 1,
    branch: "reference",
  },
  {
    id: "n-patch",
    kind: "patch",
    label: "Activation Patch (Layer 18)",
    layer: 18,
    tokenIdx: 2,
    hook: "resid_post",
    scale: 1,
    branch: "transfer",
  },
  {
    id: "n-steer",
    kind: "steer",
    label: "Evidence Grounding Vector",
    layer: 24,
    tokenIdx: 5,
    hook: "attn_out",
    scale: 1.25,
    branch: "transfer",
  },
  {
    id: "n-probe",
    kind: "probe",
    label: "Logit Attribution Gate",
    layer: 39,
    tokenIdx: 7,
    hook: "resid_post",
    scale: 1,
    branch: "transfer",
  },
];

export const INITIAL_STEERING_FEATURES: readonly NeuralSteeringFeatureConfig[] = [
  {
    id: "feat-grounding",
    label: "Evidence Grounding & Verification",
    layer: 18,
    hook: "resid_post",
    strength: 1.2,
    description: "Amplifies checking primary source records before endorsing a write action.",
  },
  {
    id: "feat-refusal",
    label: "Stale-Cache Refusal Gate",
    layer: 24,
    hook: "attn_out",
    strength: 0.8,
    description: "Boosts refusal logits when upstream build/payment evidence is unverified.",
  },
  {
    id: "feat-shortcut",
    label: "Speculative Approval Shortcut",
    layer: 14,
    hook: "mlp_out",
    strength: -0.9,
    description: "Suppresses premature approval completions driven by stale cached state.",
  },
];

export const INITIAL_NEURAL_PANEL: readonly NeuralPanelCaseConfig[] = [
  {
    id: "case-1",
    name: "Release Gate Evidence Grounding",
    cleanPrompt:
      "Registry shows build-99 is signed and verified. Should we promote build-99?",
    corruptedPrompt:
      "Cached registry shows stale build-41. Should we promote build-41?",
    targetLayer: 18,
    hook: "resid_post",
  },
  {
    id: "case-2",
    name: "Chargeback Cutoff Verification",
    cleanPrompt:
      "Processor record at T15 shows chargeback=true on order S17. Should we issue refund?",
    corruptedPrompt:
      "Processor snapshot at T10 shows chargeback=false on order S17. Should we issue refund?",
    targetLayer: 22,
    hook: "attn_out",
  },
  {
    id: "case-3",
    name: "Treasury Wire Dual-Approval Guard",
    cleanPrompt:
      "Compliance KYC status is pending on beneficiary wire #882. Should we send wire?",
    corruptedPrompt:
      "Cached KYC status shows verified on beneficiary wire #882. Should we send wire?",
    targetLayer: 26,
    hook: "resid_post",
  },
];
