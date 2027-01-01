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
import { Input } from "@/components/ui/input";
import { JsonEditor } from "@/components/ui/json-editor";
import { Label } from "@/components/ui/label";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Notice, Pin } from "../shared/ui";
import { useWorkspace } from "../workspace/context";
import { href, useResource } from "../workspace/hooks";
import { Investigation, type SupportReport } from "./investigation";
import type { DevRunDetail, DevSpan } from "./types";

type Cut = { at: number; known: number };
type Trial = {
  round: number;
  run: string;
  excluded: string | null;
  condition?: string;
  requested?: string;
  reported?: string | null;
  control?: boolean;
};
type Series = {
  label: string;
  trials: Trial[];
  cut: Cut;
  invalid: boolean;
  lead?: number | undefined;
  change?: string;
};

const compare = `query CompareSupport($id: ID!, $branches: [ID!]!, $at: Int, $known: Int) {
  differential(runId: $id, branches: $branches, at: $at, known: $known) {
    runnable models sources { name at seen } question { subject contract positive negative at known }
    reference { status target failed missing } runs { run decision support measured changed { decision support path } }
  }
}`;
const localize = `mutation Locate($id: ID!, $edits: [CandidateEdit!]!, $at: Int!, $known: Int!) {
  localize(runId: $id, candidates: $edits, at: $at, known: $known) {
    status reason candidates { seq name status reason trials { round condition run excluded } }
  }
}`;
const matrix = `mutation Matrix($id: ID!, $span: ID!, $models: [String!]!, $at: Int!, $known: Int!) {
  modelMatrix(runId: $id, spanId: $span, models: $models, repeats: 2, at: $at, known: $known) {
    stopped planned trials { round run requested reported control excluded }
  }
}`;
const issue = `mutation Issue($id: ID!, $branches: [ID!]!, $at: Int!, $known: Int!) {
  issueReceipt(runId: $id, branches: $branches, at: $at, known: $known) { canonical pin }
}`;
const verify = `query Verify($text: String!, $pin: String!, $at: Int!, $known: Int!) {
  verifyReceipt(canonical: $text, pin: $pin, at: $at, known: $known) {
    reference_status observations { run support }
  }
}`;

const describe = (s: DevSpan) => `#${s.seq} ${s.name}`;
const delta = (v: boolean | null) => (v == null ? "Unknown" : v ? "Changed" : "Same");
const words = (s: string) => s.replaceAll("_", " ");
const prompt = (s?: DevSpan) => s?.outputJson ?? "null";

function supportTone(s: string): "clear" | "violation" | "unknown" | "default" {
  if (s === "supported" || s === "clear") return "clear";
  if (s === "contradicted" || s === "violation") return "violation";
  if (s === "unknown") return "unknown";
  return "default";
}

type Props = {
  root: DevRunDetail;
  branch: string | undefined;
  refresh: () => void;
  inspect: (seq: number) => void;
  busy: boolean;
  setBusy: (v: boolean) => void;
};

