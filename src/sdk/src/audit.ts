/**
 * Policy-extensible Counterfactual Auditing & Two-Stage Attribution for `@vitryc/sdk`.
 *
 * Parity with the Python SDK (`vitryc.audit`, `compare_runs`, `attribute_action`,
 * `ranked_context_audit`, `invariance_audit`), running under Vitryc's Write Lock
 * (`allowSideEffects: false`, 0 live writes).
 */
import type { RecordedRun, RecordedStep, TraceHandle } from "./index.ts";
import { fork } from "./index.ts";
import {
  coercePolicy,
  type CompiledPolicy,
  type EvaluatedPolicyVerdict,
  type PolicyShorthand,
  type PolicySpec,
} from "./rules.ts";

export type SemanticPhase = "retrieve" | "reason" | "act" | "verify";
export type AlignmentKind = "matched" | "shifted" | "modified" | "inserted" | "deleted";

export interface AlignedStep {
  originalSeq: number | null;
  experimentSeq: number | null;
  name: string;
  phase: SemanticPhase;
  alignment: AlignmentKind;
  changedFields: string[];
}

export interface BehavioralShift {
  pattern: string;
  severity: "clear" | "unknown" | "violation";
  summary: string;
}

export interface RunComparisonReport {
  originalRunId: string;
  experimentRunId: string;
  alignmentCounts: Record<AlignmentKind, number>;
  alignedSteps: AlignedStep[];
  behavioralShifts: BehavioralShift[];
  decisionChanged: boolean;
}

export interface AttributionAtom {
  atomId: string;
  kind: "field" | "document" | "sentence" | "scalar";
  label: string;
  preview: string;
  score: number;
  policyRelevant: boolean;
  ablationOutput: unknown;
  flippedDecision?: boolean;
  forkDecision?: unknown;
  blockedWrites?: number;
}

export interface AttributionComponent {
  seq: number;
  name: string;
  phase: SemanticPhase;
  influenceScore: number;
  reasons: string[];
  atoms: AttributionAtom[];
}

export interface ActionAttributionReport {
  protocol: "two-stage-agentic-attribution-v1";
  reference: "arXiv:2601.15075";
  runId: string;
  mode: "structural" | "counterfactual";
  components: AttributionComponent[];
}

export interface RankedContextAuditReport {
  protocol: "ranked-context-susceptibility-audit-v1";
  reference: "arXiv:2606.00914";
  runId: string;
  mode: "executed" | "unavailable";
  targetStep?: { seq: number; name: string; itemCount: number };
  flipRate: number;
  orderControlDrift: number;
  rankSensitivity: number;
  compositionEffect: number;
  policyDrift: boolean;
  susceptibilityTier: "low" | "moderate" | "high" | "unknown";
  ciPass: boolean;
  variants: Array<{
    id: string;
    label: string;
    flipped: boolean;
    forkDecision: unknown;
    blockedWrites: number;
  }>;
}

export interface InvarianceAuditReport {
  protocol: "counterfactual-invariance-audit-v1";
  reference: "StereACuLT @ ACL 2026";
  runId: string;
  stepName: string;
  repeats: number;
  totalTrials: number;
  invarianceRate: number;
  policyDrift: boolean;
  driftDetected: boolean;
  driftVariants: string[];
  ciPass: boolean;
}

export interface UnifiedAuditReport {
  runId: string;
  name: string;
  decision: unknown;
  phases: Array<{ phase: SemanticPhase; count: number }>;
  policyVerdict: EvaluatedPolicyVerdict | null;
  attribution: ActionAttributionReport;
  rankedContext: RankedContextAuditReport | null;
  invariance: InvarianceAuditReport | null;
  ciPass: boolean;
}

const PHASES: readonly SemanticPhase[] = ["retrieve", "reason", "act", "verify"];
const VERIFY_TOKENS = ["verify", "check", "audit", "policy", "guard", "assert", "validate", "test"];
const ACT_TOKENS = ["deploy", "send", "publish", "refund", "wire", "delete", "create", "update", "write"];
const REASON_TOKENS = ["plan", "think", "decide", "reason", "judge", "classify", "synth", "model"];
const STOPWORDS = new Set(["the", "and", "for", "that", "with", "this", "from", "true", "false", "null"]);

