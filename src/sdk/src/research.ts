/**
 * `@vitryc/sdk/research` — Low-level counterfactual auditing & attribution primitives.
 *
 * For everyday use, import `{ guard, record, replay, check, compare }`
 * from `@vitryc/sdk`. Import from `@vitryc/sdk/research` when you want direct
 * access to Walsh/Banzhaf fits, ToolRobustBench fault plans, or Needleman-Wunsch
 * phase alignment.
 */
export {
  alignSteps,
  attributeAction,
  audit,
  classifyStepPhase,
  compareRuns,
  invarianceAudit,
  rankedContextAudit,
  toolRobustnessAudit,
  walshBanzhafDegree2,
  type ActionAttributionReport,
  type AlignedStep,
  type AlignmentKind,
  type AttributionAtom,
  type AttributionComponent,
  type BehavioralShift,
  type InvarianceAuditReport,
  type PairwiseInteraction,
  type RankedContextAuditReport,
  type RunComparisonReport,
  type SemanticPhase,
  type ToolRobustnessAuditReport,
  type UnifiedAuditReport,
  type WalshBanzhafSummary,
} from "./audit.ts";
