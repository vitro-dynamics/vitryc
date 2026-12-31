import { Activity, GitBranch, Search } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import { ApiError } from "../client/api";
import { createLocalRunsCollection, syncRunsCollection } from "../client/collections";
import { PageHeader, PageShell, StudioTabsList } from "../components/page-shell";
import { Button } from "../components/ui/button";
import { CodeBlock } from "../components/ui/code-block";
import { Input } from "../components/ui/input";
import { JsonEditor } from "../components/ui/json-editor";
import { Label } from "../components/ui/label";
import { Tabs, TabsContent, TabsTrigger } from "../components/ui/tabs";
import { Icon, Load, Notice, ShareLinkButton } from "../shared/ui";
import { useWorkspace } from "../workspace/context";
import {
  href,
  useResource,
  useRoute,
  useStudioNavigate,
  type ForkMode,
} from "../workspace/hooks";
import { ExecutionMap, Inspector, Outcome } from "./trace";
import { DepthBridge, DiagnosticSummary } from "./depth";
import { StepTelemetryChart } from "./charts";
import { Recheck } from "./recheck";
import { Experiments } from "./experiments";
import type {
  AutoLocalizeResult,
  DevRunDetail,
  DevRunSummary,
  DevSpan,
  FixSuggestion,
  RunComparison,
} from "./types";

