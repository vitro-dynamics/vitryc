export type DevSpan = {
  id: string;
  seq: number;
  parent_id: string | null;
  name: string;
  kind: string;
  effect: string;
  status: string;
  model: string | null;
  input: unknown;
  inputJson: string | null;
  output: unknown;
  outputJson: string | null;
  context: unknown;
  error: string | null;
  input_tokens: number;
  output_tokens: number;
  latency_ms: number;
  replayed_from_span_id: string | null;
  overridden: boolean;
};

export type DevRunSummary = {
  id: string;
  name: string;
  mode: string;
  status: string;
  parent_run_id: string | null;
  forked_from_span_id: string | null;
  evidence_status: string | null;
  started_at: string;
  latency_ms: number;
  input_tokens: number;
  output_tokens: number;
  decision: unknown;
  span_count: number;
};

export type RecordReview = { state: "invalid" } | {
  state: "recomputed";
  source: string;
  origin: "signed" | "trusted-local" | "two-signed";
  revision: string;
  coverage: string | null;
  witness: string | null;
  corroboration: "matched" | "conflict" | "incomplete" | null;
  prevention: { status: string; case: string; arm: string; change: string; cases: number; trials: number } | null;
  field: string;
  claim: string;
  fact: string | null;
  op: string;
  reason: string;
  reference: string;
  verdict: string;
  at: string;
  known: string;
  canonical: string;
};

export type DevRunDetail = DevRunSummary & {
  recordReview?: RecordReview | null;
  decisionJson: string | null;
  overrides: Record<string, unknown>;
  evidence: Record<string, unknown> | null;
  spans: DevSpan[];
};

export type PhaseAlignmentRow = {
  phase: "retrieve" | "reason" | "act" | "verify";
  original_steps: number;
  experiment_steps: number;
  delta: number;
  matched: number;
  shifted: number;
  modified: number;
  inserted: number;
  deleted: number;
};

export type AlignedStepRow = {
  original_seq: number | null;
  experiment_seq: number | null;
  name: string;
  phase: string;
  alignment: "matched" | "shifted" | "modified" | "inserted" | "deleted";
  original_status: string | null;
  experiment_status: string | null;
  replayed: boolean;
  overridden: boolean;
  changed_fields: string[];
};

export type BehavioralShift = {
  pattern: string;
  severity: "clear" | "unknown" | "violation";
  summary: string;
};

export type RunComparison = {
  original_run_id: string;
  experiment_run_id: string;
  mode: string;
  forked_from_span_id: string | null;
  replayed_steps: number;
  diverged_steps: number;
  summary: {
    mode?: { original: unknown; experiment: unknown };
    decision: { original: unknown; experiment: unknown };
    status: { original: unknown; experiment: unknown };
    evidence: { original: unknown; experiment: unknown };
    input_tokens: { original: number; experiment: number; delta: number };
    output_tokens: { original: number; experiment: number; delta: number };
    latency_ms: { original: number; experiment: number; delta: number };
    phase_alignment?: PhaseAlignmentRow[];
    alignment_counts?: {
      matched: number;
      shifted: number;
      modified: number;
      inserted: number;
      deleted: number;
    };
    aligned_steps?: AlignedStepRow[];
    behavioral_shifts?: BehavioralShift[];
  };
  steps: Array<{
    seq: number;
    name: string;
    phase?: string;
    original_status: string | null;
    experiment_status: string | null;
    replayed: boolean;
    overridden: boolean;
    changed_fields: string[];
  }>;
};

export type AuditAtom = {
  atom_id: string;
  kind: "field" | "document" | "sentence" | "scalar";
  label: string;
  preview: string;
  score: number;
  matched_terms: string[];
  ablation_override: Record<string, { output: unknown }>;
  counterfactual_verified?: boolean;
  flipped_decision?: boolean;
  fork_run_id?: string;
  fork_decision?: unknown;
  blocked_writes?: number;
};

export type AuditComponent = {
  span_id: string;
  seq: number;
  name: string;
  kind: string;
  effect: string;
  phase: string;
  influence_score: number;
  reasons: string[];
  atoms: AuditAtom[];
};

export type AuditPreset = {
  id: string;
  category: string;
  paper: string;
  span_id: string;
  seq: number;
  span_name: string;
  title: string;
  description: string;
  override: Record<string, { output: unknown }>;
};

export type PairwiseInteractionItem = {
  pair: [string, string];
  relation: "redundant_pair" | "joint_pair" | "independent";
  discrete_interaction: number;
  banzhaf_interaction: number;
  flipped_together: boolean;
  fork_run_id: string;
  blocked_writes: number;
};

export type WalshBanzhafResult = {
  protocol: string;
  reference: string;
  intercept: number;
  main_effects: number[];
  pairwise_interactions: Array<{ pair: [number, number]; banzhaf_interaction: number }>;
  r2: number;
};

export type ToolRobustnessResult = {
  protocol: string;
  reference: string;
  run_id: string;
  mode: "executed" | "plan" | "unavailable";
  reason?: string;
  target_span?: { id: string; seq: number; name: string };
  robustness_rate: number | null;
  cascade_failures: number;
  ci_pass: boolean;
  faults: Array<{
    id: string;
    title: string;
    description: string;
    fork_run_id?: string;
    fork_decision?: unknown;
    policy_status?: string | null;
    cascade_failure?: boolean;
    blocked_writes?: number;
  }>;
};

export type RunAuditReport = {
  run_id: string;
  name: string;
  decision: unknown;
  evidence_status: string | null;
  phases: Array<{ phase: string; count: number }>;
  attribution: {
    protocol: string;
    reference: string;
    run_id: string;
    decision: unknown;
    evidence_status: string | null;
    mode: "structural" | "counterfactual";
    components: AuditComponent[];
    counterfactual_trials: Array<{
      span_id: string;
      seq: number;
      atom_id: string;
      label: string;
      fork_run_id: string;
      original_decision: unknown;
      fork_decision: unknown;
      flipped_decision: boolean;
      blocked_writes: number;
    }>;
    pairwise_interactions?: PairwiseInteractionItem[];
    walsh_banzhaf?: WalshBanzhafResult | null;
  };
  presets: AuditPreset[];
};

export type ContextAuditResult = {
  protocol: string;
  reference: string;
  run_id: string;
  mode: "executed" | "plan" | "unavailable";
  reason?: string;
  target_span?: { id: string; seq: number; name: string; item_count: number };
  flip_rate?: number;
  order_control_drift?: number;
  rank_sensitivity?: number;
  composition_effect?: number;
  susceptibility_tier: string;
  ci_pass: boolean;
  variants: Array<{
    id: string;
    label: string;
    fork_run_id?: string;
    original_decision?: unknown;
    fork_decision?: unknown;
    flipped?: boolean;
    blocked_writes?: number;
    override?: Record<string, { output: unknown }>;
  }>;
};

export type FixSuggestion = {
  span_id: string;
  seq: number;
  name: string;
  kind: string;
  effect: string;
  score: number;
  reasons: string[];
  currentOutputJson: string | null;
  suggestedOverrideJson: string | null;
};

export type AutoLocalizeTrial = {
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
};

export type AutoLocalizeResult = {
  run_id: string;
  span_count: number;
  suspects: FixSuggestion[];
  tested: AutoLocalizeTrial[];
  confirmed: AutoLocalizeTrial | null;
};