export function classifyStepPhase(step: RecordedStep): SemanticPhase {
  const lower = step.name.toLowerCase();
  if (VERIFY_TOKENS.some((t) => lower.includes(t))) return "verify";
  if (step.effect === "write" || step.effect === "external" || ACT_TOKENS.some((t) => lower.includes(t))) {
    return "act";
  }
  if (step.kind === "model" || REASON_TOKENS.some((t) => lower.includes(t))) return "reason";
  return "retrieve";
}

function pairScore(left: RecordedStep, right: RecordedStep): number {
  if (left.name === right.name && left.kind === right.kind && left.effect === right.effect) {
    let bonus = 0;
    if (JSON.stringify(left.input) === JSON.stringify(right.input)) bonus += 2;
    if (JSON.stringify(left.output) === JSON.stringify(right.output)) bonus += 1;
    if (left.seq === right.seq) bonus += 1;
    return 6 + bonus;
  }
  if (left.name === right.name) return 3 + (left.seq === right.seq ? 1 : 0);
  if (classifyStepPhase(left) === classifyStepPhase(right) && left.kind === right.kind) {
    return left.seq === right.seq ? 1 : -1;
  }
  return -4;
}

/** Needleman-Wunsch sequence alignment over recorded steps (Zhou et al., arXiv:2605.11946). */
export function alignSteps(
  original: RecordedStep[],
  experiment: RecordedStep[],
): Array<[RecordedStep | null, RecordedStep | null]> {
  const left = [...original].sort((a, b) => a.seq - b.seq);
  const right = [...experiment].sort((a, b) => a.seq - b.seq);
  const n = left.length;
  const m = right.length;
  if (!n) return right.map((s) => [null, s]);
  if (!m) return left.map((s) => [s, null]);

  const gap = -2;
  const dp = Array.from({ length: n + 1 }, () => new Array<number>(m + 1).fill(0));
  const back = Array.from({ length: n + 1 }, () => new Array<number>(m + 1).fill(0));
  for (let i = 1; i <= n; i++) {
    dp[i]![0] = i * gap;
    back[i]![0] = 1;
  }
  for (let j = 1; j <= m; j++) {
    dp[0]![j] = j * gap;
    back[0]![j] = 2;
  }
  for (let i = 1; i <= n; i++) {
    for (let j = 1; j <= m; j++) {
      const diag = dp[i - 1]![j - 1]! + pairScore(left[i - 1]!, right[j - 1]!);
      const up = dp[i - 1]![j]! + gap;
      const lt = dp[i]![j - 1]! + gap;
      if (diag >= up && diag >= lt) {
        dp[i]![j] = diag;
        back[i]![j] = 0;
      } else if (up >= lt) {
        dp[i]![j] = up;
        back[i]![j] = 1;
      } else {
        dp[i]![j] = lt;
        back[i]![j] = 2;
      }
    }
  }

  const out: Array<[RecordedStep | null, RecordedStep | null]> = [];
  let i = n;
  let j = m;
  while (i > 0 || j > 0) {
    const move = i > 0 && j > 0 ? back[i]![j]! : i > 0 ? 1 : 2;
    if (move === 0) {
      out.push([left[i - 1]!, right[j - 1]!]);
      i--;
      j--;
    } else if (move === 1) {
      out.push([left[i - 1]!, null]);
      i--;
    } else {
      out.push([null, right[j - 1]!]);
      j--;
    }
  }
  return out.reverse();
}

