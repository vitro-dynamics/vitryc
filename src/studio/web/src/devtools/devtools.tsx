import { useEffect, useState } from "react";
import { ApiError } from "../client/api";
import { useWorkspace } from "../workspace/context";
import { Empty, Icon, Notice } from "../shared/ui";

export type DevSpan = {
  id: string;
  seq: number;
  parent_id: string | null;
  name: string;
  kind: string;
  effect: string;
  status: string;
  model: string | null;
  input: unknown;
  output: unknown;
  context: unknown;
  error: string | null;
  input_tokens: number;
  output_tokens: number;
  latency_ms: number;
  replayed_from_span_id: string | null;
  overridden: boolean;
};

export type DevRunSummary = {
  id: string;
  name: string;
  status: string;
  parent_run_id: string | null;
  forked_from_span_id: string | null;
  evidence_status: string | null;
  started_at: string;
  latency_ms: number;
  input_tokens: number;
  output_tokens: number;
  decision: unknown;
  span_count: number;
};

export type DevRunDetail = DevRunSummary & {
  overrides: Record<string, unknown>;
  evidence: Record<string, unknown> | null;
  spans: DevSpan[];
};

export type RunComparison = {
  original_run_id: string;
  experiment_run_id: string;
  forked_from_span_id: string | null;
  replayed_steps: number;
  diverged_steps: number;
  summary: {
    decision: { original: unknown; experiment: unknown };
    status: { original: unknown; experiment: unknown };
    evidence: { original: unknown; experiment: unknown };
    input_tokens: { original: number; experiment: number; delta: number };
    output_tokens: { original: number; experiment: number; delta: number };
    latency_ms: { original: number; experiment: number; delta: number };
  };
  steps: Array<{
    seq: number;
    name: string;
    original_status: string | null;
    experiment_status: string | null;
    replayed: boolean;
    overridden: boolean;
    changed_fields: string[];
  }>;
};

const pretty = (value: unknown) =>
  value === null || value === undefined ? "—" : JSON.stringify(value, null, 2);

const shortVal = (value: unknown) =>
  value === null || value === undefined
    ? "—"
    : typeof value === "string"
      ? value
      : JSON.stringify(value);

