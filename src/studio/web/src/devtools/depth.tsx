/**
 * Plain-English Diagnostic Summary + Frontier-to-Open-Weights Depth Ladder for Studio DevTools.
 * Built 100% on official shadcn Card, UiBadge, and Button primitives with zero legacy CSS.
 */
import { ArrowRight, Sparkles } from "lucide-react";
import { UiBadge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Icon } from "../shared/ui";
import { useWorkspace } from "../workspace/context";
import { href } from "../workspace/hooks";
import type { DevRunDetail, DevSpan, FixSuggestion, RunComparison } from "./types";

const OPEN_WEIGHT_PATTERNS = [
  "qwen",
  "llama",
  "deepseek",
  "mistral",
  "gemma",
  "olmo",
  "open_weights",
  "ollama",
  "vllm",
];

export function detectModelTier(run: DevRunDetail): {
  model: string | null;
  tier: "open-weights" | "frontier" | "unlabelled";
} {
  const modelSpan = run.spans.find((s) => s.model);
  const model = modelSpan?.model ?? null;
  if (!model) return { model: null, tier: "unlabelled" };
  const lower = model.toLowerCase();
  if (OPEN_WEIGHT_PATTERNS.some((p) => lower.includes(p))) {
    return { model, tier: "open-weights" };
  }
  return { model, tier: "frontier" };
}