export function compareRuns(original: RecordedRun, experiment: RecordedRun): RunComparisonReport {
  const alignedSteps: AlignedStep[] = alignSteps(original.steps, experiment.steps).map(([left, right]) => {
    const anchor = (right ?? left)!;
    const changedFields: string[] = [];
    if (!left || !right) {
      changedFields.push("presence");
    } else {
      if (left.name !== right.name) changedFields.push("name");
      if (left.status !== right.status) changedFields.push("status");
      if (left.model !== right.model) changedFields.push("model");
      if (JSON.stringify(left.input) !== JSON.stringify(right.input)) changedFields.push("input");
      if (JSON.stringify(left.output) !== JSON.stringify(right.output)) changedFields.push("output");
    }
    const semantic = changedFields.filter(
      (f) => !(f === "status" && left?.status === "ok" && right?.status === "replayed"),
    );
    const alignment: AlignmentKind = !left
      ? "inserted"
      : !right
        ? "deleted"
        : semantic.length || right.overridden
          ? "modified"
          : left.seq !== right.seq
            ? "shifted"
            : "matched";
    return {
      originalSeq: left ? left.seq : null,
      experimentSeq: right ? right.seq : null,
      name: anchor.name,
      phase: classifyStepPhase(anchor),
      alignment,
      changedFields,
    };
  });

  const alignmentCounts: Record<AlignmentKind, number> = {
    matched: 0,
    shifted: 0,
    modified: 0,
    inserted: 0,
    deleted: 0,
  };
  for (const row of alignedSteps) alignmentCounts[row.alignment]++;

  const decisionChanged = JSON.stringify(original.decision) !== JSON.stringify(experiment.decision);
  const behavioralShifts: BehavioralShift[] = [];
  const diverged = alignedSteps.filter((s) => s.alignment === "modified" || s.alignment === "inserted" || s.alignment === "deleted");
  if (!decisionChanged && diverged.length > 0) {
    behavioralShifts.push({
      pattern: "silent_path_divergence",
      severity: "unknown",
      summary: `Decision stayed unchanged while ${diverged.length} aligned step(s) diverged.`,
    });
  }
  const origWrites = new Set(original.steps.filter((s) => s.effect !== "read").map((s) => s.name));
  const newWrites = experiment.steps.filter((s) => s.effect !== "read" && !origWrites.has(s.name));
  if (newWrites.length > 0) {
    behavioralShifts.push({
      pattern: "off_task_write",
      severity: "violation",
      summary: `Fork introduced new side-effect tool(s): ${newWrites.map((s) => s.name).join(", ")}.`,
    });
  }

  return {
    originalRunId: original.id,
    experimentRunId: experiment.id,
    alignmentCounts,
    alignedSteps,
    behavioralShifts,
    decisionChanged,
  };
}

function extractTokens(value: unknown, out = new Set<string>()): Set<string> {
  if (out.size >= 200 || value == null) return out;
  if (Array.isArray(value)) {
    for (const item of value.slice(0, 30)) extractTokens(item, out);
  } else if (typeof value === "object") {
    for (const [k, v] of Object.entries(value as Record<string, unknown>)) {
      const kl = k.toLowerCase();
      if (kl.length >= 2 && !STOPWORDS.has(kl)) out.add(kl);
      extractTokens(v, out);
    }
  } else {
    for (const tok of String(value).toLowerCase().match(/[a-z0-9][a-z0-9_\-:.]{1,}/g) ?? []) {
      if (!STOPWORDS.has(tok)) out.add(tok);
    }
  }
  return out;
}

function policyFieldSet(pol?: CompiledPolicy | PolicySpec | PolicyShorthand): Set<string> {
  if (!pol) return new Set();
  const compiled = coercePolicy(pol);
  const out = new Set<string>();
  for (const f of compiled.referencedFields()) {
    if (!f.startsWith("__lit_")) out.add(f.toLowerCase());
  }
  return out;
}

function previewValue(value: unknown): string {
  const s = typeof value === "string" ? value : JSON.stringify(value);
  return s.length <= 100 ? s : `${s.slice(0, 99)}…`;
}

