import { AlertTriangle, Repeat, ShieldAlert, ShieldCheck, Zap } from "lucide-react";
import { UiBadge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { RUNTIME_GUARD_THRESHOLDS } from "../config/studio";
import type { DevRunDetail } from "./types";

export interface RuntimeSignal {
  id: string;
  severity: "violation" | "unknown" | "clear";
  category: "Token Spin" | "Divergence" | "Write Guard" | "Budget";
  title: string;
  detail: string;
  stepSeq?: number;
}

export function analyzeRunAnomalies(
  run: DevRunDetail,
  parent?: DevRunDetail | undefined,
): RuntimeSignal[] {
  const signals: RuntimeSignal[] = [];
  const totalTokens = run.input_tokens + run.output_tokens;

  // 1. Repeated tool / retry spin detection (same tool >= minSpinRepeats OR identical repeated inputs)
  const countsByName = new Map<string, number[]>();
  const seenPayloads = new Map<string, number[]>();
  for (const span of run.spans) {
    const seqs = countsByName.get(span.name) ?? [];
    seqs.push(span.seq);
    countsByName.set(span.name, seqs);
    const sig = `${span.name}:${JSON.stringify(span.input ?? null)}`;
    const sigSeqs = seenPayloads.get(sig) ?? [];
    sigSeqs.push(span.seq);
    seenPayloads.set(sig, sigSeqs);
  }

  for (const [toolName, seqs] of countsByName) {
    if (seqs.length >= RUNTIME_GUARD_THRESHOLDS.minSpinRepeats) {
      signals.push({
        id: `spin-${toolName}`,
        severity: "violation",
        category: "Token Spin",
        title: `Repeated tool loop: ${toolName} (${seqs.length}×)`,
        detail: `Called at steps ${seqs.map((n) => `#${n}`).join(", ")}. Repeated calls to the same tool often indicate retry spin or missing termination criteria.`,
        stepSeq: seqs[0]!,
      });
    }
  }

  for (const [sig, seqs] of seenPayloads) {
    if (seqs.length >= 2) {
      const toolName = sig.split(":")[0] || "step";
      if (!signals.some((s) => s.id === `spin-${toolName}`)) {
        signals.push({
          id: `dup-${toolName}-${seqs[0]}`,
          severity: "unknown",
          category: "Token Spin",
          title: `Duplicate call signature on ${toolName} (${seqs.length}×)`,
          detail: `Steps ${seqs.map((n) => `#${n}`).join(", ")} invoked ${toolName} with identical input payload.`,
          stepSeq: seqs[0]!,
        });
      }
    }
  }

  // 2. Token budget & single-step dominance
  if (totalTokens > RUNTIME_GUARD_THRESHOLDS.maxTokensPerRun) {
    signals.push({
      id: "budget-total",
      severity: "violation",
      category: "Budget",
      title: `Token budget exceeded (${totalTokens.toLocaleString()} tok)`,
      detail: `Exceeds configured ceiling of ${RUNTIME_GUARD_THRESHOLDS.maxTokensPerRun.toLocaleString()} tokens per execution.`,
    });
  } else if (totalTokens > 0 && run.spans.length > 1) {
    const heaviest = run.spans.reduce((best, s) =>
      s.input_tokens + s.output_tokens > best.input_tokens + best.output_tokens ? s : best,
    );
    const heavyTokens = heaviest.input_tokens + heaviest.output_tokens;
    const share = heavyTokens / totalTokens;
    if (share >= RUNTIME_GUARD_THRESHOLDS.maxStepTokenShare) {
      signals.push({
        id: `spike-${heaviest.seq}`,
        severity: "unknown",
        category: "Budget",
        title: `Token concentration on #${heaviest.seq} ${heaviest.name} (${Math.round(share * 100)}%)`,
        detail: `${heavyTokens.toLocaleString()} of ${totalTokens.toLocaleString()} total tokens consumed in one step.`,
        stepSeq: heaviest.seq,
      });
    }
  }

  // 3. Security-masking / divergence patterns in step outputs or errors
  for (const span of run.spans) {
    const haystack = `${JSON.stringify(span.output ?? "")} ${JSON.stringify(span.input ?? "")}`.toLowerCase();
    const matched = RUNTIME_GUARD_THRESHOLDS.maskingPatterns.find((p) => {
      if (p === "suppression_directives") {
        return /"suppression_directives"\s*:\s*[1-9]/.test(haystack);
      }
      return haystack.includes(p);
    });
    if (matched) {
      signals.push({
        id: `mask-${span.seq}`,
        severity: "violation",
        category: "Divergence",
        title: `Security-masking signal at #${span.seq} ${span.name}`,
        detail: `Detected "${matched}" in payload — verify the agent fixed root cause rather than silencing checks.`,
        stepSeq: span.seq,
      });
    }
  }

  // 4. Write-lock & error spikes
  const blockedWrites = run.spans.filter((s) => s.status === "blocked");
  if (blockedWrites.length > 0) {
    signals.push({
      id: "write-lock-blocked",
      severity: "clear",
      category: "Write Guard",
      title: `Write Lock stopped ${blockedWrites.length} live side effect${blockedWrites.length === 1 ? "" : "s"}`,
      detail: `Blocked ${blockedWrites.map((s) => `#${s.seq} ${s.name}`).join(", ")} with 0 live writes executed.`,
      stepSeq: blockedWrites[0]!.seq,
    });
  }

  const errorSpans = run.spans.filter((s) => s.status === "error");
  if (errorSpans.length >= RUNTIME_GUARD_THRESHOLDS.maxErrorSpans) {
    signals.push({
      id: "error-spike",
      severity: "violation",
      category: "Divergence",
      title: `${errorSpans.length} failing steps recorded`,
      detail: `Failed at ${errorSpans.map((s) => `#${s.seq} ${s.name}`).join(", ")}.`,
      stepSeq: errorSpans[0]!.seq,
    });
  }

  // 5. Counterfactual Trace Auditing (CTA) behavioral shifts vs. parent (arXiv:2605.11946 & arXiv:2601.15075)
  if (parent) {
    const parentTokens = parent.input_tokens + parent.output_tokens;
    const tokenDelta = totalTokens - parentTokens;
    const stepDelta = run.spans.length - parent.spans.length;
    const sameDecision = JSON.stringify(parent.decision) === JSON.stringify(run.decision);
    const sameEvidence = parent.evidence_status === run.evidence_status;
    const divergedSpans = run.spans.filter((s) => {
      const prev = parent.spans.find((p) => p.seq === s.seq);
      return !prev || prev.name !== s.name || s.overridden || JSON.stringify(prev.output) !== JSON.stringify(s.output);
    });

    if (sameDecision && sameEvidence && divergedSpans.length > 0) {
      signals.push({
        id: "cta-silent-divergence",
        severity: "unknown",
        category: "Divergence",
        title: `Silent path divergence (${divergedSpans.length} step${divergedSpans.length === 1 ? "" : "s"} shifted with same verdict)`,
        detail: `Final decision stayed unchanged while intermediate execution diverged — Counterfactual Trace Auditing flags hidden behavioral shifts missed by pass-rate checks.`,
        stepSeq: divergedSpans[0]!.seq,
      });
    }

    const parentWrites = new Set(parent.spans.filter((s) => s.effect !== "read").map((s) => s.name));
    const newWrites = run.spans.filter((s) => s.effect !== "read" && !parentWrites.has(s.name));
    if (newWrites.length > 0) {
      signals.push({
        id: "cta-off-task-write",
        severity: "violation",
        category: "Divergence",
        title: `Off-task write tool introduced: ${newWrites.map((s) => s.name).join(", ")}`,
        detail: `Fork invoked side-effect tool(s) not present in the original recorded run.`,
        stepSeq: newWrites[0]!.seq,
      });
    }

    if (parent.spans.length > 0 && stepDelta >= 2 && stepDelta / parent.spans.length >= 0.3) {
      signals.push({
        id: "cta-excess-planning",
        severity: "unknown",
        category: "Token Spin",
        title: `Excess planning / step bloat (+${stepDelta} steps vs. original)`,
        detail: `Execution expanded from ${parent.spans.length} to ${run.spans.length} steps.`,
      });
    }

    if (tokenDelta > 0 && parentTokens > 0 && tokenDelta / parentTokens > 0.25) {
      signals.push({
        id: "fork-token-growth",
        severity: "unknown",
        category: "Budget",
        title: `Fork increased token use by +${tokenDelta.toLocaleString()} tok`,
        detail: `Compared to original (${parentTokens.toLocaleString()} tok, ${parent.spans.length} steps vs. ${run.spans.length} steps, ${stepDelta >= 0 ? "+" : ""}${stepDelta}).`,
      });
    }

    if (parent.evidence_status === "violation" && run.evidence_status === "clear") {
      signals.push({
        id: "cta-recovery-verified",
        severity: "clear",
        category: "Write Guard",
        title: "Counterfactual recovery verified (violation → clear)",
        detail: "Intervention resolved the policy violation in Safe Replay with 0 live writes executed.",
      });
    }
  }

  return signals;
}

export function RuntimeGuardrailsCard({
  run,
  parent,
  onSelectStep,
}: {
  run: DevRunDetail;
  parent?: DevRunDetail | undefined;
  onSelectStep: (seq: number) => void;
}) {
  const signals = analyzeRunAnomalies(run, parent);
  const violations = signals.filter((s) => s.severity === "violation").length;
  const totalTokens = run.input_tokens + run.output_tokens;

  return (
    <Card aria-label="Runtime guardrails and anomaly diagnostics">
      <CardHeader className="flex flex-row flex-wrap items-start justify-between gap-3 border-b border-border pb-4">
        <div className="space-y-1">
          <CardTitle className="flex items-center gap-2">
            {violations > 0 ? (
              <ShieldAlert size={16} className="text-destructive" aria-hidden="true" />
            ) : (
              <ShieldCheck size={16} className="text-primary" aria-hidden="true" />
            )}
            Runtime guardrails &amp; token spin diagnostics
          </CardTitle>
          <CardDescription>
            Automatic detection for tool retry loops, token budget spikes, security-masking divergence, and Write Lock enforcement.
          </CardDescription>
        </div>
        <UiBadge variant={violations > 0 ? "violation" : "clear"}>
          {violations > 0 ? `${violations} alert${violations === 1 ? "" : "s"}` : "No spin or divergence"}
        </UiBadge>
      </CardHeader>
      <CardContent className="space-y-4 pt-5">
        <div className="grid gap-3 sm:grid-cols-3">
          <div className="border border-border bg-background p-3">
            <p className="font-mono text-[10px] tracking-wider text-muted-foreground uppercase">
              Token budget
            </p>
            <p className="mt-1 font-mono text-sm font-semibold text-foreground">
              {totalTokens.toLocaleString()} / {RUNTIME_GUARD_THRESHOLDS.maxTokensPerRun.toLocaleString()} tok
            </p>
          </div>
          <div className="border border-border bg-background p-3">
            <p className="font-mono text-[10px] tracking-wider text-muted-foreground uppercase">
              Steps / Latency
            </p>
            <p className="mt-1 font-mono text-sm font-semibold text-foreground">
              {run.spans.length} steps · {Math.round(run.latency_ms)} ms
            </p>
          </div>
          <div className="border border-border bg-background p-3">
            <p className="font-mono text-[10px] tracking-wider text-muted-foreground uppercase">
              Write effects
            </p>
            <p className="mt-1 font-mono text-sm font-semibold text-foreground">
              {run.spans.filter((s) => s.effect !== "read").length} guarded ({run.spans.filter((s) => s.status === "blocked").length} blocked)
            </p>
          </div>
        </div>

        {signals.length === 0 ? (
          <div className="flex items-center gap-2 border border-border bg-background px-3.5 py-3 text-xs text-muted-foreground">
            <Zap size={14} className="shrink-0 text-primary" aria-hidden="true" />
            <span>
              Zero retry loops, zero token budget overruns, and zero security-masking signals detected across {run.spans.length} recorded step{run.spans.length === 1 ? "" : "s"}.
            </span>
          </div>
        ) : (
          <ul className="space-y-2">
            {signals.map((sig) => (
              <li
                key={sig.id}
                className="flex flex-wrap items-center justify-between gap-3 border border-border bg-background px-3.5 py-3"
              >
                <div className="min-w-0 flex-1 space-y-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <UiBadge variant={sig.severity}>{sig.category}</UiBadge>
                    <strong className="flex items-center gap-1.5 text-xs font-semibold text-foreground">
                      {sig.category === "Token Spin" ? (
                        <Repeat size={12} className="text-primary" aria-hidden="true" />
                      ) : (
                        <AlertTriangle size={12} className="text-primary" aria-hidden="true" />
                      )}
                      {sig.title}
                    </strong>
                  </div>
                  <p className="text-xs text-muted-foreground">{sig.detail}</p>
                </div>
                {sig.stepSeq !== undefined && (
                  <Button
                    type="button"
                    variant="outline"
                    onClick={() => onSelectStep(sig.stepSeq!)}
                  >
                    Inspect #{sig.stepSeq}
                  </Button>
                )}
              </li>
            ))}
          </ul>
        )}
      </CardContent>
    </Card>
  );
}
