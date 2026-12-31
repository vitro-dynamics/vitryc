/**
 * Plain-English Diagnostic Summary + Frontier-to-Open-Weights Depth Ladder for Studio DevTools.
 *
 * Bridges:
 *   1. What happened -> Likely / Confirmed cause -> How to fix (actionable drill-down)
 *   2. Honest 4-layer intervention ladder from Closed Frontier APIs down to Open-Weight Neural Lab
 */
import { Card, CardContent, CardHeader } from "../components/ui/card";
import { UiBadge } from "../components/ui/badge";
import { Button } from "../components/ui/button";
import { Icon } from "../shared/ui";
import type { DevRunDetail, DevSpan, FixSuggestion, RunComparison } from "./types";

const OPEN_WEIGHT_PATTERNS = ["qwen", "llama", "deepseek", "mistral", "gemma", "open_weights", "ollama", "vllm"];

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
  localizing?: boolean | undefined;
  canEdit: boolean;
}) {
  const blocked = run.spans.filter((s) => s.status === "blocked");
  const overridden = run.spans.find((s) => s.overridden);
  const writes = run.spans.filter((s) => s.effect === "write" || s.effect === "external");
  const reads = run.spans.filter((s) => s.kind === "retrieval" || s.effect === "read");
  const topSuggestion = suggestions?.[0];
  const suggestedSpan = topSuggestion
    ? run.spans.find((s) => s.id === topSuggestion.span_id || s.seq === topSuggestion.seq)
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
      : run.decisionJson ?? "No decision recorded";

  const isFork = Boolean(parent);
  const evStatus = run.evidence_status;
  const evBad = evStatus === "violation" || evStatus === "contradicted";
  const evGood = evStatus === "clear" || evStatus === "supported";
  const expectedDecision =
    run.evidence && typeof run.evidence.expected_decision === "string"
      ? run.evidence.expected_decision
      : null;
  const review = run.recordReview && run.recordReview.state === "recomputed" ? run.recordReview : null;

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
        : review && (review.verdict === "violation" || review.reason === "contradicted")
          ? `Record check (${review.source}): "${review.field}" was ${review.fact ?? "missing"}, contradicting claim ${review.claim}.`
          : candidate
            ? `Inspect step #${candidate.seq} (${candidate.name}) — upstream reads and model inputs are the primary place to test a counterfactual override.`
            : "Record at least one instrumented step to investigate a decision.";

  const fixText = isFork
    ? evGood
      ? "This override clears the evidence check. Apply the fix in your agent code, then run Recheck current agent (no override) to confirm the fix holds."
      : "If the new decision resolves the issue, run Causal Bisect to check repeatability, apply the fix in code, and recheck without overrides."
    : topSuggestion?.suggestedOverrideJson
      ? `Auto-localize can test the suggested patch on #${topSuggestion.seq} (${topSuggestion.name}) in a guarded fork (0 live writes) without crafting JSON by hand.`
      : candidate
        ? `Patch step #${candidate.seq} (${candidate.name}) with a corrected output or swap models in Safe Replay (wrapped writes stay blocked at 0 live writes).`
        : "Wrap tools with @vitryc.tool(effect='read' | 'write') and re-record.";

  return (
    <Card className="diag-card" aria-label="Plain-English diagnosis">
      <CardHeader className="diag-head">
        <div>
          <span className="diag-kicker mono">PLAIN-ENGLISH DIAGNOSIS</span>
          <h3>What happened, cause &amp; how to fix</h3>
        </div>
        <UiBadge variant={badgeVariant}>{badgeLabel}</UiBadge>
      </CardHeader>
      <CardContent className="diag-grid">
        <div className="diag-col">
          <div className="diag-label mono">1 · What happened</div>
          <p>{whatHappened}</p>
        </div>
        <div className="diag-col">
          <div className="diag-label mono">2 · Likely / confirmed cause</div>
          <p>{causeText}</p>
        </div>
        <div className="diag-col">
          <div className="diag-label mono">3 · How to fix &amp; verify</div>
          <p>{fixText}</p>
          {candidate && (
            <div className="mt-3 flex flex-wrap items-center gap-2">
              {canEdit && !isFork && evBad && topSuggestion?.suggestedOverrideJson && onAutoLocalize ? (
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
                    <Icon name="devtools" /> Patch &amp; safe replay
                  </Button>
                  <Button
                    type="button"
                    variant="ghost"
                    onClick={() => onSelectStep(candidate.seq)}
                  >
                    Inspect #{candidate.seq} {candidate.name}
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
                      <Icon name="devtools" /> Patch &amp; safe replay
                    </Button>
                  )}
                  <Button
                    type="button"
                    variant="outline"
                    onClick={() => onSelectStep(candidate.seq)}
                  >
                    Inspect #{candidate.seq} {candidate.name}
                  </Button>
                </>
              )}
            </div>
          )}
        </div>
      </CardContent>
    </Card>
  );
}