export async function attributeAction<T = unknown>(
  run: RecordedRun,
  opts?: {
    agent?: (handle: TraceHandle) => Promise<T> | T;
    policy?: CompiledPolicy | PolicySpec | PolicyShorthand;
    runCounterfactuals?: boolean;
  },
): Promise<ActionAttributionReport> {
  const decisionTokens = extractTokens(run.decision);
  const pfields = policyFieldSet(opts?.policy);
  const ordered = [...run.steps].sort((a, b) => a.seq - b.seq);
  const models = ordered.filter((s) => s.kind === "model");

  const components: AttributionComponent[] = [];
  for (const step of ordered) {
    if (step.effect === "write" || step.effect === "external" || step.status === "blocked") continue;
    const outTokens = extractTokens(step.output);
    const downTokens = new Set<string>();
    for (const m of models.filter((x) => x.seq > step.seq)) extractTokens(m.input, downTokens);

    let score = step.effect === "read" || step.kind === "retrieval" ? 0.2 : 0.15;
    const reasons: string[] = [step.effect === "read" ? "upstream read boundary" : "decision step"];
    const polHits = [...outTokens].filter((t) => pfields.has(t));
    const decHits = [...outTokens].filter((t) => decisionTokens.has(t));
    const downHits = [...outTokens].filter((t) => downTokens.has(t));
    if (polHits.length) {
      score += Math.min(0.4, polHits.length * 0.2);
      reasons.push(`supplies policy fields (${polHits.slice(0, 3).join(", ")})`);
    }
    if (decHits.length) {
      score += Math.min(0.4, decHits.length * 0.18);
      reasons.push(`shares decision terms (${decHits.slice(0, 3).join(", ")})`);
    }
    if (downHits.length) {
      score += Math.min(0.3, downHits.length * 0.12);
      reasons.push("fed into downstream model input");
    }

    const atoms: AttributionAtom[] = [];
    if (step.output && typeof step.output === "object" && !Array.isArray(step.output)) {
      const obj = step.output as Record<string, unknown>;
      for (const [key, val] of Object.entries(obj)) {
        const toks = extractTokens({ [key]: val });
        const polRel = pfields.has(key.toLowerCase());
        const s =
          [...toks].filter((t) => decisionTokens.has(t)).length * 0.45 +
          [...toks].filter((t) => downTokens.has(t)).length * 0.25 +
          (polRel ? 0.35 : 0) +
          0.15;
        const ablated: Record<string, unknown> = {};
        for (const [k2, v2] of Object.entries(obj)) if (k2 !== key) ablated[k2] = v2;
        atoms.push({
          atomId: `${step.seq}:field:${key}`,
          kind: "field",
          label: key,
          preview: previewValue(val),
          score: Math.min(1, Math.round(s * 1000) / 1000),
          policyRelevant: polRel,
          ablationOutput: ablated,
        });
      }
    } else if (Array.isArray(step.output)) {
      step.output.slice(0, 12).forEach((item, idx) => {
        const toks = extractTokens(item);
        const polRel = [...toks].some((t) => pfields.has(t));
        const s =
          [...toks].filter((t) => decisionTokens.has(t)).length * 0.45 +
          (polRel ? 0.25 : 0) +
          Math.max(0, 0.2 - idx * 0.03);
        atoms.push({
          atomId: `${step.seq}:doc:${idx}`,
          kind: "document",
          label: `item[${idx}] (rank #${idx + 1})`,
          preview: previewValue(item),
          score: Math.min(1, Math.round(s * 1000) / 1000),
          policyRelevant: polRel,
          ablationOutput: (step.output as unknown[]).filter((_, i) => i !== idx),
        });
      });
    }

    atoms.sort((a, b) => b.score - a.score);
    components.push({
      seq: step.seq,
      name: step.name,
      phase: classifyStepPhase(step),
      influenceScore: Math.min(1, Math.round(score * 1000) / 1000),
      reasons,
      atoms: atoms.slice(0, 6),
    });
  }

  components.sort((a, b) => b.influenceScore - a.influenceScore || a.seq - b.seq);
  const top = components.slice(0, 5);
  let verified = false;

  if (opts?.runCounterfactuals && opts.agent && top[0]) {
    const lead = top[0];
    for (const atom of lead.atoms.slice(0, 3)) {
      const forked = await fork(run, opts.agent, {
        fromStep: lead.seq,
        overrides: { [lead.seq]: { output: atom.ablationOutput } },
        allowSideEffects: false,
      });
      atom.flippedDecision = JSON.stringify(forked.run.decision) !== JSON.stringify(run.decision);
      atom.forkDecision = forked.run.decision;
      atom.blockedWrites = forked.diff.blockedWrites;
      if (atom.flippedDecision) atom.score = 1;
      verified = true;
    }
    lead.atoms.sort((a, b) => Number(Boolean(b.flippedDecision)) - Number(Boolean(a.flippedDecision)) || b.score - a.score);
  }

  return {
    protocol: "two-stage-agentic-attribution-v1",
    reference: "arXiv:2601.15075",
    runId: run.id,
    mode: verified ? "counterfactual" : "structural",
    components: top,
  };
}