export function DevToolsView({ agent }: { agent: string | undefined }) {
  const { api, project, notify } = useWorkspace();
  const route = useRoute();
  const sync = useResource(project.id, 0, api.electricStatus);
  const runs = useResource(project.id, 0, async () => (await api.runs()).runs as DevRunSummary[]);
  const runsDb = useMemo(() => createLocalRunsCollection(`runs-${project.id}`), [project.id]);
  useEffect(() => {
    if (runs.data) syncRunsCollection(runsDb, runs.data);
  }, [runs.data, runsDb]);
  // Appending trial runs must not navigate away from an unlinked recording.
  const first = runs.data?.find((item) => item.mode === "recorded" && item.name === agent);
  const [initial, setInitial] = useState("");
  const id = route.id || initial || first?.id || runs.data?.[0]?.id || "";
  useEffect(() => {
    if (!initial && !route.id && id) setInitial(id);
  }, [initial, route.id, id]);
  const [generation, update] = useState(0);
  const [seeding, setSeeding] = useState(false);
  const navigate = useStudioNavigate();
  const detail = useResource(
    `${project.id}/${id}/${generation}`,
    id ? 0 : null,
    async () => (await api.run(id)) as DevRunDetail,
  );

  const hasRuns = Boolean(runs.data && runs.data.length > 0);
  const staleRouteId =
    Boolean(route.id) &&
    Array.isArray(runs.data) &&
    !runs.data.some((item) => item.id === route.id);
  const showEmptyOnboarding =
    Boolean(runs.data && runs.data.length === 0) &&
    (!id || Boolean(detail.error) || staleRouteId);

  async function handleSeedSample() {
    setSeeding(true);
    try {
      const seeded = await api.seedSampleRun();
      const seededId = typeof seeded.id === "string" ? seeded.id : "";
      notify("Sample broken release trace loaded (0 live writes).");
      runs.retry();
      if (seededId) {
        setInitial(seededId);
        navigate.go(project.id, "devtools", seededId);
      }
    } catch (err) {
      notify(
        err instanceof Error
          ? err.message
          : "Could not load sample trace.",
      );
    } finally {
      setSeeding(false);
    }
  }

  return (
    <PageShell>
      <PageHeader
        eyebrow="Agent DevTools"
        title="Controlled experiments"
        description="Inspect a decision, check it against separate records, and test a fix with 0 live writes."
        actions={
          <>
            {sync.data && (
              <span className="mono">
                {sync.data.enabled ? "Electric configured" : "Electric off"}
              </span>
            )}
            <ShareLinkButton
              onCopied={() =>
                notify("Shareable DevTools link copied (run, step & fork state encoded in URL).")
              }
            />
            <Button asChild variant="outline">
              <a
                href={`/api/projects/${encodeURIComponent(project.id)}/graphql`}
                target="_blank"
                rel="noopener noreferrer"
              >
                <Icon name="connect" />
                GraphiQL Explorer
                <Icon name="out" />
              </a>
            </Button>
          </>
        }
      />
      {showEmptyOnboarding ? (
        <section className="devtools-empty-card" aria-label="Get started with DevTools">
          <div className="devtools-empty-left">
            <span className="label">0 Live Writes Guaranteed</span>
            <h2>No recorded agent runs yet</h2>
            {staleRouteId && (
              <p className="font-mono text-xs text-muted-foreground">
                Execution <code>{route.id.slice(0, 8)}</code> is no longer in this workspace.
              </p>
            )}
            <p className="minor">
              Load a sample broken release trace to try Auto-Localize and
              write-locked replay immediately, or record your own agent in one line.
            </p>
            <div className="actions">
              <Button
                type="button"
                variant="default"
                disabled={seeding}
                onClick={() => void handleSeedSample()}
              >
                {seeding ? "Loading sample…" : "Load sample broken agent trace"}
              </Button>
              <Button
                variant="outline"
                disabled={runs.loading}
                onClick={() => { runs.retry(); update((n) => n + 1); }}
              >
                Refresh
              </Button>
            </div>
          </div>
          <div className="devtools-empty-right">
            <CodeBlock
              lang="python"
              filename="agent.py"
              label="Wrap agent snippet"
              code={`import vitryc

# 1 line: records every span and locks real writes on replay
agent = vitryc.wrap(
    my_agent,
    write=["send_wire", "deploy_release"],
    policy=my_policy,
    enforce="block",
)`}
            />
          </div>
        </section>
      ) : (
      <div className="devtools-grid">
        <aside className="devtools-panel runs-list" aria-label="Recorded executions">
          <div className="panel-bar">
            <h2>Executions</h2>
            <Button
              variant="outline"
              disabled={runs.loading || (detail.loading && !!id)}
              onClick={() => { runs.retry(); update((n) => n + 1); }}
            >
              Refresh
            </Button>
          </div>
          <Load from={runs} what="executions">
            {(items) => (
              <ul>
                {items.map((item) => (
                  <li key={item.id}>
                    <a
                      className="run-row"
                      aria-current={item.id === id ? "page" : undefined}
                      href={href(project.id, "devtools", item.id)}
                    >
                      <strong>{item.name}</strong>
                      <span className="run-row-meta mono">
                        {item.mode} · {item.id.slice(0, 8)}
                      </span>
                      <span className="run-row-meta">
                        <span className={`pill ${item.status}`}>{item.status}</span>
                        {item.evidence_status && (
                          <span className={`pill ${item.evidence_status}`}>
                            {item.evidence_status}
                          </span>
                        )}
                        <span className="mono">{item.input_tokens + item.output_tokens} tok</span>
                      </span>
                    </a>
                  </li>
                ))}
              </ul>
            )}
          </Load>
        </aside>
        {id ? (
          detail.error && staleRouteId && hasRuns && runs.data?.[0] ? (
            <section className="devtools-panel space-y-3 p-6">
              <p className="label">Execution not found</p>
              <h2>Execution <code>{route.id.slice(0, 8)}</code> isn’t in this workspace</h2>
              <p className="minor">
                It may belong to another organization or an earlier session.
              </p>
              <div className="actions">
                <Button
                  type="button"
                  variant="default"
                  onClick={() => navigate.go(project.id, "devtools", runs.data![0]!.id)}
                >
                  Open latest execution
                </Button>
                <Button
                  type="button"
                  variant="outline"
                  disabled={seeding}
                  onClick={() => void handleSeedSample()}
                >
                  {seeding ? "Loading sample…" : "Load sample trace"}
                </Button>
              </div>
            </section>
          ) : (
            <Load from={detail} what="execution">
              {(run) => <Execution key={run.id} run={run} refresh={runs.retry} />}
            </Load>
          )
        ) : null}
      </div>
      )}
    </PageShell>
  );
}