export function DiagnosticSummary({
  run,
  parent,
  diff,
  suggestions,
  onSelectStep,
  onStartFork,
  onAutoLocalize,
  onOpenAudit,
  localizing,
  canEdit,
}: {
  run: DevRunDetail;
  parent: DevRunDetail | undefined;
  diff: RunComparison | undefined;
  suggestions?: FixSuggestion[] | undefined;
  onSelectStep: (seq: number) => void;
  onStartFork: (seq: number) => void;
  onAutoLocalize?: (() => void) | undefined;
  onOpenAudit?: (() => void) | undefined;
  localizing?: boolean | undefined;
  canEdit: boolean;
}) {
  const blocked = run.spans.filter((s) => s.status === "blocked");
  const overridden = run.spans.find((s) => s.overridden);
  const writes = run.spans.filter(
    (s) => s.effect === "write" || s.effect === "external",
  );
  const reads = run.spans.filter(
    (s) => s.kind === "retrieval" || s.effect === "read",
  );
  const topSuggestion = suggestions?.[0];
  const suggestedSpan = topSuggestion
    ? run.spans.find(
        (s) => s.id === topSuggestion.span_id || s.seq === topSuggestion.seq,
      )
    : undefined;
  const candidate: DevSpan | undefined =
    overridden ??
    suggestedSpan ??
    blocked[0] ??
    reads.find((s) => s.seq > 0) ??
    run.spans.find((s) => s.kind === "model") ??
    run.spans[0];

  const decisionText =
    typeof run.decision === "string"
      ? run.decision
      : (run.decisionJson ?? "No decision recorded");

  const isFork = Boolean(parent);
  const evStatus = run.evidence_status;
  const evBad = evStatus === "violation" || evStatus === "contradicted";
  const evGood = evStatus === "clear" || evStatus === "supported";
  const expectedDecision =
    run.evidence && typeof run.evidence.expected_decision === "string"
      ? run.evidence.expected_decision
      : null;
  const review =
    run.recordReview && run.recordReview.state === "recomputed"
      ? run.recordReview
      : null;

  const badgeVariant: "clear" | "violation" | "unknown" = evBad
    ? "violation"
    : blocked.length > 0 || evGood
      ? "clear"
      : "unknown";
  const badgeLabel = evBad
    ? `Evidence ${evStatus}`
    : blocked.length > 0
      ? "Write lock verified · 0 live writes"
      : evGood
        ? isFork
          ? `Safe replay · ${evStatus}`
          : `Evidence ${evStatus}`
        : isFork
          ? "Safe replay"
          : "Recorded trace";

  const whatHappened = isFork
    ? `Safe replay produced "${decisionText}"${evStatus ? ` (evidence: ${evStatus})` : ""} — ${diff?.replayed_steps ?? 0} step replayed, ${blocked.length} live write blocked.`
    : evBad
      ? `Recorded run decided "${decisionText}", but independent evidence flagged ${evStatus}${expectedDecision ? ` (expected "${expectedDecision}")` : ""}.`
      : `Recorded run decided "${decisionText}" across ${run.spans.length} steps (${writes.length} ${writes.length === 1 ? "write boundary" : "write boundaries"}${evStatus ? `, evidence: ${evStatus}` : ""}).`;

  const causeText = overridden
    ? `Step #${overridden.seq} (${overridden.name}) was patched in this replay${diff && diff.summary.decision.original !== diff.summary.decision.experiment ? `, flipping the decision from ${JSON.stringify(diff.summary.decision.original)} to ${JSON.stringify(diff.summary.decision.experiment)}` : ""}${diff && diff.summary.evidence.original !== diff.summary.evidence.experiment ? ` and evidence from ${String(diff.summary.evidence.original)} to ${String(diff.summary.evidence.experiment)}` : ""}.`
    : topSuggestion
      ? `Top suspect: step #${topSuggestion.seq} (${topSuggestion.name}) — ${topSuggestion.reasons.slice(0, 2).join("; ")}.`
      : blocked[0]
        ? `Write lock stopped step #${blocked[0].seq} (${blocked[0].name}) before any real side effect could execute.`
        : review &&
            (review.verdict === "violation" || review.reason === "contradicted")
          ? `Record check (${review.source}): "${review.field}" was ${review.fact ?? "missing"}, contradicting claim ${review.claim}.`
          : candidate
            ? `Inspect step #${candidate.seq} (${candidate.name}) or open Why & Audit to attribute field-level drivers even on passing runs.`
            : "Record at least one instrumented step to investigate a decision.";

  const fixText = isFork
    ? evGood
      ? "This override clears the evidence check. Apply the fix in your agent code, then run Recheck current agent (no override) to confirm the fix holds."
      : "If the new decision resolves the issue, run Causal Bisect to verify repeatability, apply the fix in code, and recheck without overrides."
    : topSuggestion?.suggestedOverrideJson
      ? `Auto-localize can test the suggested patch on #${topSuggestion.seq} (${topSuggestion.name}) in a guarded fork (0 live writes) without crafting JSON by hand.`
      : candidate
        ? `Patch step #${candidate.seq} (${candidate.name}) in Safe Replay, or run Why & Audit to test field ablations and ranked-context susceptibility (0 live writes).`
        : "Wrap tools with @vitryc.tool(effect='read' | 'write') and re-record.";

  return (
    <Card className="border-t-2 border-t-primary" aria-label="Plain-English diagnosis">
      <CardHeader className="flex flex-row flex-wrap items-start justify-between gap-3 border-b border-border pb-4">
        <div className="space-y-1">
          <p className="font-mono text-[10px] font-semibold tracking-widest text-primary uppercase">
            Plain-English diagnosis
          </p>
          <CardTitle>What happened, cause &amp; next step</CardTitle>
        </div>
        <UiBadge variant={badgeVariant}>{badgeLabel}</UiBadge>
      </CardHeader>
      <CardContent className="grid gap-4 pt-5 md:grid-cols-3">
        <div className="space-y-1.5 border-t border-border pt-3 md:border-t-0 md:pt-0">
          <p className="font-mono text-[10px] font-semibold tracking-wider text-muted-foreground uppercase">
            1 · What happened
          </p>
          <p className="text-xs leading-relaxed text-foreground/90">{whatHappened}</p>
        </div>
        <div className="space-y-1.5 border-t border-border pt-3 md:border-t-0 md:border-l md:pt-0 md:pl-4">
          <p className="font-mono text-[10px] font-semibold tracking-wider text-muted-foreground uppercase">
            2 · Likely / confirmed cause
          </p>
          <p className="text-xs leading-relaxed text-foreground/90">{causeText}</p>
        </div>
        <div className="space-y-3 border-t border-border pt-3 md:border-t-0 md:border-l md:pt-0 md:pl-4">
          <div className="space-y-1.5">
            <p className="font-mono text-[10px] font-semibold tracking-wider text-muted-foreground uppercase">
              3 · Verify &amp; audit
            </p>
            <p className="text-xs leading-relaxed text-foreground/90">{fixText}</p>
          </div>
          {candidate && (
            <div className="flex flex-wrap items-center gap-2">
              {canEdit &&
              !isFork &&
              evBad &&
              topSuggestion?.suggestedOverrideJson &&
              onAutoLocalize ? (
                <>
                  <Button
                    type="button"
                    variant="default"
                    disabled={localizing}
                    onClick={onAutoLocalize}
                  >
                    {localizing ? "Localizing…" : "Auto-localize fix"}
                  </Button>
                  <Button
                    type="button"
                    variant="outline"
                    onClick={() => onStartFork(candidate.seq)}
                  >
                    <Icon name="devtools" /> Patch &amp; replay
                  </Button>
                </>
              ) : (
                <>
                  {canEdit && (
                    <Button
                      type="button"
                      variant="default"
                      onClick={() => onStartFork(candidate.seq)}
                    >
                      <Icon name="devtools" /> Patch &amp; replay
                    </Button>
                  )}
                  {onOpenAudit && (
                    <Button type="button" variant="outline" onClick={onOpenAudit}>
                      <Sparkles size={14} aria-hidden="true" />
                      Why &amp; Audit
                    </Button>
                  )}
                </>
              )}
              <Button
                type="button"
                variant="ghost"
                onClick={() => onSelectStep(candidate.seq)}
              >
                Inspect #{candidate.seq}
              </Button>
            </div>
          )}
        </div>
      </CardContent>
    </Card>
  );
}

