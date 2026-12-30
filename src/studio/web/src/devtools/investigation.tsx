import type { DevRunDetail } from "./types";

export type SupportReport = {
  runnable: boolean;
  models: string[];
  question: {
    at: number;
    known: number;
    subject: string;
    contract: string;
    positive: string;
    negative: string;
  };
  reference: { target: string; status: string; missing: string[]; failed: string[] };
  sources: { name: string; at: string; seen: string }[];
  runs: {
    run: string;
    decision: string | null;
    support: string;
    measured: boolean;
    changed: { decision: boolean | null; support: boolean | null; path: boolean | null } | null;
  }[];
};

type Props = {
  root: DevRunDetail;
  report: SupportReport | null;
  inspect: (seq: number) => void;
  diagnosis?: string | undefined;
  busy: boolean;
};

const words = (s: string) => s.replaceAll("_", " ");
const ciCoverage: Record<string, string> = {
  complete: "Both runs have final results. Check whether both succeeded.",
  missing_run: "The push or pull request run is missing. Check the workflow triggers.",
  unresolved_run: "A run has no final success or failure. Check for pending or cancelled jobs.",
  identity_mismatch: "A run belongs to a different commit, workflow or repository.",
  ambiguous_runs: "The listing does not identify a unique push and pull request pair.",
  incomplete_listing: "The workflow listing is incomplete. Retrieve the full result before deciding.",
};

const operators: Record<string, string> = {
  eq: "equals",
  ne: "differs from",
  le: "is at most",
  lt: "is less than",
  sum_le: "has a sum at most",
  in: "is in",
  subset: "is a subset of",
};

function download(run: string, text: string) {
  const link = document.createElement("a");
  link.download = `review-${run}.json`;
  link.href = URL.createObjectURL(new Blob([text], { type: "application/json" }));
  link.click();
  window.setTimeout(() => URL.revokeObjectURL(link.href), 1000);
}

/** Never promote an agent's attached evidence_status into an independent finding. */
export function Investigation({ root, report, inspect, diagnosis, busy }: Props) {
  const reviewed = root.recordReview?.state === "recomputed" ? root.recordReview : null;
  const invalid = root.recordReview?.state === "invalid";
  const panel = reviewed?.prevention;
  const calls = root.spans.filter((s) => s.kind !== "evidence");
  const baseline = report?.runs[0];
  const expected =
    report?.reference.status === "clear"
      ? report.question.positive
      : report?.reference.status === "violation"
        ? report.question.negative
        : null;
  const decision = typeof root.decision === "string" ? root.decision : root.decisionJson;
  const trust = reviewed?.origin === "two-signed"
    ? `Two signatures verified · witness ${reviewed.witness} · evidence ${reviewed.corroboration}`
    : reviewed?.origin === "signed" ? "Signature verified" : "Operator-trusted local record";
  const finding = reviewed ? words(reviewed.reason) : invalid ? "Not verified" : null;
  const hint = !report
    ? "No controlled change tested. Inspect the trace before proposing a fix."
    : !baseline?.measured
      ? "Complete the original run before testing changes."
      : baseline.support === "contradicted"
        ? "Test an upstream read against unchanged controls."
        : baseline.support === "supported"
          ? "No contradiction at these times."
          : "Resolve the evidence or decision gap before attributing a cause.";
  return (
    <section className="investigation" aria-label="Decision investigation">
      <h3>Decision investigation</h3>
      <dl>
        <dt>Original action</dt>
        <dd>
          <strong>{decision || "No decision recorded"}</strong> · {root.status} · {root.spans.length}{" "}
          calls
        </dd>
        <dt>Recorded inputs</dt>
        <dd>
          {calls.length === 0 && "No agent calls captured."}
          {calls.map((s) => (
            <button key={s.id} type="button" disabled={busy} onClick={() => inspect(s.seq)}>
              #{s.seq} {s.kind === "model" && "Model request · "}
              {s.name}
              {s.status !== "ok" && ` · ${s.status}`}
            </button>
          ))}
        </dd>
        <dt>Evidence source</dt>
        <dd>
          {invalid && (
            <div role="alert">
              Record check failed. Check the operator files and recording. No receipt accepted.
            </div>
          )}
          {reviewed && (
            <div>
              {reviewed.source} · {trust} · at{" "}
              {reviewed.at}, known by {reviewed.known}
            </div>
          )}
          {reviewed?.coverage && (
            <div>
              Commit <code>{reviewed.revision}</code> · {ciCoverage[reviewed.coverage]}
            </div>
          )}
          {reviewed && (
            <div>
              Check whether <code>{reviewed.claim}</code> {operators[reviewed.op] ?? reviewed.op}{" "}
              <code>{reviewed.field}</code> · observed{" "}
              <code>{reviewed.fact ?? "no usable fact"}</code>
            </div>
          )}
          {root.spans
            .filter((s) => s.kind === "evidence")
            .map((s) => (
              <button key={s.id} type="button" disabled={busy} onClick={() => inspect(s.seq)}>
                #{s.seq} Recorded check · {s.name}
              </button>
            ))}
          {report && (
            <div>
              Operator contract ·{" "}
              {report.sources.map((s) => `${s.name} (at ${s.at}, seen ${s.seen})`).join(", ") ||
                "No required records visible"}
            </div>
          )}
          {!report && !root.recordReview && "No independent evidence available for review."}
        </dd>
        <dt>Conclusion</dt>
        <dd>
          {finding && (
            <div>
              Record check: <strong>{finding}</strong>
              {reviewed && (
                <>
                  {" "}
                  · reference {reviewed.reference} · verdict {reviewed.verdict}
                </>
              )}
            </div>
          )}
          {baseline && (
            <div>
              Contract: <strong>{baseline.support}</strong>
              {expected && ` · expected ${expected}`}
            </div>
          )}
          {!baseline && !finding && "Unverified. A recorded finding alone is not independent support."}
          {reviewed && (
            <button type="button" onClick={() => download(root.id, reviewed.canonical)}>
              Download checked receipt
            </button>
          )}
        </dd>
        <dt>Tested change</dt>
        <dd>
          {panel && (
            <div>
              <strong>{panel.status === "prevented_on_panel" ? "Failure prevented in these trials" : words(panel.status)}</strong>
              {" "}· {panel.trials} runs across {panel.cases} cases · change <code title={panel.change}>{panel.change.slice(0, 12)}</code>.
              {" "}This run: {panel.case} / {panel.arm}. A historical comparison, not a unique cause.
            </div>
          )}
          {reviewed?.coverage
            ? "This checks GitHub results, not a deployment or a fix. Review the workflow jobs before acting."
            : (report || !panel) && (diagnosis ?? hint)}
        </dd>
      </dl>
    </section>
  );
}