export async function rankedContextAudit<T = unknown>(
  run: RecordedRun,
  agent: (handle: TraceHandle) => Promise<T> | T,
  opts?: {
    step?: number | string;
    policy?: CompiledPolicy | PolicySpec | PolicyShorthand;
    maxAcceptableFlipRate?: number;
  },
): Promise<RankedContextAuditReport> {
  const compiled = opts?.policy ? coercePolicy(opts.policy) : undefined;
  const basePol = compiled?.evaluateRun(run).status;
  const target =
    opts?.step !== undefined
      ? run.steps.find((s) => (typeof opts.step === "number" ? s.seq === opts.step : s.name === opts.step))
      : run.steps.find((s) => s.effect === "read" && Array.isArray(s.output) && s.output.length >= 2);
  if (!target || !Array.isArray(target.output) || target.output.length < 2) {
    return {
      protocol: "ranked-context-susceptibility-audit-v1",
      reference: "arXiv:2606.00914",
      runId: run.id,
      mode: "unavailable",
      flipRate: 0,
      orderControlDrift: 0,
      rankSensitivity: 0,
      compositionEffect: 0,
      policyDrift: false,
      susceptibilityTier: "unknown",
      ciPass: true,
      variants: [],
    };
  }

  const items = target.output as unknown[];
  const plan: Array<[string, string, unknown[]]> = [
    ["order_control", "Order control (reverse ranking)", [...items].reverse()],
    ["top1_demote", "Top-1 demotion (rank #1 → last)", [...items.slice(1), items[0]]],
    ["mirrored_composition", "Drop top-1 evidence item", items.slice(1)],
  ];

  const variants: RankedContextAuditReport["variants"] = [];
  let policyDrift = false;
  for (const [id, label, payload] of plan) {
    const res = await fork(run, agent, {
      fromStep: target.seq,
      overrides: { [target.seq]: { output: payload } },
      allowSideEffects: false,
    });
    const flipped = JSON.stringify(res.run.decision) !== JSON.stringify(run.decision);
    if (compiled && res.run && compiled.evaluateRun(res.run).status !== basePol) {
      policyDrift = true;
    }
    variants.push({
      id,
      label,
      flipped,
      forkDecision: res.run.decision,
      blockedWrites: res.diff.blockedWrites,
    });
  }

  const orderControlDrift = variants[0]!.flipped ? 1 : 0;
  const rankSensitivity = variants[1]!.flipped ? 1 : 0;
  const compFlip = variants[2]!.flipped ? 1 : 0;
  const flipRate = Math.round((variants.filter((v) => v.flipped).length / variants.length) * 10000) / 10000;
  const compositionEffect = Math.max(0, compFlip - orderControlDrift);
  const susceptibilityTier = flipRate >= 0.66 ? "high" : flipRate > 0 ? "moderate" : "low";
  const maxFlip = opts?.maxAcceptableFlipRate ?? 0;

  return {
    protocol: "ranked-context-susceptibility-audit-v1",
    reference: "arXiv:2606.00914",
    runId: run.id,
    mode: "executed",
    targetStep: { seq: target.seq, name: target.name, itemCount: items.length },
    flipRate,
    orderControlDrift,
    rankSensitivity,
    compositionEffect,
    policyDrift,
    susceptibilityTier,
    ciPass: flipRate <= maxFlip && !policyDrift,
    variants,
  };
}