export function DepthBridge({ run }: { run: DevRunDetail }) {
  const { project } = useWorkspace();
  const { model, tier } = detectModelTier(run);
  const writeCount = run.spans.filter(
    (s) => s.effect === "write" || s.effect === "external",
  ).length;
  const isOpenWeights = tier === "open-weights";

  const rungs = [
    {
      num: "01",
      title: "Tools & Write Lock",
      desc: `Reuse matching reads and guard ${writeCount} write ${writeCount === 1 ? "boundary" : "boundaries"} at 0 live writes by default.`,
      active: true,
    },
    {
      num: "02",
      title: "Prompts, Context & Model Swaps",
      desc: "Swap instructions, perturb ranked context, or compare Claude, OpenAI, Gemini, Hugging Face, and Qwen on one frozen prefix.",
      active: true,
    },
    {
      num: "03",
      title: "Declarative Policy & Two-Clock Evidence",
      desc: "Verify decisions against independent facts (clear, violation, unknown) — never LLM self-grading.",
      active: true,
    },
    {
      num: "04",
      title: "Weights, Logits & Layer Activations (Neural Lab)",
      desc: isOpenWeights
        ? "Open-weight checkpoint detected — run activation patching, steering vectors, and layer sweeps inside Studio Neural Lab."
        : "Closed frontier APIs hide internal tensors (never faked). Switch to OLMo, Qwen, Llama, or DeepSeek to unlock Neural Lab probes.",
      active: isOpenWeights,
      isNeural: true,
    },
  ];

  return (
    <Card aria-label="Frontier to Open-Weights depth ladder">
      <CardHeader className="flex flex-row flex-wrap items-center justify-between gap-3 border-b border-border pb-4">
        <div className="space-y-1">
          <div className="flex flex-wrap items-center gap-2">
            <CardTitle>Intervention depth ladder</CardTitle>
            <UiBadge variant={isOpenWeights ? "clear" : "default"}>
              {isOpenWeights ? "Open weights" : "Frontier API"}
            </UiBadge>
          </div>
          <CardDescription>
            {model ? `${model} · ` : ""}
            {isOpenWeights
              ? "Layers 01–04 unlocked including live Hugging Face / vLLM activation probes."
              : "Layers 01–03 active now; switch to an open-weight checkpoint for Layer 04 Neural Lab."}
          </CardDescription>
        </div>
        <Button asChild variant="outline">
          <a href={href(project.id, "neural")}>
            <Icon name="neural" />
            Open Neural Lab
            <ArrowRight size={14} aria-hidden="true" />
          </a>
        </Button>
      </CardHeader>
      <CardContent className="space-y-2 pt-5">
        {rungs.map((rung) => (
          <div
            key={rung.num}
            className={`grid grid-cols-[2.25rem_minmax(0,1fr)_auto] items-center gap-3 border p-3 ${
              rung.isNeural && !rung.active
                ? "border-dashed border-border bg-card"
                : rung.isNeural && rung.active
                  ? "border-primary bg-primary/5"
                  : "border-border bg-background"
            }`}
          >
            <span className="font-mono text-xs font-bold text-primary">
              {rung.num}
            </span>
            <div className="min-w-0">
              <p className="text-xs font-semibold text-foreground">{rung.title}</p>
              <p className="mt-0.5 text-xs text-muted-foreground">{rung.desc}</p>
            </div>
            {rung.isNeural ? (
              <Button asChild variant="outline" size="xs">
                <a href={href(project.id, "neural")}>Open</a>
              </Button>
            ) : (
              <UiBadge variant="clear">Active</UiBadge>
            )}
          </div>
        ))}
      </CardContent>
    </Card>
  );
}