export function DevToolsView() {
  const { api, can, notify } = useWorkspace();
  const [runs, setRuns] = useState<DevRunSummary[]>([]);
  const [selectedId, setSelectedId] = useState<string>("");
  const [detail, setDetail] = useState<DevRunDetail | null>(null);
  const [selectedSpanIdx, setSelectedSpanIdx] = useState<number>(0);
  const [comparison, setComparison] = useState<RunComparison | null>(null);
  const [electricInfo, setElectricInfo] = useState<{
    enabled: boolean;
    origin: string | null;
    tables: string[];
  } | null>(null);

  const [showFork, setShowFork] = useState(false);
  const [overrideText, setOverrideText] = useState("{}");
  const [forkDecision, setForkDecision] = useState("");
  const [forkEvidence, setForkEvidence] = useState("clear");
  const [allowSideEffects, setAllowSideEffects] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const [showSchema, setShowSchema] = useState(false);
  const [schemaSdl, setSchemaSdl] = useState<string>("");

  const loadRuns = async (pickId?: string) => {
    try {
      const data = await api.runs();
      const list = (data.runs ?? []) as DevRunSummary[];
      setRuns(list);
      const next = pickId || selectedId || list[0]?.id || "";
      if (next) setSelectedId(next);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not load runs.");
    }
  };

  useEffect(() => {
    void loadRuns();
    api
      .electricStatus()
      .then((s) =>
        setElectricInfo({
          enabled: Boolean(s.enabled),
          origin: typeof s.origin === "string" ? s.origin : null,
          tables: Array.isArray(s.tables) ? s.tables.map(String) : [],
        }),
      )
      .catch(() => {});
  }, [api]);

  useEffect(() => {
    if (!selectedId) {
      setDetail(null);
      return;
    }
    let active = true;
    api
      .run(selectedId)
      .then((res) => {
        if (!active) return;
        const run = res as unknown as DevRunDetail;
        setDetail(run);
        setSelectedSpanIdx(0);
        if (run.parent_run_id) {
          api
            .compare(run.parent_run_id, run.id)
            .then((cmp) => active && setComparison(cmp as unknown as RunComparison))
            .catch(() => active && setComparison(null));
        } else {
          setComparison(null);
        }
      })
      .catch((cause) => {
        if (active) setError(cause instanceof Error ? cause.message : "Failed to load run.");
      });
    return () => {
      active = false;
    };
  }, [api, selectedId]);

  const openSchemaDocs = async () => {
    const next = !showSchema;
    setShowSchema(next);
    if (next && !schemaSdl) {
      try {
        setSchemaSdl(await api.graphqlSchema());
      } catch (cause) {
        setSchemaSdl(
          cause instanceof Error ? `# ${cause.message}` : "# GraphQL schema unavailable.",
        );
      }
    }
  };

  const span = detail?.spans[selectedSpanIdx] ?? null;

  const startFork = () => {
    if (!span) return;
    setShowFork(true);
    setError("");
    setForkDecision(
      typeof detail?.decision === "string" ? detail.decision : "approved",
    );
    setForkEvidence(detail?.evidence_status ?? "clear");
    setOverrideText(
      JSON.stringify(
        {
          [span.name]: {
            output: span.output ?? {},
            ...(span.model ? { model: span.model } : {}),
          },
        },
        null,
        2,
      ),
    );
  };

  const submitFork = async () => {
    if (!detail || !span || busy) return;
    let parsed: Record<string, unknown>;
    try {
      parsed = JSON.parse(overrideText);
      if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
        throw new Error("Overrides must be a JSON object.");
      }
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Invalid JSON override.");
      return;
    }
    setBusy(true);
    setError("");
    try {
      const result = await api.fork(detail.id, {
        from_span: span.name,
        overrides: parsed,
        allow_side_effects: allowSideEffects,
        decision: forkDecision || undefined,
        evidence_status: forkEvidence || undefined,
      });
      const forkedRun = result.run as DevRunDetail;
      const cmp = result.comparison as RunComparison;
      setComparison(cmp);
      setShowFork(false);
      await loadRuns(forkedRun.id);
      notify(`Forked from ${span.name} (${cmp.replayed_steps} upstream step(s) replayed).`);
    } catch (cause) {
      setError(
        cause instanceof ApiError
          ? cause.message
          : "Fork failed. Check override syntax and permissions.",
      );
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="devtools">
      <header className="devtools-head">
        <div>
          <p className="label">Agent DevTools</p>
          <h1>Inspect, Fork &amp; Verify</h1>
          <p className="minor">
            Inspect full execution payloads, branch from any step with deterministic upstream
            cassette replay, and verify claims against external evidence.
          </p>
        </div>
        <div className="devtools-actions">
          <span
            className={electricInfo?.enabled ? "pill ok" : "pill"}
            title={
              electricInfo?.enabled
                ? `Connected to Electric Sync (${electricInfo.origin ?? "local"})`
                : "Running in zero-Docker local SQLite mode"
            }
          >
            {electricInfo?.enabled ? "Electric Sync: Live" : "Local SQLite"}
          </span>
          <button className="button" onClick={() => void openSchemaDocs()}>
            <Icon name="connect" />
            {showSchema ? "Hide GraphQL Docs" : "GraphQL Schema Docs"}
          </button>
        </div>
      </header>

      {error && <Notice>{error}</Notice>}

      {showSchema && (
        <section className="devtools-panel schema-panel" aria-label="Embedded GraphQL schema docs">
          <div className="panel-bar">
            <h2>Embedded GraphQL Schema Documentation</h2>
            <span className="mono">GET /graphql/schema · POST /graphql</span>
          </div>
          <pre className="code-block">{schemaSdl || "Loading schema…"}</pre>
        </section>
      )}

      {!runs.length ? (
        <Empty title="No recorded agent runs yet" icon="devtools">
          Instrument an agent with <code>vitryc.start()</code> and{" "}
          <code>with vitryc.trace(...)</code> to inspect and fork executions here.
        </Empty>
      ) : (
        <div className="devtools-grid">
          <aside className="devtools-panel runs-list" aria-label="Recorded executions">
            <h2>Executions ({runs.length})</h2>
            <ul>
              {runs.map((item) => (
                <li key={item.id}>
                  <button
                    className={item.id === selectedId ? "run-row active" : "run-row"}
                    onClick={() => {
                      setSelectedId(item.id);
                      setShowFork(false);
                    }}
                  >
                    <div className="run-row-top">
                      <strong>{item.name}</strong>
                      <span className={`pill ${item.status}`}>{item.status}</span>
                    </div>
                    <div className="run-row-meta mono">
                      <span>{item.parent_run_id ? "Fork" : "Original"}</span>
                      <span>{item.input_tokens + item.output_tokens} tok</span>
                      {item.evidence_status && (
                        <span className={`pill ${item.evidence_status}`}>
                          {item.evidence_status}
                        </span>
                      )}
                    </div>
                  </button>
                </li>
              ))}
            </ul>
          </aside>

          <section className="devtools-main">
            {detail && (
              <>
                <div className="devtools-panel">
                  <div className="panel-bar">
                    <div>
                      <h2>{detail.name}</h2>
                      <p className="minor mono">
                        Run {detail.id.slice(0, 12)} · Decision: {shortVal(detail.decision)} ·{" "}
                        {detail.input_tokens} in / {detail.output_tokens} out ·{" "}
                        {detail.latency_ms.toFixed(1)} ms
                      </p>
                    </div>
                    {can.review && span && (
                      <button className="button primary" onClick={startFork}>
                        <Icon name="devtools" />
                        Fork from {span.name}
                      </button>
                    )}
                  </div>

                  <ol className="span-chain" aria-label="Execution steps">
                    {detail.spans.map((step, idx) => (
                      <li key={step.id}>
                        <button
                          className={idx === selectedSpanIdx ? "span-node active" : "span-node"}
                          onClick={() => setSelectedSpanIdx(idx)}
                        >
                          <span className="mono">#{step.seq}</span>
                          <strong>{step.name}</strong>
                          <span className="pill">{step.kind}</span>
                          {step.effect !== "read" && (
                            <span className="pill violation">{step.effect}</span>
                          )}
                          <span className={`pill ${step.status}`}>{step.status}</span>
                          {step.overridden && <span className="pill ok">overridden</span>}
                          <span className="mono right">
                            {step.latency_ms.toFixed(1)} ms
                          </span>
                        </button>
                      </li>
                    ))}
                  </ol>
                </div>

                {showFork && span && (
                  <div className="devtools-panel fork-box">
                    <h2>Fork from step #{span.seq}: {span.name}</h2>
                    <p className="minor">
                      Steps before #{span.seq} replay deterministically from the recorded cassette
                      (0 ms). Write/external tools are blocked by default unless explicitly allowed.
                    </p>
                    <label htmlFor="fork-overrides">Override JSON</label>
                    <textarea
                      id="fork-overrides"
                      rows={6}
                      className="mono"
                      value={overrideText}
                      onChange={(e) => setOverrideText(e.target.value)}
                    />
                    <div className="fork-row">
                      <label>
                        Expected decision
                        <input
                          value={forkDecision}
                          onChange={(e) => setForkDecision(e.target.value)}
                        />
                      </label>
                      <label>
                        Evidence status
                        <select
                          value={forkEvidence}
                          onChange={(e) => setForkEvidence(e.target.value)}
                        >
                          <option value="clear">clear</option>
                          <option value="unknown">unknown</option>
                          <option value="violation">violation</option>
                        </select>
                      </label>
                      <label className="check">
                        <input
                          type="checkbox"
                          checked={allowSideEffects}
                          onChange={(e) => setAllowSideEffects(e.target.checked)}
                        />
                        Allow live write side effects
                      </label>
                    </div>
                    <div className="fork-buttons">
                      <button
                        className="button primary"
                        disabled={busy}
                        onClick={() => void submitFork()}
                      >
                        {busy ? "Forking…" : "Run Fork & Compare"}
                      </button>
                      <button className="button" onClick={() => setShowFork(false)}>
                        Cancel
                      </button>
                    </div>
                  </div>
                )}

                {span && (
                  <div className="devtools-panel inspector-box">
                    <div className="panel-bar">
                      <h2>
                        Step #{span.seq}: {span.name}
                      </h2>
                      <span className="mono">
                        {span.kind} · effect={span.effect} · model={span.model ?? "—"}
                      </span>
                    </div>
                    <div className="inspector-columns">
                      <div>
                        <h3>Input</h3>
                        <pre className="code-block">{pretty(span.input)}</pre>
                      </div>
                      <div>
                        <h3>Context / Prompt</h3>
                        <pre className="code-block">{pretty(span.context)}</pre>
                      </div>
                      <div>
                        <h3>Output</h3>
                        <pre className="code-block">{pretty(span.output)}</pre>
                      </div>
                      <div>
                        <h3>Evidence / Error</h3>
                        <pre className="code-block">
                          {span.error ? span.error : pretty(detail.evidence)}
                        </pre>
                      </div>
                    </div>
                  </div>
                )}

                {comparison && (
                  <div className="devtools-panel diff-box" aria-label="Original vs Fork comparison">
                    <div className="panel-bar">
                      <h2>Original vs. Fork Comparison</h2>
                      <span className="mono">
                        {comparison.replayed_steps} replayed · {comparison.diverged_steps} diverged
                      </span>
                    </div>
                    <table className="diff-table">
                      <thead>
                        <tr>
                          <th>Measurement</th>
                          <th>Original</th>
                          <th>Experiment</th>
                        </tr>
                      </thead>
                      <tbody>
                        <tr>
                          <td>Decision</td>
                          <td>{shortVal(comparison.summary.decision.original)}</td>
                          <td>{shortVal(comparison.summary.decision.experiment)}</td>
                        </tr>
                        <tr>
                          <td>Status</td>
                          <td>{shortVal(comparison.summary.status.original)}</td>
                          <td>{shortVal(comparison.summary.status.experiment)}</td>
                        </tr>
                        <tr>
                          <td>Evidence finding</td>
                          <td>{shortVal(comparison.summary.evidence.original)}</td>
                          <td>{shortVal(comparison.summary.evidence.experiment)}</td>
                        </tr>
                        <tr>
                          <td>Input tokens</td>
                          <td className="mono">{comparison.summary.input_tokens.original}</td>
                          <td className="mono">
                            {comparison.summary.input_tokens.experiment} (
                            {comparison.summary.input_tokens.delta >= 0 ? "+" : ""}
                            {comparison.summary.input_tokens.delta})
                          </td>
                        </tr>
                        <tr>
                          <td>Latency (ms)</td>
                          <td className="mono">{comparison.summary.latency_ms.original}</td>
                          <td className="mono">{comparison.summary.latency_ms.experiment}</td>
                        </tr>
                      </tbody>
                    </table>
                  </div>
                )}
              </>
            )}
          </section>
        </div>
      )}
    </div>
  );
}
