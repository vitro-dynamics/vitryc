import { useState } from "react";
import { Notice } from "../shared/ui";
import { useWorkspace } from "../workspace/context";
import { href } from "../workspace/hooks";
import type { DevRunDetail, DevSpan } from "./types";

// Compare the wire representation, not rounded JS numbers. This deliberately
// treats even a key-order change as a difference worth inspecting.
function finding(edit: DevRunDetail, fresh: DevRunDetail, target: DevSpan, actual?: DevSpan) {
  if (fresh.mode !== "reexecution") return "No runner recomputed this decision.";
  if (fresh.status !== "ok") return "The new execution did not finish normally.";
  if (
    fresh.parent_run_id !== edit.parent_run_id ||
    Object.keys(fresh.overrides).length ||
    fresh.spans.some((step) => step.overridden || step.replayed_from_span_id)
  ) return "Not a fresh run of the original. Inspect the trace.";
  if (!actual)
    return "The call moved, changed or disappeared. Inspect the fresh trace to locate it.";
  if (actual.status !== "ok" || actual.outputJson === undefined || actual.outputJson !== target.outputJson)
    return "The current agent did not produce the replacement output.";
  if (fresh.decisionJson == null || edit.decisionJson == null)
    return "The output matched, but a decision is missing.";
  if (fresh.decisionJson !== edit.decisionJson)
    return "The output matched, but the decision changed downstream.";
  if (edit.status !== "ok")
    return "The output and decision matched, but the edited run was incomplete.";
  if (fresh.evidence_status !== edit.evidence_status)
    return "The output and decision matched, but the evidence finding changed.";
  if (fresh.evidence_status === "violation")
    return "The decision was reproduced, but the evidence still contradicts it.";
  if (fresh.evidence_status !== "clear")
    return "Output and decision reproduced. No clear evidence finding.";
  return "Output, decision and clear finding reproduced without an override.";
}

type Props = {
  original: DevRunDetail;
  edit: DevRunDetail;
  busy: boolean;
  setBusy: (busy: boolean) => void;
  refresh: () => void;
};

export function Recheck({ original, edit, busy, setBusy, refresh }: Props) {
  const { api, project } = useWorkspace();
  const [fresh, setFresh] = useState<DevRunDetail | null>(null);
  const [failed, setFailed] = useState(false);
  const [target, extra] = edit.spans.filter((step) => step.overridden);
  const first = original.spans[0];
  const change = edit.overrides[edit.forked_from_span_id ?? ""];
  if (
    original.mode !== "recorded" || edit.mode !== "reexecution" ||
    !first || first.seq !== 0 || !target || extra || Object.keys(edit.overrides).length !== 1 ||
    !change || typeof change !== "object" || Object.keys(change).length !== 1 ||
    !Object.hasOwn(change, "output") ||
    !original.spans.some((step) => step.id === edit.forked_from_span_id &&
      step.seq === target.seq && step.name === target.name)
  ) return null;

  async function check() {
    if (busy || !first) return;
    setBusy(true);
    setFailed(false);
    setFresh(null);
    try {
      // Fork the recording, never the intervention. Nothing before the first
      // span can be replayed. A prior live-write opt-in must never carry over.
      const { run } = await api.fork(original.id, {
        from_span: first.id, overrides: {}, allow_side_effects: false,
      });
      if (!run.id || !Array.isArray(run.spans)) throw Error("Incomplete execution");
      setFresh(run as DevRunDetail);
      refresh();
    } catch {
      setFailed(true);
    } finally {
      setBusy(false);
    }
  }

  // Never display another call's output in the edited step's row after a path shift.
  const actual = fresh?.spans.find((step) =>
    step.seq === target.seq && step.name === target.name && step.kind === target.kind &&
    step.inputJson != null && step.inputJson === target.inputJson
  );
  return (
    <section className="recheck" aria-label="Check current agent">
      <div className="panel-bar">
        <h3>Does the change hold without the override?</h3>
        <button className="button" disabled={busy} onClick={() => void check()}>
          {busy ? "Rechecking…" : "Recheck current agent"}
        </button>
      </div>
      <p className="minor">
        Save your fix first. This runs the registered agent from the beginning with no
        replacements. Reads and model calls can run again. Use test agents only;
        unwrapped code can still act.
      </p>
      {failed && <Notice tone="bad">Could not confirm the new run. Refresh before retrying.</Notice>}
      {fresh && (
        <div role="status">
          <strong>{finding(edit, fresh, target, actual)}</strong>
          <table className="diff-table" aria-label="Edited vs fresh run">
            <thead><tr><th>Measurement</th><th>With edit</th><th>Fresh run</th></tr></thead>
            <tbody>
              {[
                [`#${target.seq} ${target.name}`, target.outputJson, actual?.outputJson],
                ["Decision", edit.decisionJson, fresh.decisionJson],
                ["Evidence", edit.evidence_status, fresh.evidence_status],
                ["Status", edit.status, fresh.status],
              ].map(([label, left, right]) => (
                <tr key={label}>
                  <th scope="row">{label}</th>
                  <td><div>{left ?? "—"}</div></td>
                  <td className={left !== right ? "different" : ""}><div>{right ?? "—"}</div></td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="minor">One execution checks this case only. It does not rule out regressions.</p>
          <a href={href(project.id, "devtools", fresh.id)}>Inspect fresh trace →</a>
        </div>
      )}
    </section>
  );
}