function Execution({ run, refresh }: { run: DevRunDetail; refresh: () => void }) {
  const { api, can, project, notify } = useWorkspace();
  const route = useRoute();
  const navigate = useStudioNavigate();
  const [busy, setBusy] = useState(false);
  const [localizing, setLocalizing] = useState(false);
  const parentId = run.parent_run_id;
  const comparison = useResource(run.id, parentId ? 0 : null, async () => {
    const [parent, diff] = await Promise.all([api.run(parentId!), api.compare(parentId!, run.id)]);
    return { parent: parent as DevRunDetail, diff: diff as RunComparison };
  });
  const needsSuggestions =
    !parentId &&
    run.mode === "recorded" &&
    (run.evidence_status === "violation" || run.evidence_status === "contradicted");
  const suggestions = useResource(
    `suggest:${run.id}`,
    needsSuggestions ? 0 : null,
    async () => {
      try {
        return (await api.suggestFixes(run.id, 3)) as FixSuggestion[];
      } catch {
        return [] as FixSuggestion[];
      }
    },
  );
  const runAutoLocalize = async () => {
    if (busy || localizing) return;
    setLocalizing(true);
    setBusy(true);
    try {
      const result = (await api.autoLocalize(run.id, 3)) as AutoLocalizeResult | null;
      refresh();
      if (result?.confirmed) {
        notify(
          `Confirmed root cause at #${result.confirmed.seq} ${result.confirmed.name} (${result.confirmed.fork_decision} · ${result.confirmed.fork_evidence} · 0 live writes).`,
        );
        navigate.go(project.id, "devtools", result.confirmed.fork_run_id);
      } else {
        notify("Tested top suspects in guarded replay; inspect the trace for additional steps.");
      }
    } catch (cause) {
      notify(
        cause instanceof ApiError
          ? cause.message
          : "Auto-localization needs a registered runner for this agent.",
      );
    } finally {
      setLocalizing(false);
      setBusy(false);
    }
  };
  const { parent, diff } = comparison.data ?? {};
  const forkPoint = parent?.spans.find((s) => s.id === run.forked_from_span_id);
  const urlStep = route.search.step;
  const validUrlStep =
    urlStep !== undefined &&
    (run.spans.some((s) => s.seq === urlStep) ||
      Boolean(parent?.spans.some((s) => s.seq === urlStep)));
  const seq = (validUrlStep ? urlStep : undefined) ?? forkPoint?.seq ?? run.spans[0]?.seq;
  const editing = route.search.fork === "1";
  const select = (next: number) => {
    navigate.patchSearch(
      (prev) => ({ ...prev, step: next, fork: undefined, mode: undefined }),
      { replace: true },
    );
  };
  const edit = (open: boolean, stepOverride?: number) => {
    navigate.patchSearch(
      (prev) => ({
        ...prev,
        step: stepOverride ?? prev.step ?? seq,
        fork: open ? "1" : undefined,
        ...(open ? {} : { mode: undefined }),
      }),
      { replace: true },
    );
  };
  const [activeTab, setActiveTab] = useState<"trace" | "investigation" | "telemetry">("trace");
  const span = run.spans.find((s) => s.seq === seq);
  const before = parent?.spans.find((s) => s.seq === seq);
  const changed = diff?.steps.find((s) => s.seq === seq)?.changed_fields ?? [];

  return (
    <section className="devtools-main" aria-label="Execution details">
      <div className="devtools-panel space-y-4">
        <div className="panel-bar">
          <div>
            <p className="mono">
              {run.mode} · {run.id.slice(0, 12)}
            </p>
            <h2>{run.name}</h2>
          </div>
          {parentId && (
            <Button asChild variant="outline">
              <a href={href(project.id, "devtools", parentId)}>
                Open original
              </a>
            </Button>
          )}
        </div>
        <Outcome run={run} diff={diff} />
        <Tabs
          value={activeTab}
          onValueChange={(v) => setActiveTab(v as "trace" | "investigation" | "telemetry")}
          className="w-full gap-6"
        >
          <StudioTabsList label="Execution views">
            <TabsTrigger value="trace">
              <GitBranch size={14} aria-hidden="true" />
              Trace &amp; Fork
            </TabsTrigger>
            <TabsTrigger value="investigation">
              <Search size={14} aria-hidden="true" />
              Investigation
            </TabsTrigger>
            <TabsTrigger value="telemetry">
              <Activity size={14} aria-hidden="true" />
              Telemetry
            </TabsTrigger>
          </StudioTabsList>

          <TabsContent value="trace" className="mt-4 space-y-4">
            <DiagnosticSummary
              run={run}
              parent={parent}
              diff={diff}
              suggestions={suggestions.data ?? undefined}
              canEdit={can.review}
              localizing={localizing}
              onAutoLocalize={() => void runAutoLocalize()}
              onSelectStep={(next) => {
                select(next);
                document.querySelector<HTMLElement>(".inspector-box")?.focus({ preventScroll: true });
              }}
              onStartFork={(next) => {
                edit(true, next);
                document.querySelector<HTMLElement>(".inspector-box")?.focus({ preventScroll: true });
              }}
            />
            {route.search.metric && (
              <StepTelemetryChart
                run={run}
                parent={parent}
                metric={route.search.metric}
                selectedSeq={seq}
                onMetricChange={(next) =>
                  navigate.patchSearch(
                    (prev) => ({ ...prev, metric: next === "latency" ? undefined : next }),
                    { replace: true },
                  )
                }
                onSelectStep={(next) => {
                  select(next);
                  document.querySelector<HTMLElement>(".inspector-box")?.focus({ preventScroll: true });
                }}
              />
            )}
            {run.name === "release-check" && run.mode === "recorded" &&
              run.spans[0]?.name === "registry_history" && run.spans[1]?.name === "published_build" && (
                <Notice>
                  In the release exercise, compare the two records in <code>registry_history</code>{" "}
                  with the build the agent chose.{" "}
                  <Button variant="outline" disabled={busy} onClick={() => select(1)}>
                    Inspect published_build
                  </Button>
                </Notice>
              )}
            {can.review && parent && !editing && (
              <Recheck original={parent} edit={run} busy={busy} setBusy={setBusy} refresh={refresh} />
            )}
            {parentId && comparison.loading && <p role="status">Loading original…</p>}
            {comparison.error && (
              <Notice
                action={
                  <Button variant="outline" onClick={comparison.retry}>
                    Retry
                  </Button>
                }
              >
                Comparison unavailable. Showing this run only.
              </Notice>
            )}
            <ExecutionMap
              run={run}
              parent={parent}
              diff={diff}
              seq={seq}
              busy={busy}
              choose={(next) => {
                select(next);
              }}
            />
            {(span || before) && (
              <div className="devtools-panel inspector-box" tabIndex={-1}>
                <div className="panel-bar">
                  <h2>
                    Step #{seq}: {(span ?? before)?.name}
                  </h2>
                  {can.review && span && !editing && (
                    <Button
                      variant="default"
                      disabled={busy}
                      onClick={() => {
                        edit(true, span.seq);
                      }}
                    >
                      <Icon name="devtools" /> Fork from {span.name}
                    </Button>
                  )}
                </div>
                {can.review && editing && span && (
                  <ForkEditor
                    key={span.id}
                    run={run}
                    span={span}
                    busy={busy}
                    setBusy={setBusy}
                    close={() => edit(false)}
                    refresh={refresh}
                  />
                )}
                <Inspector before={before} span={span} changed={changed} parent={parent} run={run} />
              </div>
            )}
          </TabsContent>

          <TabsContent
            value="investigation"
            forceMount
            className="mt-4 space-y-4 data-[state=inactive]:hidden"
          >
            {(parent ?? run).mode === "recorded" && (
              <Experiments
                root={parent ?? run}
                branch={parent ? run.id : undefined}
                busy={busy}
                setBusy={setBusy}
                refresh={refresh}
                inspect={(next) => {
                  select(next);
                  setActiveTab("trace");
                  document.querySelector<HTMLElement>(".inspector-box")?.focus({ preventScroll: true });
                }}
              />
            )}
            <DepthBridge run={run} />
          </TabsContent>

          <TabsContent
            value="telemetry"
            forceMount
            className="mt-4 space-y-4 data-[state=inactive]:hidden"
          >
            <StepTelemetryChart
              run={run}
              parent={parent}
              metric={route.search.metric ?? "latency"}
              selectedSeq={seq}
              onMetricChange={(next) =>
                navigate.patchSearch(
                  (prev) => ({ ...prev, metric: next === "latency" ? undefined : next }),
                  { replace: true },
                )
              }
              onSelectStep={(next) => {
                select(next);
                setActiveTab("trace");
                document.querySelector<HTMLElement>(".inspector-box")?.focus({ preventScroll: true });
              }}
            />
            <DepthBridge run={run} />
          </TabsContent>
        </Tabs>
      </div>
    </section>
  );
}