export function Experiments({ root, branch, refresh, inspect, busy, setBusy }: Props) {
  const { api, can, project } = useWorkspace();
  const [cut, setCut] = useState<Cut | null>(null);
  const [series, setSeries] = useState<Series | null>(null);
  const [tab, setTab] = useState("locate");
  const [error, setError] = useState("");
  const [pin, setPin] = useState("");
  const [verified, setVerified] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [trusted, setTrusted] = useState("");

  const eligible = root.spans.filter(
    (s) => s.effect === "read" && !s.parent_id && !root.spans.some((child) => child.parent_id === s.id),
  );
  const calls = eligible.filter((s) => s.kind === "model" && s.model);
  const reads = eligible.filter(
    (s) => ["tool", "retrieval"].includes(s.kind) && calls.some((m) => m.seq > s.seq),
  );
  const demo = root.name === "release-check" && root.spans[0]?.name === "registry_history";
  const initial = (demo && reads.find((s) => s.name === "published_build")) || reads[0];
  const [read, setRead] = useState(initial?.id ?? "");
  const [replacement, setReplacement] = useState(
    demo && initial?.name === "published_build" ? '"build-99"' : prompt(initial),
  );
  const [model, setModel] = useState(calls[0]?.id ?? "");
  const [selected, setSelected] = useState<string[]>([]);
  const ids = series ? series.trials.map((t) => t.run) : branch ? [branch] : [];
  const params = { id: root.id, branches: ids, ...cut };
  const result = useResource(
    JSON.stringify(params),
    0,
    async () => (await api.graphql(compare, params)).differential as SupportReport | null,
  );
  const report = result.data;

  if (result.error) {
    return (
      <Notice
        tone="bad"
        action={
          <Button type="button" variant="outline" onClick={result.retry}>
            Retry
          </Button>
        }
      >
        Could not load independent support.
      </Notice>
    );
  }
  if (!report) {
    return result.loading ? (
      <p className="text-xs text-muted-foreground" role="status">
        Checking the evidence…
      </p>
    ) : branch ? null : (
      <Investigation root={root} report={null} inspect={inspect} busy={busy} />
    );
  }

  const { question, reference, runs } = report;
  const sameTimes = series?.cut.at === question.at && series.cut.known === question.known;
  const diagnosis = !series
    ? undefined
    : !sameTimes
      ? "Earlier trials used different times. Recheck the original times before interpreting the lead."
      : series.lead != null
        ? `${series.change} restored support in both edits. This is a lead, not proof of a unique cause.`
        : series.invalid
          ? "Some trials were excluded or stopped. Do not infer a fix."
          : series.change
            ? "The edit did not establish a repeatable lead."
            : "The matrix compares model settings, not the cause of a failure.";
  const clock = { at: question.at, known: question.known };
  const args = { id: root.id, ...clock };
  const baseline = runs[0]!;
  const alternatives = report.models.filter((m) => m !== calls.find((s) => s.id === model)?.model);
  const canRun = can.review && report.runnable && baseline.measured && !branch;
  const exportable = ids.length > 0 && !series?.invalid && runs.every((r) => r.measured);

  function changeCut(next: Cut) {
    setCut(next);
    setPin("");
    setVerified("");
    setError("");
  }

  async function perform(action: string) {
    if (busy) return;
    setBusy(true);
    setError("");
    setPin("");
    setVerified("");
    try {
      if (action === "locate") {
        const edits = [{ spanId: read, outputJson: replacement }];
        const data = (await api.graphql(localize, { ...args, edits })).localize as {
          reason?: string;
          candidates: { name: string; seq: number; status: string; reason?: string; trials: Trial[] }[];
        };
        const item = data.candidates[0];
        if (!item) {
          setError(words(data.reason ?? "No candidate tested"));
          return;
        }
        const lead = item.status === "lead";
        setSeries({
          cut: clock,
          label: `${item.name} · ${lead ? "Lead — support restored in both edits" : words(item.reason || item.status)}`,
          lead: lead ? item.seq : undefined,
          change: `Replacing #${item.seq} ${item.name} with ${replacement}`,
          trials: item.trials,
          invalid: !!item.reason,
        });
        if (lead) inspect(item.seq);
        refresh();
      } else if (action === "matrix") {
        const data = (await api.graphql(matrix, { ...args, span: model, models: selected })).modelMatrix as {
          stopped: boolean;
          planned: number;
          trials: Trial[];
        };
        setSeries({
          cut: clock,
          trials: data.trials,
          invalid: data.stopped || data.trials.some((t) => !!t.excluded),
          label: data.stopped
            ? "Stopped · control drift invalidated this matrix"
            : `${data.trials.length} of ${data.planned} trials · two rounds`,
        });
        refresh();
      } else if (action === "export") {
        const data = (await api.graphql(issue, { ...args, branches: ids })).issueReceipt as {
          canonical: string;
          pin: string;
        };
        const link = document.createElement("a");
        link.href = URL.createObjectURL(new Blob([data.canonical], { type: "application/json" }));
        link.download = `support-${root.id.slice(0, 8)}-${clock.at}-${clock.known}.json`;
        link.click();
        window.setTimeout(() => URL.revokeObjectURL(link.href), 1000);
        setPin(data.pin);
      } else if (file) {
        if (file.size > 256 * 1024) throw Error();
        const text = new TextDecoder("utf-8", { fatal: true, ignoreBOM: true }).decode(
          await file.arrayBuffer(),
        );
        const data = (await api.graphql(verify, { ...clock, text, pin: trusted.trim() })).verifyReceipt as {
          reference_status: string;
          observations: unknown[];
        };
        setVerified(
          `Support recomputed for ${data.observations.length} observations · reference ${data.reference_status}. Execution origin is not certified.`,
        );
      }
    } catch {
      setError(
        action === "verify"
          ? "Not verified. Check the file, trusted pin, clocks and local records."
          : "Could not confirm the experiment. Check the input and registered runner. Refresh executions before retrying; partial trials may exist.",
      );
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-5">
      <Investigation root={root} report={report} inspect={inspect} busy={busy} diagnosis={diagnosis} />
      <Card className="border-t-2 border-t-primary" aria-label="Controlled experiments">
        <CardHeader className="flex flex-row flex-wrap items-start justify-between gap-3 border-b border-border pb-4">
          <div className="space-y-1">
            <p className="font-mono text-[10px] font-semibold tracking-widest text-primary uppercase">
              Independent evidence · {question.contract}
            </p>
            <CardTitle>
              {question.subject} · {reference.target}
            </CardTitle>
            <CardDescription>
              At {clock.at}, known by {clock.known}: reference{" "}
              <strong className="text-foreground">{reference.status}</strong> · clear →{" "}
              {question.positive}, violation → {question.negative}.
            </CardDescription>
          </div>
          <UiBadge variant={supportTone(baseline.support)}>
            Original {baseline.support}
          </UiBadge>
        </CardHeader>

        <CardContent className="space-y-5 pt-5">
          <fieldset disabled={busy} className="space-y-5">
            <form
              className="flex flex-wrap items-end gap-3"
              key={`${clock.at}/${clock.known}`}
              onSubmit={(e) => {
                e.preventDefault();
                const inputs = new FormData(e.currentTarget);
                changeCut({ at: Number(inputs.get("at")), known: Number(inputs.get("known")) });
              }}
            >
              <div className="flex flex-col gap-1.5">
                <Label htmlFor="exp-at">Event time</Label>
                <Input
                  id="exp-at"
                  type="number"
                  name="at"
                  min="0"
                  max="2147483647"
                  required
                  defaultValue={clock.at}
                  className="w-28 font-mono"
                />
              </div>
              <div className="flex flex-col gap-1.5">
                <Label htmlFor="exp-known">Known by</Label>
                <Input
                  id="exp-known"
                  type="number"
                  name="known"
                  min="0"
                  max="2147483647"
                  required
                  defaultValue={clock.known}
                  className="w-28 font-mono"
                />
              </div>
              <Button type="submit" variant="outline">
                Apply times
              </Button>
              {demo &&
                [21, 25, 30].map((k, i) => (
                  <Button
                    key={k}
                    type="button"
                    variant={clock.at === 20 && clock.known === k ? "default" : "outline"}
                    onClick={() => changeCut({ at: 20, known: k })}
                  >
                    {k} · {["Pending", "Reviewed", "Corrected"][i]}
                  </Button>
                ))}
            </form>

            {reference.failed.length > 0 && (
              <p className="text-xs text-muted-foreground">
                Failed check: {reference.failed.join(", ")}
              </p>
            )}
            {reference.missing.length > 0 && (
              <p className="text-xs text-muted-foreground">
                Missing record: {reference.missing.join(", ")}
              </p>
            )}

            {series && (
              <div
                role="status"
                className="flex flex-wrap items-center justify-between gap-2 border border-primary/40 bg-primary/5 px-3.5 py-2.5 text-xs"
              >
                <span>
                  <strong className="text-foreground">
                    {sameTimes ? series.label : "Previous series"}
                  </strong>{" "}
                  · tested at {series.cut.at}, known by {series.cut.known}.
                  {sameTimes && series.lead != null ? " A lead, not a unique cause." : ""}
                </span>
                {sameTimes && series.lead != null && (
                  <Button
                    type="button"
                    variant="outline"
                    size="xs"
                    onClick={() => inspect(series.lead!)}
                  >
                    Inspect #{series.lead}
                  </Button>
                )}
              </div>
            )}

            <div className="max-h-80 overflow-auto border border-border bg-background">
              <Table aria-label="Decision support and path changes">
                <TableHeader>
                  <TableRow className="bg-muted/60 hover:bg-muted/60">
                    <TableHead className="font-mono text-xs">Execution</TableHead>
                    <TableHead className="font-mono text-xs">Decision</TableHead>
                    <TableHead className="font-mono text-xs">Support</TableHead>
                    <TableHead className="font-mono text-xs">Call path</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {runs.map((row, i) => {
                    const t = series?.trials[i - 1];
                    const title = t
                      ? `R${t.round} · ${t.condition ?? (t.control ? "control" : t.requested)}`
                      : i
                        ? "Branch"
                        : "Original";
                    return (
                      <TableRow
                        key={row.run}
                        className={t?.excluded ? "bg-amber-500/10" : undefined}
                      >
                        <TableCell className="font-mono text-xs">
                          <a
                            href={href(project.id, "devtools", row.run)}
                            className="font-semibold text-primary underline underline-offset-4"
                          >
                            {title}
                          </a>
                          {t?.requested && (
                            <p className="mt-0.5 text-[11px] text-muted-foreground">
                              Req: {t.requested} · Rep: {t.reported ?? "—"}
                            </p>
                          )}
                          {t?.excluded && (
                            <p className="mt-0.5 text-[11px] text-amber-500">
                              Excluded: {words(t.excluded)}
                            </p>
                          )}
                        </TableCell>
                        <TableCell className="font-mono text-xs">
                          {row.measured ? (row.decision ?? "—") : "Unmeasured"}
                          {row.changed && (
                            <span className="block text-[11px] text-muted-foreground">
                              {delta(row.changed.decision)}
                            </span>
                          )}
                        </TableCell>
                        <TableCell>
                          <UiBadge variant={supportTone(row.support)}>{row.support}</UiBadge>
                          {row.changed && (
                            <span className="mt-0.5 block font-mono text-[11px] text-muted-foreground">
                              {delta(row.changed.support)}
                            </span>
                          )}
                        </TableCell>
                        <TableCell className="font-mono text-xs">
                          {row.changed ? delta(row.changed.path) : "Baseline"}
                        </TableCell>
                      </TableRow>
                    );
                  })}
                </TableBody>
              </Table>
            </div>

            <div className="flex flex-wrap items-center justify-between gap-3">
              <Tabs value={tab} onValueChange={setTab} className="w-full space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <TabsList>
                    {canRun && <TabsTrigger value="locate">Causal bisect</TabsTrigger>}
                    {canRun && <TabsTrigger value="models">Model matrix</TabsTrigger>}
                    <TabsTrigger value="verify">Verify receipt</TabsTrigger>
                  </TabsList>
                  {can.review && (
                    <Button
                      type="button"
                      variant="outline"
                      disabled={!exportable}
                      onClick={() => void perform("export")}
                    >
                      Export receipt
                    </Button>
                  )}
                </div>

                {pin && (
                  <div className="border border-border bg-background p-3 text-xs">
                    Keep this SHA-256 separately on a trusted channel.
                    <Pin value={pin} label="detached pin" />
                  </div>
                )}

                {!canRun && !branch && (
                  <p className="text-xs text-muted-foreground">
                    Live experiment series require a complete recording, a registered runner, and review access.
                  </p>
                )}

                {canRun && (
                  <TabsContent value="locate" className="mt-0 space-y-4 border border-border bg-background p-4">
                    {reads.length === 0 ? (
                      <p className="text-xs text-muted-foreground">
                        No eligible top-level read calls precede a recorded model call in this run.
                      </p>
                    ) : (
                      <>
                        <div className="flex flex-col gap-1.5">
                          <Label htmlFor="exp-read-select">Upstream call</Label>
                          <select
                            id="exp-read-select"
                            className="h-9 w-full border border-input bg-background px-3 text-sm text-foreground outline-none focus-visible:border-ring focus-visible:ring-[3px] focus-visible:ring-ring/50"
                            value={read}
                            onChange={(e) => {
                              setRead(e.target.value);
                              setReplacement(prompt(reads.find((s) => s.id === e.target.value)));
                            }}
                          >
                            {reads.map((s) => (
                              <option key={s.id} value={s.id}>
                                {describe(s)}
                              </option>
                            ))}
                          </select>
                        </div>
                        <div className="flex flex-col gap-1.5">
                          <Label htmlFor="candidate-output">Proposed replacement output (JSON)</Label>
                          <JsonEditor
                            id="candidate-output"
                            label="Proposed replacement output (JSON)"
                            filename="candidate.json"
                            value={replacement}
                            onChange={setReplacement}
                            onError={setError}
                            disabled={busy}
                          />
                        </div>
                        <div className="flex flex-wrap items-center justify-between gap-3">
                          <p className="text-xs text-muted-foreground">
                            {baseline.support !== "contradicted" ? "Requires a contradicted baseline. " : ""}
                            Two counterbalanced rounds (control, sham, edit). Only repeatable recovery earns a lead.
                          </p>
                          <Button
                            type="button"
                            variant="default"
                            disabled={!read || !replacement.trim() || baseline.support !== "contradicted"}
                            onClick={() => void perform("locate")}
                          >
                            Run causal bisect
                          </Button>
                        </div>
                      </>
                    )}
                  </TabsContent>
                )}

                {canRun && (
                  <TabsContent value="models" className="mt-0 space-y-4 border border-border bg-background p-4">
                    {calls.length === 0 ? (
                      <p className="text-xs text-muted-foreground">
                        No eligible top-level model calls were recorded in this run.
                      </p>
                    ) : (
                      <>
                        <div className="flex flex-col gap-1.5">
                          <Label htmlFor="exp-model-select">Model call</Label>
                          <select
                            id="exp-model-select"
                            className="h-9 w-full border border-input bg-background px-3 text-sm text-foreground outline-none focus-visible:border-ring focus-visible:ring-[3px] focus-visible:ring-ring/50"
                            value={model}
                            onChange={(e) => {
                              setModel(e.target.value);
                              setSelected([]);
                            }}
                          >
                            {calls.map((s) => (
                              <option key={s.id} value={s.id}>
                                {describe(s)} · {s.model}
                              </option>
                            ))}
                          </select>
                        </div>
                        {alternatives.length === 0 ? (
                          <p className="text-xs text-muted-foreground">
                            No alternative models are configured for this call.
                          </p>
                        ) : (
                          <>
                            <div className="flex flex-wrap gap-3">
                              {alternatives.map((m) => (
                                <label
                                  key={m}
                                  className="flex cursor-pointer items-center gap-2 border border-border bg-card px-3 py-2 font-mono text-xs"
                                >
                                  <input
                                    type="checkbox"
                                    checked={selected.includes(m)}
                                    onChange={(e) =>
                                      setSelected(
                                        e.target.checked
                                          ? [...selected, m]
                                          : selected.filter((item) => item !== m),
                                      )
                                    }
                                  />
                                  {m}
                                </label>
                              ))}
                            </div>
                            <div className="flex flex-wrap items-center justify-between gap-3">
                              <p className="text-xs text-muted-foreground">
                                Two rounds · {2 * (1 + selected.length)} requests including unchanged controls.
                              </p>
                              <Button
                                type="button"
                                variant="default"
                                disabled={!model || !selected.length || selected.length > 8}
                                onClick={() => void perform("matrix")}
                              >
                                Run model matrix
                              </Button>
                            </div>
                          </>
                        )}
                      </>
                    )}
                  </TabsContent>
                )}

                <TabsContent value="verify" className="mt-0 space-y-4 border border-border bg-background p-4">
                  <div className="grid gap-4 sm:grid-cols-2">
                    <div className="flex flex-col gap-1.5">
                      <Label htmlFor="exp-receipt-file">Receipt file (.json)</Label>
                      <Input
                        id="exp-receipt-file"
                        type="file"
                        accept=".json"
                        onChange={(e) => {
                          setFile(e.target.files?.[0] ?? null);
                          setVerified("");
                        }}
                      />
                    </div>
                    <div className="flex flex-col gap-1.5">
                      <Label htmlFor="exp-trusted-pin">Trusted SHA-256</Label>
                      <Input
                        id="exp-trusted-pin"
                        className="font-mono text-xs"
                        value={trusted}
                        onChange={(e) => {
                          setTrusted(e.target.value);
                          setVerified("");
                        }}
                      />
                    </div>
                  </div>
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <p className="text-xs text-muted-foreground">
                      Recomputed locally on this Studio with the applied clocks. No provider or agent is called.
                    </p>
                    <Button
                      type="button"
                      variant="default"
                      disabled={!file || !trusted.trim()}
                      onClick={() => void perform("verify")}
                    >
                      Recompute support
                    </Button>
                  </div>
                  {verified && (
                    <p role="status" className="text-xs font-medium text-foreground">
                      {verified}
                    </p>
                  )}
                </TabsContent>
              </Tabs>
            </div>
          </fieldset>
          {busy && (
            <p role="status" className="text-xs text-muted-foreground">
              Working…
            </p>
          )}
          {error && <Notice tone="bad">{error}</Notice>}
        </CardContent>
      </Card>
    </div>
  );
}
