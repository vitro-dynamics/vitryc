import { Download } from "lucide-react";
import { UiBadge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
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
  const trust =
    reviewed?.origin === "two-signed"
      ? `Two signatures verified · witness ${reviewed.witness} · evidence ${reviewed.corroboration}`
      : reviewed?.origin === "signed"
        ? "Signature verified"
        : "Operator-trusted local record";
  const finding = reviewed ? words(reviewed.reason) : invalid ? "Not verified" : null;
  const hint = !report
    ? "No controlled change tested yet. Inspect the trace or open Why & Audit before proposing a fix."
    : !baseline?.measured
      ? "Complete the original run before testing changes."
      : baseline.support === "contradicted"
        ? "Test an upstream read against unchanged controls."
        : baseline.support === "supported"
          ? "No contradiction at these times."
          : "Resolve the evidence or decision gap before attributing a cause.";

  const rows: Array<{ label: string; content: React.ReactNode }> = [
    {
      label: "Original action",
      content: (
        <span>
          <strong className="font-mono text-foreground">
            {decision || "No decision recorded"}
          </strong>{" "}
          · {root.status} · {root.spans.length} call{root.spans.length === 1 ? "" : "s"}
        </span>
      ),
    },
    {
      label: "Recorded inputs",
      content:
        calls.length === 0 ? (
          <span className="text-muted-foreground">No agent calls captured.</span>
        ) : (
          <div className="flex flex-wrap gap-1.5">
            {calls.map((s) => (
              <Button
                key={s.id}
                type="button"
                variant="outline"
                size="xs"
                disabled={busy}
                onClick={() => inspect(s.seq)}
              >
                #{s.seq} {s.kind === "model" ? "Model · " : ""}
                {s.name}
                {s.status !== "ok" ? ` · ${s.status}` : ""}
              </Button>
            ))}
          </div>
        ),
    },
    {
      label: "Evidence source",
      content: (
        <div className="space-y-1.5">
          {invalid && (
            <p role="alert" className="font-medium text-destructive">
              Record check failed. Check the operator files and recording. No receipt accepted.
            </p>
          )}
          {reviewed && (
            <p>
              {reviewed.source} · {trust} · at {reviewed.at}, known by {reviewed.known}
            </p>
          )}
          {reviewed?.coverage && (
            <p>
              Commit <code>{reviewed.revision}</code> · {ciCoverage[reviewed.coverage]}
            </p>
          )}
          {reviewed && (
            <p>
              Check whether <code>{reviewed.claim}</code>{" "}
              {operators[reviewed.op] ?? reviewed.op} <code>{reviewed.field}</code> · observed{" "}
              <code>{reviewed.fact ?? "no usable fact"}</code>
            </p>
          )}
          {root.spans
            .filter((s) => s.kind === "evidence")
            .map((s) => (
              <Button
                key={s.id}
                type="button"
                variant="outline"
                size="xs"
                disabled={busy}
                onClick={() => inspect(s.seq)}
              >
                #{s.seq} Recorded check · {s.name}
              </Button>
            ))}
          {report && (
            <p>
              Operator contract ·{" "}
              {report.sources.map((s) => `${s.name} (at ${s.at}, seen ${s.seen})`).join(", ") ||
                "No required records visible"}
            </p>
          )}
          {!report && !root.recordReview && (
            <span className="text-muted-foreground">
              No independent evidence contract attached to this recording.
            </span>
          )}
        </div>
      ),
    },
    {
      label: "Conclusion",
      content: (
        <div className="flex flex-wrap items-center gap-2">
          {finding && (
            <span>
              Record check: <strong>{finding}</strong>
              {reviewed && ` · reference ${reviewed.reference} · verdict ${reviewed.verdict}`}
            </span>
          )}
          {baseline && (
            <span>
              Contract: <strong>{baseline.support}</strong>
              {expected ? ` · expected ${expected}` : ""}
            </span>
          )}
          {!baseline && !finding && (
            <span className="text-muted-foreground">
              Unverified. A recorded finding alone is not independent support.
            </span>
          )}
          {reviewed && (
            <Button
              type="button"
              variant="outline"
              size="xs"
              onClick={() => download(root.id, reviewed.canonical)}
            >
              <Download size={12} aria-hidden="true" />
              Download checked receipt
            </Button>
          )}
        </div>
      ),
    },
    {
      label: "Tested change",
      content: (
        <div className="space-y-1">
          {panel && (
            <p>
              <strong>
                {panel.status === "prevented_on_panel"
                  ? "Failure prevented in these trials"
                  : words(panel.status)}
              </strong>{" "}
              · {panel.trials} runs across {panel.cases} cases · change{" "}
              <code title={panel.change}>{panel.change.slice(0, 12)}</code>. This run:{" "}
              {panel.case} / {panel.arm}. A historical comparison, not a unique cause.
            </p>
          )}
          <p className="text-muted-foreground">
            {reviewed?.coverage
              ? "This checks GitHub results, not a deployment or a fix. Review the workflow jobs before acting."
              : (report || !panel) && (diagnosis ?? hint)}
          </p>
        </div>
      ),
    },
  ];

  return (
    <Card className="investigation" aria-label="Decision investigation">
      <CardHeader className="flex flex-row flex-wrap items-center justify-between gap-3 border-b border-border pb-4">
        <div className="space-y-1">
          <CardTitle>Decision investigation</CardTitle>
          <CardDescription>
            Independent record checks and operator contracts recomputed on the server.
          </CardDescription>
        </div>
        <UiBadge
          variant={
            baseline?.support === "supported"
              ? "clear"
              : baseline?.support === "contradicted" || invalid
                ? "violation"
                : "default"
          }
        >
          {baseline?.support ?? (finding || "Unverified")}
        </UiBadge>
      </CardHeader>
      <CardContent className="pt-4">
        <dl className="divide-y divide-border text-xs">
          {rows.map((row) => (
            <div
              key={row.label}
              className="grid gap-2 py-2.5 sm:grid-cols-[140px_minmax(0,1fr)] sm:items-start"
            >
              <dt className="font-mono text-[11px] font-medium text-muted-foreground">
                {row.label}
              </dt>
              <dd className="min-w-0 text-foreground">{row.content}</dd>
            </div>
          ))}
        </dl>
      </CardContent>
    </Card>
  );
}
