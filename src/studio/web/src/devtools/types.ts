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
  };
  steps: Array<{
    seq: number;
    name: string;
    original_status: string | null;
    experiment_status: string | null;
    replayed: boolean;
    overridden: boolean;
    changed_fields: string[];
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