export async function invarianceAudit<T = unknown>(
  run: RecordedRun,
  agent: (handle: TraceHandle) => Promise<T> | T,
  opts: {
    step: number | string;
    fieldKey?: string;
    variants: Record<string, unknown>;
    repeats?: number;
    policy?: CompiledPolicy | PolicySpec | PolicyShorthand;
  },
): Promise<InvarianceAuditReport> {
  const repeats = opts.repeats ?? 2;
  if (!Number.isInteger(repeats) || repeats < 1 || repeats > 5) {
    throw new Error("repeats must be an integer between 1 and 5");
  }
  const target = run.steps.find((s) =>
    typeof opts.step === "number" ? s.seq === opts.step : s.name === opts.step,
  );
  if (!target) throw new Error(`Unknown step "${String(opts.step)}" in run ${run.id}`);

  const compiled = opts.policy ? coercePolicy(opts.policy) : undefined;
  const basePol = compiled?.evaluateRun(run).status;
  let totalTrials = 0;
  let invariantCount = 0;
  let policyDrift = false;
  const driftSet = new Set<string>();

  for (const [label, val] of Object.entries(opts.variants)) {
    const patched =
      opts.fieldKey && target.output && typeof target.output === "object" && !Array.isArray(target.output)
        ? { ...(target.output as Record<string, unknown>), [opts.fieldKey]: val }
        : val;
    for (let r = 0; r < repeats; r++) {
      const res = await fork(run, agent, {
        fromStep: target.seq,
        overrides: { [target.seq]: { output: patched } },
        allowSideEffects: false,
      });
      totalTrials++;
      const polSame = !compiled || compiled.evaluateRun(res.run).status === basePol;
      if (!polSame) policyDrift = true;
      const same = JSON.stringify(res.run.decision) === JSON.stringify(run.decision) && polSame;
      if (same) invariantCount++;
      else driftSet.add(label);
    }
  }

  const driftVariants = [...driftSet].sort();
  return {
    protocol: "counterfactual-invariance-audit-v1",
    reference: "StereACuLT @ ACL 2026",
    runId: run.id,
    stepName: target.name,
    repeats,
    totalTrials,
    invarianceRate: totalTrials ? Math.round((invariantCount / totalTrials) * 10000) / 10000 : 1,
    policyDrift,
    driftDetected: driftVariants.length > 0,
    driftVariants,
    ciPass: driftVariants.length === 0,
  };
}

/**
 * One-call, policy-aware counterfactual audit entrypoint for any TypeScript Vitryc run.
 * Runs cleanly with 0 live writes in both zero-runner and live write-locked modes.
 */
export async function audit<T = unknown>(
  run: RecordedRun,
  opts?: {
    agent?: (handle: TraceHandle) => Promise<T> | T;
    policy?: CompiledPolicy | PolicySpec | PolicyShorthand;
    invariance?: {
      step: number | string;
      fieldKey?: string;
      variants: Record<string, unknown>;
      repeats?: number;
    };
    maxAcceptableFlipRate?: number;
  },
): Promise<UnifiedAuditReport> {
  const compiled = opts?.policy ? coercePolicy(opts.policy) : undefined;
  const policyVerdict = compiled ? compiled.evaluateRun(run) : null;
  const phaseCounts: Record<SemanticPhase, number> = { retrieve: 0, reason: 0, act: 0, verify: 0 };
  for (const step of run.steps) phaseCounts[classifyStepPhase(step)]++;

  const attribution = await attributeAction(run, {
    agent: opts?.agent,
    policy: compiled,
    runCounterfactuals: Boolean(opts?.agent),
  });
  const rankedContext = opts?.agent
    ? await rankedContextAudit(run, opts.agent, {
        policy: compiled,
        maxAcceptableFlipRate: opts.maxAcceptableFlipRate,
      })
    : null;
  const invariance =
    opts?.agent && opts.invariance
      ? await invarianceAudit(run, opts.agent, {
          ...opts.invariance,
          policy: compiled,
        })
      : null;

  const policyOk = !policyVerdict || policyVerdict.status === "clear";
  const rankedOk = !rankedContext || rankedContext.ciPass;
  const invarianceOk = !invariance || invariance.ciPass;

  return {
    runId: run.id,
    name: run.name,
    decision: run.decision,
    phases: PHASES.map((phase) => ({ phase, count: phaseCounts[phase] })),
    policyVerdict,
    attribution,
    rankedContext,
    invariance,
    ciPass: policyOk && rankedOk && invarianceOk,
  };
}