export function DepthBridge({ run }: { run: DevRunDetail }) {
  const { model, tier } = detectModelTier(run);
  const writeCount = run.spans.filter((s) => s.effect === "write" || s.effect === "external").length;
  const isOpenWeights = tier === "open-weights";

  return (
    <details className="depth-bridge" aria-label="Frontier to Open-Weights depth ladder">
      <summary className="depth-summary">
        <span>
          <strong className="mono">
            {isOpenWeights ? "Open Weights" : "Frontier API"}
          </strong>{" "}
          {model ? `· ${model}` : "· Tools, Prompts & Policy active"}
          {" · "}
          <span className="minor">
            {isOpenWeights
              ? "Weights, logits & activations unlocked"
              : "Switch to open weights to unlock Neural Lab"}
          </span>
        </span>
        <span className="depth-summary-actions">
          <a
            className="button small"
            href="/tools/Neural.html"
            target="_blank"
            rel="noopener noreferrer"
            onClick={(e) => e.stopPropagation()}
          >
            <Icon name="neural" /> Neural Lab
          </a>
        </span>
      </summary>
      <div className="depth-ladder">
        <div className="depth-rung active">
          <div className="depth-num mono">01</div>
          <div>
            <strong>Tools &amp; Write Lock</strong>
            <p className="minor">
              Reuse matching reads and guard {writeCount} write boundary{writeCount === 1 ? "" : " boundaries"} by default.
            </p>
          </div>
          <span className="pill ok mono">Active</span>
        </div>

        <div className="depth-rung active">
          <div className="depth-num mono">02</div>
          <div>
            <strong>Prompts, Context &amp; Model Swaps</strong>
            <p className="minor">
              Swap instructions or compare Claude, OpenAI, Gemini, HuggingFace, and Qwen on one frozen prefix.
            </p>
          </div>
          <span className="pill ok mono">Active</span>
        </div>

        <div className="depth-rung active">
          <div className="depth-num mono">03</div>
          <div>
            <strong>Declarative Policy &amp; Point-in-Time Evidence</strong>
            <p className="minor">
              Verify decisions against independent facts (`clear`, `violation`, `unknown`) — never LLM self-grading.
            </p>
          </div>
          <span className="pill ok mono">Active</span>
        </div>

        <div className={`depth-rung ${isOpenWeights ? "active neural-hot" : "boundary"}`}>
          <div className="depth-num mono">04</div>
          <div>
            <strong>Weights, Token Logits &amp; Layer Activations (Neural Lab)</strong>
            <p className="minor">
              {isOpenWeights
                ? "Open-weight checkpoint detected — run controlled logit steering, residual patching, and LoRA weight checks."
                : "Closed frontier APIs hide internal tensors (never faked). Use Qwen3, Llama 3, or DeepSeek to patch weights, logits, and activations."}
            </p>
          </div>
          <a className="button small" href="/tools/Neural.html" target="_blank" rel="noopener noreferrer">
            <Icon name="neural" /> Open
          </a>
        </div>
      </div>
    </details>
  );
}
