import {
  ArrowRight,
  GitBranch,
  Layers,
  Lock,
  Play,
  Scale,
  ShieldAlert,
  Sparkles,
} from "lucide-react";
import { useState } from "react";
import { UiBadge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { CodeBlock } from "@/components/ui/code-block";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { VerifyAssignCard } from "@/components/verify-assign";
import { ApiError } from "../client/api";
import { Notice } from "../shared/ui";
import { useWorkspace } from "../workspace/context";
import { href, useResource } from "../workspace/hooks";
import type {
  ContextAuditResult,
  DevRunDetail,
  RunAuditReport,
  RunComparison,
  ToolRobustnessResult,
} from "./types";

const PHASE_LABELS: Record<string, string> = {
  retrieve: "Retrieve",
  reason: "Reason",
  act: "Act",
  verify: "Verify",
};

function alignmentTone(
  alignment: string,
): "clear" | "violation" | "unknown" | "default" {
  if (alignment === "matched") return "clear";
  if (alignment === "shifted") return "default";
  if (alignment === "deleted") return "violation";
  return "unknown";
}

function tierTone(tier: string): "clear" | "violation" | "unknown" | "default" {
  if (tier === "low") return "clear";
  if (tier === "high") return "violation";
  if (tier === "moderate") return "unknown";
  return "default";
}

export function AuditPanel({
  run,
  parent,
  diff,
  canEdit,
  onSelectStep,
  onApplyPreset,
  refresh,
}: {
  run: DevRunDetail;
  parent: DevRunDetail | undefined;
  diff: RunComparison | undefined;
  canEdit: boolean;
  onSelectStep: (seq: number) => void;
  onApplyPreset: (seq: number, outputPayload: unknown, label: string) => void;
  refresh: () => void;
}) {
  const { api, project, notify } = useWorkspace();
  const auditResource = useResource(
    `audit:${run.id}`,
    0,
    async () => (await api.auditRun(run.id)) as RunAuditReport | null,
  );
  const [liveAttribution, setLiveAttribution] = useState<
    RunAuditReport["attribution"] | null
  >(null);
  const [contextResult, setContextResult] = useState<ContextAuditResult | null>(
    null,
  );
  const [robustnessResult, setRobustnessResult] = useState<ToolRobustnessResult | null>(
    null,
  );
  const [runningAttr, setRunningAttr] = useState(false);
  const [runningPairs, setRunningPairs] = useState(false);
  const [runningCtx, setRunningCtx] = useState(false);
  const [runningTools, setRunningTools] = useState(false);
  const [actionError, setActionError] = useState("");

  const report = auditResource.data;
  const attribution = liveAttribution ?? report?.attribution ?? null;
  const phaseAlignment = diff?.summary.phase_alignment ?? [];
  const alignedSteps = diff?.summary.aligned_steps ?? [];
  const alignmentCounts = diff?.summary.alignment_counts;
  const behavioralShifts = diff?.summary.behavioral_shifts ?? [];

  async function handleLiveAttribution(withInteractions = false) {
    if (runningAttr || runningPairs) return;
    if (withInteractions) setRunningPairs(true);
    else setRunningAttr(true);
    setActionError("");
    try {
      const res = (await api.attributeRun(
        run.id,
        withInteractions,
      )) as RunAuditReport["attribution"] | null;
      if (res) {
        setLiveAttribution(res);
        notify(
          withInteractions
            ? `Degree-2 Walsh/Banzhaf pairwise check finished (${res.pairwise_interactions?.length ?? 0} pairs, 0 live writes).`
            : `Stage 2 counterfactual ablation finished (${res.counterfactual_trials.length} write-locked fork${res.counterfactual_trials.length === 1 ? "" : "s"}, 0 live writes).`,
        );
        refresh();
      }
    } catch (err) {
      setActionError(
        err instanceof ApiError
          ? err.message
          : "Live ablation requires a registered runner; structural Stage 1→2 attribution remains available below.",
      );
    } finally {
      setRunningAttr(false);
      setRunningPairs(false);
    }
  }

  async function handleToolRobustnessAudit() {
    if (runningTools) return;
    setRunningTools(true);
    setActionError("");
    try {
      const res = (await api.runToolRobustnessAudit(
        run.id,
      )) as ToolRobustnessResult | null;
      if (res) {
        setRobustnessResult(res);
        notify(
          res.mode === "executed"
            ? `Tool fault audit complete: ${res.cascade_failures} cascade failure${res.cascade_failures === 1 ? "" : "s"} (0 live writes).`
            : res.reason || "Prepared ToolRobustBench fault plan (no live runner attached).",
        );
        if (res.mode === "executed") refresh();
      }
    } catch (err) {
      setActionError(
        err instanceof ApiError
          ? err.message
          : "Could not execute tool robustness audit.",
      );
    } finally {
      setRunningTools(false);
    }
  }

  async function handleContextAudit() {
    if (runningCtx) return;
    setRunningCtx(true);
    setActionError("");
    try {
      const res = (await api.runContextAudit(
        run.id,
      )) as ContextAuditResult | null;
      if (res) {
        setContextResult(res);
        notify(
          res.mode === "executed"
            ? `Ranked-context audit complete: ${res.susceptibility_tier} susceptibility (0 live writes).`
            : res.reason || "Prepared ranked-context audit plan (no live runner attached).",
        );
        if (res.mode === "executed") refresh();
      }
    } catch (err) {
      setActionError(
        err instanceof ApiError
          ? err.message
          : "Could not execute ranked-context audit.",
      );
    } finally {
      setRunningCtx(false);
    }
  }

  const ciSnippet = `import vitryc

# Compose a deterministic policy and run a complete write-locked audit in one call
base = vitryc.policy(amount_cents={"max": 500_000}, kyc_status="verified")
strict = base.extend(country={"not": "NK"})

store = vitryc.ExecutionStore("traces.sqlite3")
report = vitryc.audit(
    "${run.id}",
    store=store,
    agent=my_agent,
    policy=strict,
    interactions=True,      # Grabisch et al. (2000) degree-2 Walsh/Banzhaf pairs
    tool_robustness=True,   # ToolRobustBench stage-wise fault perturbations
)
assert report["ci_pass"], f"Audit failed: {report['policy_verdict']}"`;

  return (
    <div className="space-y-5">
      {actionError && <Notice tone="bad">{actionError}</Notice>}

      {/* 1. Phase-Segmented Sequence Alignment (Zhou et al., arXiv:2605.11946) */}
      <Card aria-label="Semantic phase breakdown and trajectory alignment">
        <CardHeader className="flex flex-row flex-wrap items-start justify-between gap-3 border-b border-border pb-4">
          <div className="space-y-1">
            <CardTitle className="flex items-center gap-2">
              <Layers size={16} className="text-primary" aria-hidden="true" />
              {parent
                ? "Phase-aligned trajectory diff"
                : "Semantic phase breakdown"}
            </CardTitle>
            <CardDescription>
              {parent
                ? "Needleman-Wunsch alignment groups spans into Retrieve, Reason, Act, and Verify phases so inserted steps align cleanly instead of cascading false diffs."
                : "Goal-directed phase profile across this execution. Fork any step to compare phase alignment and silent behavioral shifts."}
            </CardDescription>
          </div>
          {alignmentCounts ? (
            <div className="flex flex-wrap items-center gap-1.5">
              <UiBadge variant="clear">{alignmentCounts.matched} matched</UiBadge>
              {alignmentCounts.shifted > 0 && (
                <UiBadge variant="default">
                  {alignmentCounts.shifted} shifted
                </UiBadge>
              )}
              {alignmentCounts.modified > 0 && (
                <UiBadge variant="unknown">
                  {alignmentCounts.modified} modified
                </UiBadge>
              )}
              {alignmentCounts.inserted > 0 && (
                <UiBadge variant="unknown">
                  +{alignmentCounts.inserted} inserted
                </UiBadge>
              )}
              {alignmentCounts.deleted > 0 && (
                <UiBadge variant="violation">
                  -{alignmentCounts.deleted} deleted
                </UiBadge>
              )}
            </div>
          ) : (
            <UiBadge variant="default">
              {run.spans.length} step{run.spans.length === 1 ? "" : "s"}
            </UiBadge>
          )}
        </CardHeader>
        <CardContent className="space-y-4 pt-5">
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            {(parent && phaseAlignment.length > 0
              ? phaseAlignment.map((row) => ({
                  phase: row.phase,
                  value: `${row.original_steps} → ${row.experiment_steps}`,
                  sub:
                    row.delta === 0
                      ? `${row.matched + row.shifted} aligned`
                      : `${row.delta > 0 ? "+" : ""}${row.delta} step${Math.abs(row.delta) === 1 ? "" : "s"}`,
                  changed: row.modified > 0 || row.inserted > 0 || row.deleted > 0,
                }))
              : (report?.phases ?? []).map((row) => ({
                  phase: row.phase,
                  value: String(row.count),
                  sub: row.count === 1 ? "span" : "spans",
                  changed: false,
                }))
            ).map((tile) => (
              <div
                key={tile.phase}
                className={`border bg-background p-3 ${tile.changed ? "border-primary/60" : "border-border"}`}
              >
                <p className="font-mono text-[10px] tracking-wider text-muted-foreground uppercase">
                  {PHASE_LABELS[tile.phase] ?? tile.phase}
                </p>
                <p className="mt-1 font-mono text-base font-semibold text-foreground">
                  {tile.value}
                </p>
                <p className="mt-0.5 font-mono text-[11px] text-muted-foreground">
                  {tile.sub}
                </p>
              </div>
            ))}
          </div>

          {behavioralShifts.length > 0 && (
            <div className="space-y-2">
              <p className="font-mono text-[10px] font-semibold tracking-widest text-muted-foreground uppercase">
                Behavioral shift patterns (Counterfactual Trace Auditing)
              </p>
              <ul className="space-y-2">
                {behavioralShifts.map((shift, idx) => (
                  <li
                    key={`${shift.pattern}-${idx}`}
                    className="flex flex-wrap items-center justify-between gap-2 border border-border bg-background px-3.5 py-2.5 text-xs"
                  >
                    <div className="flex min-w-0 flex-wrap items-center gap-2">
                      <UiBadge variant={shift.severity}>
                        {shift.pattern.replaceAll("_", " ")}
                      </UiBadge>
                      <span className="text-foreground">{shift.summary}</span>
                    </div>
                  </li>
                ))}
              </ul>
            </div>
          )}

          {parent && alignedSteps.length > 0 && (
            <div className="border border-border bg-background">
              <Table aria-label="Sequence-aligned steps">
                <TableHeader>
                  <TableRow className="bg-muted/60 hover:bg-muted/60">
                    <TableHead className="font-mono text-xs">Original → Fork</TableHead>
                    <TableHead className="font-mono text-xs">Step</TableHead>
                    <TableHead className="font-mono text-xs">Phase</TableHead>
                    <TableHead className="font-mono text-xs">Alignment</TableHead>
                    <TableHead className="text-right font-mono text-xs">Action</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {alignedSteps.map((row, idx) => {
                    const targetSeq = row.experiment_seq ?? row.original_seq;
                    return (
                      <TableRow key={`${row.name}-${idx}`}>
                        <TableCell className="font-mono text-xs text-muted-foreground">
                          {row.original_seq !== null ? `#${row.original_seq}` : "—"} →{" "}
                          {row.experiment_seq !== null ? `#${row.experiment_seq}` : "—"}
                        </TableCell>
                        <TableCell className="font-mono text-xs font-medium text-foreground">
                          {row.name}
                        </TableCell>
                        <TableCell className="font-mono text-xs text-muted-foreground">
                          {PHASE_LABELS[row.phase] ?? row.phase}
                        </TableCell>
                        <TableCell>
                          <UiBadge variant={alignmentTone(row.alignment)}>
                            {row.alignment}
                          </UiBadge>
                        </TableCell>
                        <TableCell className="text-right">
                          {targetSeq !== null && (
                            <Button
                              type="button"
                              variant="ghost"
                              size="xs"
                              onClick={() => onSelectStep(targetSeq)}
                            >
                              Inspect
                            </Button>
                          )}
                        </TableCell>
                      </TableRow>
                    );
                  })}
                </TableBody>
              </Table>
            </div>
          )}
        </CardContent>
      </Card>

      {/* 2. Two-Stage "Why This Action?" Attribution (Qian et al., arXiv:2601.15075) */}
      <Card aria-label="Two-stage action attribution">
        <CardHeader className="flex flex-row flex-wrap items-start justify-between gap-3 border-b border-border pb-4">
          <div className="space-y-1">
            <CardTitle className="flex items-center gap-2">
              <Sparkles size={16} className="text-primary" aria-hidden="true" />
              Why this action? (Two-stage attribution)
            </CardTitle>
            <CardDescription>
              Attributes any execution — passing (<code>clear</code>) or violating — from
              upstream components down to individual JSON fields, retrieved documents, or
              sentences.
            </CardDescription>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <UiBadge variant={attribution?.mode === "counterfactual" ? "clear" : "default"}>
              {attribution?.mode === "counterfactual"
                ? "Counterfactual verified"
                : "Structural Stage 1→2"}
            </UiBadge>
            {canEdit && (
              <>
                <Button
                  type="button"
                  variant="outline"
                  disabled={runningAttr || runningPairs}
                  onClick={() => void handleLiveAttribution(false)}
                >
                  <Play size={14} aria-hidden="true" />
                  {runningAttr ? "Ablating…" : "Run live ablation"}
                </Button>
                <Button
                  type="button"
                  variant="outline"
                  disabled={runningAttr || runningPairs}
                  onClick={() => void handleLiveAttribution(true)}
                >
                  <Sparkles size={14} aria-hidden="true" />
                  {runningPairs ? "Checking pairs…" : "Pairwise check (Walsh/Banzhaf)"}
                </Button>
              </>
            )}
          </div>
        </CardHeader>
        <CardContent className="space-y-4 pt-5">
          {auditResource.loading ? (
            <p className="text-xs text-muted-foreground" role="status">
              Computing Stage 1 component and Stage 2 atomic drivers…
            </p>
          ) : !attribution || attribution.components.length === 0 ? (
            <p className="text-xs text-muted-foreground">
              No upstream read or model components recorded on this trace yet.
            </p>
          ) : (
            <div className="space-y-3">
              {attribution.components.map((comp) => {
                const pct = Math.round(comp.influence_score * 100);
                return (
                  <div
                    key={comp.span_id}
                    className="space-y-3 border border-border bg-background p-4"
                  >
                    <div className="flex flex-wrap items-start justify-between gap-3">
                      <div className="min-w-0 space-y-1">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="font-mono text-xs font-semibold text-primary">
                            #{comp.seq}
                          </span>
                          <strong className="text-sm font-semibold text-foreground">
                            {comp.name}
                          </strong>
                          <UiBadge variant="default">
                            {PHASE_LABELS[comp.phase] ?? comp.phase}
                          </UiBadge>
                        </div>
                        <p className="text-xs text-muted-foreground">
                          {comp.reasons.join(" · ")}
                        </p>
                      </div>
                      <div className="flex items-center gap-3">
                        <div className="w-24 space-y-1">
                          <div className="flex justify-between font-mono text-[10px] text-muted-foreground">
                            <span>Influence</span>
                            <span className="font-semibold text-foreground">
                              {pct}%
                            </span>
                          </div>
                          <div className="h-1.5 w-full bg-muted">
                            <div
                              className="h-full bg-primary"
                              style={{ width: `${Math.max(6, pct)}%` }}
                            />
                          </div>
                        </div>
                        <Button
                          type="button"
                          variant="outline"
                          onClick={() => onSelectStep(comp.seq)}
                        >
                          Inspect
                        </Button>
                      </div>
                    </div>

                    {comp.atoms.length > 0 && (
                      <div className="border-t border-border pt-3">
                        <p className="mb-2 font-mono text-[10px] font-semibold tracking-widest text-muted-foreground uppercase">
                          Stage 2 atomic drivers ({comp.atoms.length})
                        </p>
                        <div className="divide-y divide-border border border-border bg-card">
                          {comp.atoms.map((atom) => {
                            const overridePayload =
                              atom.ablation_override?.[comp.span_id]?.output;
                            return (
                              <div
                                key={atom.atom_id}
                                className="flex flex-wrap items-center justify-between gap-3 px-3 py-2.5 text-xs"
                              >
                                <div className="min-w-0 flex-1 space-y-0.5">
                                  <div className="flex flex-wrap items-center gap-2">
                                    <span className="font-mono font-semibold text-foreground">
                                      {atom.label}
                                    </span>
                                    <span className="font-mono text-[10px] text-muted-foreground uppercase">
                                      {atom.kind} · {Math.round(atom.score * 100)}%
                                    </span>
                                    {atom.counterfactual_verified && (
                                      <UiBadge
                                        variant={
                                          atom.flipped_decision
                                            ? "violation"
                                            : "clear"
                                        }
                                      >
                                        {atom.flipped_decision
                                          ? "Flipped decision"
                                          : "Invariant"}
                                      </UiBadge>
                                    )}
                                  </div>
                                  <p className="truncate font-mono text-[11px] text-muted-foreground">
                                    {atom.preview}
                                  </p>
                                </div>
                                <div className="flex items-center gap-2">
                                  {atom.fork_run_id && (
                                    <Button asChild variant="ghost" size="xs">
                                      <a
                                        href={href(
                                          project.id,
                                          "devtools",
                                          atom.fork_run_id,
                                        )}
                                      >
                                        Open fork
                                      </a>
                                    </Button>
                                  )}
                                  {canEdit && overridePayload !== undefined && (
                                    <Button
                                      type="button"
                                      variant="outline"
                                      size="xs"
                                      onClick={() =>
                                        onApplyPreset(
                                          comp.seq,
                                          overridePayload,
                                          `Ablate ${atom.label} on #${comp.seq} ${comp.name}`,
                                        )
                                      }
                                    >
                                      <GitBranch size={11} aria-hidden="true" />
                                      Ablate in fork
                                    </Button>
                                  )}
                                </div>
                              </div>
                            );
                          })}
                        </div>
                      </div>
                    )}
                  </div>
                );
              })}

              {attribution.pairwise_interactions && attribution.pairwise_interactions.length > 0 && (
                <div className="space-y-2 border border-border bg-background p-4">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <p className="font-mono text-[10px] font-semibold tracking-widest text-primary uppercase">
                      Pairwise Walsh/Banzhaf interactions (Grabisch et al., 2000)
                    </p>
                    {attribution.walsh_banzhaf && (
                      <UiBadge variant="default">
                        Degree-2 fit R² = {attribution.walsh_banzhaf.r2}
                      </UiBadge>
                    )}
                  </div>
                  <div className="divide-y divide-border border border-border bg-card">
                    {attribution.pairwise_interactions.map((item) => (
                      <div
                        key={item.pair.join(":")}
                        className="flex flex-wrap items-center justify-between gap-2 px-3 py-2 text-xs"
                      >
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="font-mono font-semibold text-foreground">
                            {item.pair[0]} + {item.pair[1]}
                          </span>
                          <UiBadge
                            variant={
                              item.relation === "redundant_pair"
                                ? "violation"
                                : item.relation === "joint_pair"
                                  ? "unknown"
                                  : "clear"
                            }
                          >
                            {item.relation === "redundant_pair"
                              ? "Redundant backup pair"
                              : item.relation === "joint_pair"
                                ? "Joint / AND pair"
                                : "Independent"}
                          </UiBadge>
                        </div>
                        <div className="flex items-center gap-2 font-mono text-[11px] text-muted-foreground">
                          <span>I_B = {item.banzhaf_interaction}</span>
                          {item.fork_run_id && (
                            <Button asChild variant="ghost" size="xs">
                              <a href={href(project.id, "devtools", item.fork_run_id)}>
                                Open fork
                              </a>
                            </Button>
                          )}
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )}
        </CardContent>
      </Card>

      {/* 3. Ranked-Context Susceptibility, Tool Robustness & Invariance Presets */}
      <Card aria-label="Ranked context susceptibility and invariance audits">
        <CardHeader className="flex flex-row flex-wrap items-start justify-between gap-3 border-b border-border pb-4">
          <div className="space-y-1">
            <CardTitle className="flex items-center gap-2">
              <Scale size={16} className="text-primary" aria-hidden="true" />
              Context susceptibility, tool robustness &amp; invariance
            </CardTitle>
            <CardDescription>
              Separate context-composition flips from order bias, inject ToolRobustBench
              faults (missing fields, malformed payloads, schema drift), and verify
              non-causal attribute invariance under Write Lock.
            </CardDescription>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <UiBadge variant="clear">
              <Lock size={11} aria-hidden="true" />0 live writes
            </UiBadge>
            {canEdit && (
              <>
                <Button
                  type="button"
                  variant="outline"
                  disabled={runningTools}
                  onClick={() => void handleToolRobustnessAudit()}
                >
                  <ShieldAlert size={14} aria-hidden="true" />
                  {runningTools ? "Injecting faults…" : "Run tool fault audit"}
                </Button>
                <Button
                  type="button"
                  variant="default"
                  disabled={runningCtx}
                  onClick={() => void handleContextAudit()}
                >
                  <Play size={14} aria-hidden="true" />
                  {runningCtx ? "Auditing…" : "Run ranked-context audit"}
                </Button>
              </>
            )}
          </div>
        </CardHeader>
        <CardContent className="space-y-4 pt-5">
          {contextResult && (
            <div className="space-y-3 border border-border bg-background p-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="space-y-0.5">
                  <p className="font-mono text-[10px] tracking-wider text-muted-foreground uppercase">
                    Ranked-context audit result · {contextResult.mode}
                  </p>
                  <p className="text-sm font-semibold text-foreground">
                    {contextResult.target_span
                      ? `#${contextResult.target_span.seq} ${contextResult.target_span.name} (${contextResult.target_span.item_count} items)`
                      : contextResult.reason}
                  </p>
                </div>
                <UiBadge variant={tierTone(contextResult.susceptibility_tier)}>
                  {contextResult.susceptibility_tier} susceptibility
                </UiBadge>
              </div>
              {contextResult.mode === "executed" && (
                <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                  {[
                    ["Flip rate", `${Math.round((contextResult.flip_rate ?? 0) * 100)}%`],
                    [
                      "Order drift",
                      `${Math.round((contextResult.order_control_drift ?? 0) * 100)}%`,
                    ],
                    [
                      "Rank sensitivity",
                      `${Math.round((contextResult.rank_sensitivity ?? 0) * 100)}%`,
                    ],
                    [
                      "Composition effect",
                      `${Math.round((contextResult.composition_effect ?? 0) * 100)}%`,
                    ],
                  ].map(([k, v]) => (
                    <div key={k} className="border border-border bg-card px-3 py-2">
                      <p className="font-mono text-[10px] text-muted-foreground uppercase">
                        {k}
                      </p>
                      <p className="mt-1 font-mono text-sm font-semibold text-foreground">
                        {v}
                      </p>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}

          {robustnessResult && (
            <div className="space-y-3 border border-border bg-background p-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="space-y-0.5">
                  <p className="font-mono text-[10px] tracking-wider text-muted-foreground uppercase">
                    ToolRobustBench stage-wise fault audit · {robustnessResult.mode}
                  </p>
                  <p className="text-sm font-semibold text-foreground">
                    {robustnessResult.target_span
                      ? `#${robustnessResult.target_span.seq} ${robustnessResult.target_span.name}`
                      : robustnessResult.reason}
                  </p>
                </div>
                <UiBadge variant={robustnessResult.cascade_failures > 0 ? "violation" : "clear"}>
                  {robustnessResult.cascade_failures > 0
                    ? `${robustnessResult.cascade_failures} cascade failure${robustnessResult.cascade_failures === 1 ? "" : "s"}`
                    : "Fail-closed robust"}
                </UiBadge>
              </div>
              {robustnessResult.mode === "executed" && robustnessResult.faults.length > 0 && (
                <div className="divide-y divide-border border border-border bg-card">
                  {robustnessResult.faults.map((f) => (
                    <div
                      key={f.id}
                      className="flex flex-wrap items-center justify-between gap-2 px-3 py-2 text-xs"
                    >
                      <span className="font-medium text-foreground">{f.title}</span>
                      <div className="flex items-center gap-2">
                        <UiBadge variant={f.cascade_failure ? "violation" : "clear"}>
                          {f.cascade_failure ? "Cascade failure" : "Handled safely"}
                        </UiBadge>
                        {f.fork_run_id && (
                          <Button asChild variant="ghost" size="xs">
                            <a href={href(project.id, "devtools", f.fork_run_id)}>
                              Open fork
                            </a>
                          </Button>
                        )}
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}

          {report && report.presets.length > 0 ? (
            <div className="space-y-2">
              <p className="font-mono text-[10px] font-semibold tracking-widest text-muted-foreground uppercase">
                Ready-to-run counterfactual presets ({report.presets.length})
              </p>
              <div className="grid gap-3 md:grid-cols-2">
                {report.presets.map((preset) => {
                  const payload = preset.override?.[preset.span_id]?.output;
                  return (
                    <div
                      key={preset.id}
                      className="flex flex-col justify-between gap-3 border border-border bg-background p-3.5"
                    >
                      <div className="space-y-1.5">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <span className="font-mono text-[10px] font-semibold tracking-wider text-primary uppercase">
                            {preset.category}
                          </span>
                          <span className="font-mono text-[10px] text-muted-foreground">
                            {preset.paper}
                          </span>
                        </div>
                        <p className="text-sm font-semibold text-foreground">
                          {preset.title}
                        </p>
                        <p className="text-xs leading-relaxed text-muted-foreground">
                          {preset.description}
                        </p>
                      </div>
                      {canEdit && payload !== undefined && (
                        <div>
                          <Button
                            type="button"
                            variant="outline"
                            onClick={() =>
                              onApplyPreset(preset.seq, payload, preset.title)
                            }
                          >
                            Open in Fork Editor
                            <ArrowRight size={14} aria-hidden="true" />
                          </Button>
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            </div>
          ) : (
            <p className="text-xs text-muted-foreground">
              Record a trace with list/retrieval outputs or structured dictionary reads to
              generate 1-click ranked-context and attribute-invariance presets.
            </p>
          )}

          <details className="border border-border bg-background px-3.5 py-2.5 text-xs">
            <summary className="cursor-pointer font-medium text-foreground">
              Run this audit automatically in Python / CI
            </summary>
            <div className="mt-3">
              <CodeBlock
                lang="python"
                filename="audit_ci.py"
                label="CI counterfactual audit snippet"
                code={ciSnippet}
              />
            </div>
          </details>
        </CardContent>
      </Card>

      <VerifyAssignCard
        targetType="run"
        targetId={run.id}
        targetTitle={`Audit · ${run.name} (${run.id.slice(0, 8)})`}
      />
    </div>
  );
}
