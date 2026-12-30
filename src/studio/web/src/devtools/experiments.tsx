import { useState } from "react";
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
type Series = { label: string; trials: Trial[]; cut: Cut; invalid: boolean; lead?: number | undefined; change?: string };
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
  if (result.error)
    return (
      <Notice
        tone="bad"
        action={
          <button className="button" onClick={result.retry}>
            Retry
          </button>
        }
      >
        Could not load independent support.
      </Notice>
    );
  if (!report)
    return result.loading ? (
      <p className="minor" role="status">
        Checking the evidence…
      </p>
    ) : branch ? null : (
      <Investigation root={root} report={null} inspect={inspect} busy={busy} />
    );
  const { question, reference, runs } = report;
  const sameTimes = series?.cut.at === question.at && series.cut.known === question.known;
  const diagnosis = !series ? undefined
    : !sameTimes ? "Earlier trials used different times. Recheck the original times before interpreting the lead."
    : series.lead != null ? `${series.change} restored support in both edits. This is a lead, not proof of a unique cause.`
    : series.invalid ? "Some trials were excluded or stopped. Do not infer a fix."
    : series.change ? "The edit did not establish a repeatable lead."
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
    <>
      <Investigation root={root} report={report} inspect={inspect} busy={busy} diagnosis={diagnosis} />
      <section className="experiment-lab" aria-label="Controlled experiments">
      <div className="panel-bar">
        <div>
          <p className="label">Independent evidence · {question.contract}</p>
          <h3>
            {question.subject} · {reference.target}
          </h3>
        </div>
        <span className={`pill ${baseline.support}`}>Original {baseline.support}</span>
      </div>
      <fieldset disabled={busy}>
        <form
          className="clocks"
          key={`${clock.at}/${clock.known}`}
          onSubmit={(e) => {
            e.preventDefault();
            const inputs = new FormData(e.currentTarget);
            changeCut({ at: Number(inputs.get("at")), known: Number(inputs.get("known")) });
          }}
        >
          <label>
            Event time
            <input type="number" name="at" min="0" max="2147483647" required defaultValue={clock.at} />
          </label>
          <label>
            Known by
            <input type="number" name="known" min="0" max="2147483647" required defaultValue={clock.known} />
          </label>
          <button className="button">Apply times</button>
          {demo &&
            [21, 25, 30].map((k, i) => (
              <button
                key={k}
                type="button"
                className="button"
                aria-pressed={clock.at === 20 && clock.known === k}
                onClick={() => changeCut({ at: 20, known: k })}
              >
                {k} · {["Pending", "Reviewed", "Corrected"][i]}
              </button>
            ))}
        </form>
        <p className="minor">
          At {clock.at}, known by {clock.known}: reference <strong>{reference.status}</strong> · clear →{" "}
          {question.positive}, violation → {question.negative}. Changing time only rechecks support.
        </p>
        {reference.failed.length > 0 && <p className="minor">Failed check: {reference.failed.join(", ")}</p>}
        {reference.missing.length > 0 && (
          <p className="minor">Missing record: {reference.missing.join(", ")}</p>
        )}
        {series && (
          <div className="series-note" role="status">
            <strong>{sameTimes ? series.label : "Previous series"}</strong> · tested at {series.cut.at}, known by {series.cut.known}.
            {sameTimes && series.lead != null && (
              <>
                {" "}
                A lead, not a unique cause.{" "}
                <button type="button" className="button" onClick={() => inspect(series.lead!)}>
                  Inspect #{series.lead}
                </button>
              </>
            )}
          </div>
        )}
        <div className="trial-scroll">
          <table className="diff-table" aria-label="Decision support and path changes">
            <thead>
              <tr>
                <th>Execution</th>
                <th>Decision</th>
                <th>Support</th>
                <th>Call path</th>
              </tr>
            </thead>
            <tbody>
              {runs.map((row, i) => {
                const t = series?.trials[i - 1];
                const title = t
                  ? `R${t.round} · ${t.condition ?? (t.control ? "control" : t.requested)}`
                  : i
                    ? "Branch"
                    : "Original";
                return (
                  <tr key={row.run} className={t?.excluded ? "excluded" : ""}>
                    <th scope="row">
                      <a href={href(project.id, "devtools", row.run)}>{title}</a>
                      {t?.requested && (
                        <small>
                          Requested: {t.requested}
                          <br />
                          Reported: {t.reported ?? "—"}
                        </small>
                      )}
                      {t?.excluded && <small>Excluded: {words(t.excluded)}</small>}
                    </th>
                    <td>
                      {row.measured ? (row.decision ?? "—") : "Unmeasured"}
                      {row.changed && <small>{delta(row.changed.decision)}</small>}
                    </td>
                    <td>
                      <span className={`pill ${row.support}`}>{row.support}</span>
                      {row.changed && <small>{delta(row.changed.support)}</small>}
                    </td>
                    <td>{row.changed ? delta(row.changed.path) : "Baseline"}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
        <div className="experiment-actions">
          {canRun && (
            <>
              <button className="button" aria-pressed={tab === "locate"} onClick={() => setTab("locate")}>
                Find upstream leads
              </button>
              <button className="button" aria-pressed={tab === "models"} onClick={() => setTab("models")}>
                Model matrix
              </button>
            </>
          )}
          {can.review && (
            <button className="button" disabled={!exportable} onClick={() => void perform("export")}>
              Export receipt
            </button>
          )}
          <button className="button" aria-pressed={tab === "verify"} onClick={() => setTab("verify")}>
            Verify receipt
          </button>
        </div>
        {pin && (
          <div className="receipt-pin">
            Keep this SHA-256 separately on a trusted channel.
            <Pin value={pin} label="detached pin" />
          </div>
        )}
        {!canRun && !branch && (
          <p className="minor">
            Experiments require a complete recording, a registered runner and review access.
          </p>
        )}
        {canRun && tab === "locate" && (
          <div className="experiment-form">
            {reads.length === 0 ? (
              <p className="minor">
                No eligible top-level read calls precede a recorded model call in this run.
              </p>
            ) : (
              <>
                <label>
                  Upstream call
                  <select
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
                </label>
                <label>
                  Proposed output · JSON
                  <input
                    id="candidate-output"
                    value={replacement}
                    onChange={(e) => setReplacement(e.target.value)}
                  />
                </label>
                <button
                  className="button primary"
                  disabled={!read || !replacement.trim() || baseline.support !== "contradicted"}
                  onClick={() => void perform("locate")}
                >
                  Causal bisect
                </button>
                <p className="minor">
                  {baseline.support !== "contradicted" ? "Requires a contradicted baseline. " : ""}Unchanged
                  control, same-value sham, then edit. Round two reverses the order. Only repeatable recovery with
                  a changed model request earns a lead.
                </p>
              </>
            )}
          </div>
        )}
        {canRun && tab === "models" && (
          <div className="experiment-form">
            {calls.length === 0 ? (
              <p className="minor">
                No eligible top-level model calls were recorded in this run.
              </p>
            ) : (
              <>
                <label>
                  Model call
                  <select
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
                </label>
                {alternatives.length === 0 ? (
                  <p className="minor">
                    No alternative models are configured for this call.
                  </p>
                ) : (
                  <>
                    {alternatives.map((m) => (
                      <label className="model-choice" key={m}>
                        <input
                          type="checkbox"
                          checked={selected.includes(m)}
                          onChange={(e) =>
                            setSelected(e.target.checked ? [...selected, m] : selected.filter((item) => item !== m))
                          }
                        />
                        {m}
                      </label>
                    ))}
                    <button
                      className="button primary"
                      disabled={!model || !selected.length || selected.length > 8}
                      onClick={() => void perform("matrix")}
                    >
                      Run matrix
                    </button>
                    <p className="minor">
                      Two rounds · {2 * (1 + selected.length)} requests including unchanged controls. Prefix or
                      control drift stops the series. Excluded trials are not evidence of improvement.
                    </p>
                  </>
                )}
              </>
            )}
          </div>
        )}
        {canRun && tab !== "verify" && (
          <p className="minor">
            {demo ? "The bundled exercise uses scripted models. " : ""}Custom agents may run live reads and
            billable model calls. Use isolated test agents only.
          </p>
        )}
        {tab === "verify" && (
          <div className="experiment-form">
            <label>
              Receipt file
              <input
                type="file"
                accept=".json"
                onChange={(e) => {
                  setFile(e.target.files?.[0] ?? null);
                  setVerified("");
                }}
              />
            </label>
            <label>
              Trusted SHA-256
              <input
                value={trusted}
                onChange={(e) => {
                  setTrusted(e.target.value);
                  setVerified("");
                }}
              />
            </label>
            <button
              className="button primary"
              disabled={!file || !trusted.trim()}
              onClick={() => void perform("verify")}
            >
              Recompute support
            </button>
            <p className="minor">
              Sent only to this Studio. Use independently obtained records and the same applied times. No
              provider or agent is called.
            </p>
            {verified && <p role="status">{verified}</p>}
          </div>
        )}
      </fieldset>
      {busy && <p role="status">Working…</p>}
      {error && <Notice tone="bad">{error}</Notice>}
      </section>
    </>
  );
}