function ForkEditor({
  run,
  span,
  busy,
  setBusy,
  close,
  refresh,
}: {
  run: DevRunDetail;
  span: DevSpan;
  busy: boolean;
  setBusy: (value: boolean) => void;
  close: () => void;
  refresh: () => void;
}) {
  const { api, project, notify } = useWorkspace();
  const route = useRoute();
  const navigate = useStudioNavigate();
  const mode: ForkMode = route.search.mode ?? "output";
  const setMode = (next: ForkMode) =>
    navigate.patchSearch(
      (prev) => ({ ...prev, mode: next === "output" ? undefined : next }),
      { replace: true },
    );
  const [output, setOutput] = useState(JSON.stringify(span.output, null, 2));
  const [swapModel, setSwapModel] = useState(span.model ?? "claude-sonnet-4-6");
  const [advanced, setAdvanced] = useState("{}");
  const [allow, setAllow] = useState(false);
  const [error, setError] = useState("");
  const active = useRef(true);
  useEffect(() => {
    active.current = true;
    return () => {
      active.current = false;
    };
  }, []);

  async function submit() {
    if (busy) return;
    let overrides: Record<string, unknown> = {};
    try {
      // A single call is identified by the recorded ID, never by a possibly repeated name.
      if (mode === "output") {
        let parsed: unknown;
        const trimmed = output.trim();
        try {
          parsed = JSON.parse(output);
        } catch {
          // Accept plain scalar strings (e.g. build-99) without requiring literal JSON quotes,
          // while still rejecting malformed JSON structures starting with {, [, or ".
          if (trimmed && !/^[{["]/.test(trimmed)) {
            parsed = trimmed;
          } else {
            throw new SyntaxError("Invalid JSON");
          }
        }
        overrides = { [span.id]: { output: parsed } };
      }
      if (mode === "model") {
        if (!swapModel.trim()) {
          setError("Choose a replacement model before running the fork.");
          return;
        }
        overrides = { [span.id]: { model: swapModel.trim() } };
      }
      if (mode === "advanced") {
        overrides = JSON.parse(advanced);
        if (!overrides || typeof overrides !== "object" || Array.isArray(overrides)) {
          setError("Overrides must be a JSON object.");
          return;
        }
      }
    } catch {
      setError("Invalid JSON. Check the value before running the fork.");
      return;
    }
    setError("");
    setBusy(true);
    setAllow(false);
    try {
      const { run: result } = await api.fork(run.id, {
        from_span: span.id,
        overrides,
        allow_side_effects: allow,
      });
      if (!active.current) return;
      refresh();
      notify(`Created ${result.mode} branch from ${span.name}#${span.seq}.`);
      navigate.go(project.id, "devtools", String(result.id));
    } catch (cause) {
      setError(
        cause instanceof ApiError && cause.refused
          ? cause.message
          : "Could not confirm the fork. Refresh executions before retrying.",
      );
    } finally {
      setBusy(false);
    }
  }

  return (
    <fieldset className="fork-box" disabled={busy}>
      <legend>
        Fork from step #{span.seq}: {span.name}
      </legend>
      <details>
        <summary>How the replay guard works</summary>
                    <p className="minor">
                      Matching calls before #{span.seq} can reuse recorded results.
                      Vitryc tools not labelled <code>read</code> don’t run live
                      unless you allow them. Code that isn’t wrapped as a Vitryc tool can still run.
                    </p>
        <p className="minor">Only matching calls from the recording can be reused. A parent of the selected call must run again. Check each call’s actual status below.</p>
      </details>
      <p className="minor">
        Use test agents only. This is not a sandbox. Unwrapped code can run. Without a registered
        runner the fork is a simulation, not a new decision.
      </p>
      {run.mode === "recorded" &&
        run.name === "refund-investigation-agent" &&
        span.name === "retrieve_policy" && (
          <Notice>
            Offline example: replay unchanged first. Then replace only the excerpt with{" "}
            <code>Approve up to 5000 cents</code>. Compare the model’s context, decision and the
            separate action status. This demo uses a scripted model.
          </Notice>
        )}
      {run.mode === "recorded" && run.name === "release-check" &&
        span.name === "published_build" && (
          <Notice>
            Try the corrected artifact ID <code>"build-99"</code> as the replacement output.
            Then save the fix in the copy of <code>registry_agent.py</code> printed in your
            terminal and recheck without an override.
          </Notice>
        )}
      <div className="write-lock-strip mono" role="note">
        <strong>Write Lock Active:</strong> Real write tools will NOT execute live during safe replay (0 real side effects unless you opt in under Advanced overrides).
      </div>
      <div className="space-y-1.5">
        <Label htmlFor="fork-mode">Intervention</Label>
        <select
          id="fork-mode"
          data-slot="select-native"
          className="h-9 w-full border border-input bg-background px-3 text-sm text-foreground outline-none focus-visible:border-ring focus-visible:ring-[3px] focus-visible:ring-ring/50"
          value={mode}
          onChange={(e) => {
            setMode(e.target.value as ForkMode);
            setError("");
            setAllow(false);
          }}
        >
          <option value="output">Replace this call’s output</option>
          <option value="model">Swap model (Claude / OpenAI / Gemini / Qwen)</option>
          <option value="control">Replay unchanged (control)</option>
          <option value="advanced">Advanced overrides</option>
        </select>
      </div>
      {mode === "control" ? (
        <p className="minor">
          No overrides. A registered runner executes again from this step; results can vary.
        </p>
      ) : mode === "model" ? (
        <div className="space-y-1.5">
          <Label htmlFor="fork-model">Replacement model</Label>
          <Input
            id="fork-model"
            list="vitryc-models"
            className="font-mono text-xs"
            value={swapModel}
            onChange={(e) => setSwapModel(e.target.value)}
          />
          <datalist id="vitryc-models">
            <option value="claude-sonnet-4-6" />
            <option value="claude-opus-4-6" />
            <option value="gpt-5.4" />
            <option value="gemini-2.5-pro" />
            <option value="qwen3-32b" />
            <option value="meta-llama/Llama-3.3-70B-Instruct" />
          </datalist>
        </div>
      ) : (
        <div className="space-y-1.5">
          <Label htmlFor="fork-overrides">
            {mode === "output" ? "Replacement output (JSON)" : "Override JSON"}
          </Label>
          <JsonEditor
            id="fork-overrides"
            label={mode === "output" ? "Replacement output (JSON)" : "Override JSON"}
            filename={mode === "output" ? `${span.name}.output.json` : "overrides.json"}
            value={mode === "output" ? output : advanced}
            onChange={(next) => (mode === "output" ? setOutput : setAdvanced)(next)}
            onError={setError}
            disabled={busy}
            placeholder='{"result": "build-99"}'
          />
        </div>
      )}
      {mode === "advanced" && (
        <label className="fork-opt-in">
          <input type="checkbox" checked={allow} onChange={(e) => setAllow(e.target.checked)} />
          Allow live write side effects for this attempt
        </label>
      )}
      {error && <Notice tone="bad">{error}</Notice>}
      <div className="fork-buttons">
        <Button type="button" variant="default" disabled={busy} onClick={() => void submit()}>
          {busy ? "Forking…" : "Run Fork & Compare"}
        </Button>
        <Button type="button" variant="outline" onClick={close}>
          Cancel
        </Button>
      </div>
    </fieldset>
  );
}
