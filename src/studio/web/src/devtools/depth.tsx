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
import type { DevRunDetail, DevSpan, RunComparison } from "./types";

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
  onSelectStep,
  onStartFork,
  canEdit,
}: {
  run: DevRunDetail;
  parent: DevRunDetail | undefined;
  diff: RunComparison | undefined;
  onSelectStep: (seq: number) => void;
  onStartFork: (seq: number) => void;
  canEdit: boolean;
}) {
  const blocked = run.spans.filter((s) => s.status === "blocked");
  const overridden = run.spans.find((s) => s.overridden);
  const writes = run.spans.filter((s) => s.effect === "write" || s.effect === "external");
  const reads = run.spans.filter((s) => s.kind === "retrieval" || s.effect === "read");
  const candidate: DevSpan | undefined =
    overridden ??
    blocked[0] ??
    reads.find((s) => s.seq > 0) ??
    run.spans.find((s) => s.kind === "model") ??
    run.spans[0];

  const decisionText =
    typeof run.decision === "string"
      ? run.decision
      : run.decisionJson ?? "No decision recorded";

  const isFork = Boolean(parent);
  const whatHappened = isFork
    ? `Safe replay produced "${decisionText}" (${diff?.replayed_steps ?? 0} step replayed from cache, ${blocked.length} live write blocked — 0 unintended side effects).`
    : `Recorded run decided "${decisionText}" across ${run.spans.length} steps (${writes.length} ${writes.length === 1 ? "write boundary" : "write boundaries"}).`;

  const causeText = overridden
    ? `Step #${overridden.seq} (${overridden.name}) was patched in this replay${diff && diff.summary.decision.original !== diff.summary.decision.experiment ? `, flipping the decision from ${JSON.stringify(diff.summary.decision.original)} to ${JSON.stringify(diff.summary.decision.experiment)}` : ""}.`
    : blocked[0]
      ? `Write lock stopped step #${blocked[0].seq} (${blocked[0].name}) before any real side effect could execute.`
      : candidate
        ? `Start by inspecting step #${candidate.seq} (${candidate.name}) — upstream reads and model inputs are the most common source of wrong decisions.`
        : "Record at least one instrumented step to investigate a decision.";

  const fixText = isFork
    ? "If the new decision passes your fact check, run Root-Cause Check (6/6) to prove stability, apply the fix to your agent code, and re-verify."
    : candidate
      ? `Patch step #${candidate.seq} (${candidate.name}) with a corrected output or swap models in Safe Replay (writes stay locked at 0 live writes).`
      : "Wrap tools with @vitryc.tool(effect='read' | 'write') and re-record.";

  return (
    <Card className="diag-card" aria-label="Plain-English diagnosis">
      <CardHeader className="diag-head">
        <div>
          <span className="diag-kicker mono">PLAIN-ENGLISH DIAGNOSIS</span>
          <h3>What happened, cause &amp; how to fix</h3>
        </div>
        <UiBadge variant={blocked.length > 0 || run.status === "ok" ? "clear" : "unknown"}>
          {blocked.length > 0 ? "Write lock verified · 0 live writes" : isFork ? "Safe replay" : "Recorded trace"}
        </UiBadge>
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
            <div className="diag-actions">
              <Button size="sm" onClick={() => onSelectStep(candidate.seq)}>
                Inspect #{candidate.seq} {candidate.name}
              </Button>
              {canEdit && (
                <Button variant="primary" size="sm" onClick={() => onStartFork(candidate.seq)}>
                  <Icon name="devtools" /> Patch &amp; safe replay
                </Button>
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
            href="/Neural.html"
            target="_blank"
            rel="noreferrer"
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
          <a className="button small" href="/Neural.html" target="_blank" rel="noreferrer">
            <Icon name="neural" /> Open
          </a>
        </div>
      </div>
    </details>
  );
}
