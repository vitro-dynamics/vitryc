import { Activity, Clock, CornerDownRight, GitBranch, RefreshCw, Search, Sparkles, Trash2 } from "lucide-react";
import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { ApiError } from "../client/api";
import { createLocalRunsCollection, syncRunsCollection } from "../client/collections";
import {
  CausalCanvas,
  type CausalBranchItem,
  type CausalNodeItem,
} from "../components/causal-canvas";
import { PageHeader, PageShell, StudioTabsList } from "../components/page-shell";
import { UiBadge } from "../components/ui/badge";
import { Button } from "../components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "../components/ui/card";
import { CodeBlock } from "../components/ui/code-block";
import { Input } from "../components/ui/input";
import { JsonEditor } from "../components/ui/json-editor";
import { Label } from "../components/ui/label";
import { Tabs, TabsContent, TabsTrigger } from "../components/ui/tabs";
import { VerifyAssignCard } from "../components/verify-assign";
import { FORK_MODEL_SUGGESTIONS } from "../config/studio";
import { Icon, Load, Notice, ShareLinkButton, Time } from "../shared/ui";
import { useWorkspace } from "../workspace/context";
import {
  href,
  useResource,
  useRoute,
  useStudioNavigate,
  type ForkMode,
} from "../workspace/hooks";
import { RuntimeGuardrailsCard } from "./anomalies";
import { AuditPanel } from "./audit";
import { StepTelemetryChart } from "./charts";
import { DepthBridge, DiagnosticSummary } from "./depth";
import { Experiments } from "./experiments";
import { Recheck } from "./recheck";
import { Inspector, Outcome } from "./trace";
import type {
  AutoLocalizeResult,
  DevRunDetail,
  DevRunSummary,
  DevSpan,
  FixSuggestion,
  RunComparison,
} from "./types";

type DevToolsTab = "trace" | "audit" | "investigation" | "telemetry";
type RunFilter = "all" | "recorded" | "forks" | "violations";

function formatExactTime(stamp: string): string {
  const parsed = Date.parse(stamp);
  if (Number.isNaN(parsed)) return stamp;
  return new Date(parsed).toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function DevToolsView({ agent }: { agent: string | undefined }) {
  const { api, can, localFirst, project, notify } = useWorkspace();
  const route = useRoute();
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
  const [pruning, setPruning] = useState(false);
  const [runFilter, setRunFilter] = useState<RunFilter>("all");
  const [runQuery, setRunQuery] = useState("");
  const [activeTab, setActiveTab] = useState<DevToolsTab>("trace");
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
      notify(err instanceof Error ? err.message : "Could not load sample trace.");
    } finally {
      setSeeding(false);
    }
  }

  async function handlePruneOld() {
    if (pruning) return;
    setPruning(true);
    try {
      const deleted = await api.pruneExpiredRuns();
      notify(
        deleted > 0
          ? `Pruned ${deleted} expired execution${deleted === 1 ? "" : "s"}.`
          : "No expired executions to prune under your current retention window.",
      );
      if (deleted > 0) {
        runs.retry();
        update((n) => n + 1);
      }
    } catch (err) {
      notify(err instanceof Error ? err.message : "Could not prune executions.");
    } finally {
      setPruning(false);
    }
  }

  const refreshing = runs.loading || (detail.loading && !!id);

  return (
    <PageShell>
      <PageHeader
        eyebrow="Agent DevTools"
        title="Controlled experiments"
        description="Inspect recorded executions, fork steps or edit input sequences with 0 live writes, and verify fixes."
        actions={
          <>
            <Button
              type="button"
              variant="outline"
              disabled={refreshing}
              onClick={() => {
                runs.retry();
                update((n) => n + 1);
              }}
            >
              <RefreshCw
                size={14}
                className={refreshing ? "animate-spin" : undefined}
                aria-hidden="true"
              />
              Refresh
            </Button>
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
        <Card aria-label="Get started with DevTools">
          <CardContent className="grid gap-6 p-6 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.05fr)] lg:items-center">
            <div className="space-y-3">
              <UiBadge variant="clear">0 Live Writes Guaranteed</UiBadge>
              <h2 className="text-xl font-semibold tracking-tight text-foreground">
                No recorded agent runs yet
              </h2>
              {staleRouteId && (
                <p className="font-mono text-xs text-muted-foreground">
                  Execution <code>{route.id.slice(0, 8)}</code> is no longer in this workspace.
                </p>
              )}
              <p className="text-sm leading-relaxed text-muted-foreground">
                {localFirst
                  ? "Load a sample broken release trace to try the Causal Forking Canvas, Auto-Localize, and write-locked replay immediately, or record your own agent in one line."
                  : "Connect your GitHub Actions CI workflow or guard your agent with vitryc.guard() to capture real system executions, inspect violations with exact timestamps, and replay fixes with 0 live writes."}
              </p>
              <div className="flex flex-wrap items-center gap-2 pt-1">
                {localFirst ? (
                  <Button
                    type="button"
                    variant="default"
                    disabled={seeding}
                    onClick={() => void handleSeedSample()}
                  >
                    {seeding ? "Loading sample…" : "Load sample broken agent trace"}
                  </Button>
                ) : (
                  <>
                    <Button asChild variant="default">
                      <a href={href(project.id, "connect")}>Connect CI &amp; SDK</a>
                    </Button>
                    <Button asChild variant="outline">
                      <a href={href(project.id, "import")}>Import trace</a>
                    </Button>
                  </>
                )}
              </div>
            </div>
            <div>
              <CodeBlock
                lang="python"
                filename="agent.py"
                label="Guard agent snippet"
                code={`import vitryc

rules = {"amount_cents": {"max": 50_000}, "approved": True}

# 5-verb core: guard(), record(), replay(), check(), compare()
tools = vitryc.guard(
    {"fetch_order": fetch_order, "send_wire": send_wire},
    read=["fetch_*"],
    write=["send_*"],
    rules=rules,
    on_fail="block",
)

with vitryc.record("wire-agent") as run:
    run.result = my_agent(tools)`}
              />
            </div>
          </CardContent>
        </Card>
      ) : (
        <Tabs
          value={activeTab}
          onValueChange={(v) => setActiveTab(v as DevToolsTab)}
          className="w-full gap-6"
        >
          <StudioTabsList label="Execution views">
            <TabsTrigger value="trace">
              <GitBranch size={14} aria-hidden="true" />
              Trace &amp; Fork
            </TabsTrigger>
            <TabsTrigger value="audit">
              <Sparkles size={14} aria-hidden="true" />
              Why &amp; Audit
            </TabsTrigger>
            <TabsTrigger value="investigation">
              <Search size={14} aria-hidden="true" />
              Experiments
            </TabsTrigger>
            <TabsTrigger value="telemetry">
              <Activity size={14} aria-hidden="true" />
              Telemetry
            </TabsTrigger>
          </StudioTabsList>

          {(() => {
            const executionsCard = (
              <Card className="runs-list gap-0 py-0" aria-label="Recorded executions">
                <CardHeader className="space-y-2.5 border-b border-border px-4 py-3">
                  <div className="flex items-center justify-between gap-2">
                    <CardTitle>Executions</CardTitle>
                    <div className="flex items-center gap-2">
                      <span className="font-mono text-[11px] text-muted-foreground">
                        {runs.data ? runs.data.length : "—"}
                      </span>
                      {can.review && hasRuns && (
                        <Button
                          type="button"
                          variant="ghost"
                          size="xs"
                          disabled={pruning}
                          title="Prune runs older than your retention window"
                          onClick={() => void handlePruneOld()}
                        >
                          <Trash2 size={12} aria-hidden="true" />
                          {pruning ? "Pruning…" : "Prune old"}
                        </Button>
                      )}
                    </div>
                  </div>
                  {hasRuns && (
                    <div className="space-y-2">
                      <Input
                        value={runQuery}
                        onChange={(e) => setRunQuery(e.target.value)}
                        placeholder="Filter runs by name or ID…"
                        aria-label="Filter executions"
                      />
                      <div className="flex flex-wrap gap-1" role="group" aria-label="Execution filter">
                        {(
                          [
                            ["all", "All"],
                            ["recorded", "Recorded"],
                            ["forks", "Forks"],
                            ["violations", "Violations"],
                          ] as const
                        ).map(([key, label]) => (
                          <Button
                            key={key}
                            type="button"
                            size="xs"
                            variant={runFilter === key ? "default" : "outline"}
                            onClick={() => setRunFilter(key)}
                          >
                            {label}
                          </Button>
                        ))}
                      </div>
                    </div>
                  )}
                </CardHeader>
                <CardContent className="p-2">
                  <Load from={runs} what="executions">
                    {(items) => {
                      const needle = runQuery.trim().toLowerCase();
                      const matches = (item: DevRunSummary) => {
                        if (runFilter === "recorded" && item.parent_run_id) return false;
                        if (runFilter === "forks" && !item.parent_run_id) return false;
                        if (
                          runFilter === "violations" &&
                          item.evidence_status !== "violation" &&
                          item.status !== "error" &&
                          item.status !== "blocked"
                        ) {
                          return false;
                        }
                        if (!needle) return true;
                        return (
                          item.name.toLowerCase().includes(needle) ||
                          item.id.toLowerCase().includes(needle) ||
                          item.mode.toLowerCase().includes(needle)
                        );
                      };

                      // Group forks directly underneath their parent recorded execution.
                      const byId = new Map(items.map((r) => [r.id, r]));
                      const childrenByParent = new Map<string, DevRunSummary[]>();
                      const roots: DevRunSummary[] = [];
                      for (const item of items) {
                        if (item.parent_run_id && byId.has(item.parent_run_id)) {
                          const list = childrenByParent.get(item.parent_run_id) ?? [];
                          list.push(item);
                          childrenByParent.set(item.parent_run_id, list);
                        } else {
                          roots.push(item);
                        }
                      }

                      const ordered: Array<{ item: DevRunSummary; nested: boolean; forkCount: number }> = [];
                      if (runFilter === "forks") {
                        for (const item of items) {
                          if (matches(item)) ordered.push({ item, nested: false, forkCount: 0 });
                        }
                      } else {
                        for (const root of roots) {
                          const forks = childrenByParent.get(root.id) ?? [];
                          const matchingForks = forks.filter(matches);
                          if (matches(root) || matchingForks.length > 0) {
                            ordered.push({ item: root, nested: false, forkCount: forks.length });
                            for (const fk of matchingForks) {
                              ordered.push({ item: fk, nested: true, forkCount: 0 });
                            }
                          }
                        }
                      }

                      if (!ordered.length) {
                        return (
                          <p className="px-3 py-4 text-xs text-muted-foreground">
                            No executions match this filter.
                          </p>
                        );
                      }

                      return (
                        <ul className="space-y-1">
                          {ordered.map(({ item, nested, forkCount }) => {
                            const isActive = item.id === id;
                            return (
                              <li key={item.id} className={nested ? "pl-3" : undefined}>
                                <a
                                  className={`run-row block border px-3 py-2 transition-colors ${
                                    isActive
                                      ? "border-primary border-l-3 border-l-primary bg-primary/5"
                                      : nested
                                        ? "border-l-2 border-l-border border-transparent hover:border-border hover:bg-muted/50"
                                        : "border-transparent hover:border-border hover:bg-muted/50"
                                  }`}
                                  aria-current={isActive ? "page" : undefined}
                                  href={href(project.id, "devtools", item.id)}
                                >
                                  <div className="flex items-center justify-between gap-2">
                                    <strong className="flex min-w-0 items-center gap-1 truncate text-xs font-semibold text-foreground">
                                      {nested && (
                                        <CornerDownRight
                                          size={11}
                                          className="shrink-0 text-primary"
                                          aria-hidden="true"
                                        />
                                      )}
                                      <span className="truncate">{item.name}</span>
                                    </strong>
                                    {forkCount > 0 && (
                                      <span className="shrink-0 font-mono text-[10px] text-primary">
                                        {forkCount} fork{forkCount === 1 ? "" : "s"}
                                      </span>
                                    )}
                                  </div>
                                  <span className="run-row-meta mt-0.5 flex flex-wrap items-center justify-between gap-x-2 font-mono text-[10px] text-muted-foreground">
                                    <span>
                                      {item.mode} · {item.id.slice(0, 8)}
                                    </span>
                                    {item.started_at && (
                                      <span
                                        className="inline-flex items-center gap-1"
                                        title={item.started_at}
                                      >
                                        <Time stamp={item.started_at} />
                                      </span>
                                    )}
                                  </span>
                                  <span className="run-row-meta mt-1.5 flex flex-wrap items-center gap-1.5">
                                    <UiBadge
                                      variant={
                                        item.status === "ok"
                                          ? "clear"
                                          : item.status === "error" || item.status === "blocked"
                                            ? "violation"
                                            : "default"
                                      }
                                    >
                                      {item.status}
                                    </UiBadge>
                                    {item.evidence_status && (
                                      <UiBadge
                                        variant={
                                          item.evidence_status === "clear"
                                            ? "clear"
                                            : item.evidence_status === "violation"
                                              ? "violation"
                                              : "default"
                                        }
                                      >
                                        {item.evidence_status}
                                      </UiBadge>
                                    )}
                                    <span className="font-mono text-[10px] text-muted-foreground">
                                      {item.input_tokens + item.output_tokens} tok
                                    </span>
                                  </span>
                                </a>
                              </li>
                            );
                          })}
                        </ul>
                      );
                    }}
                  </Load>
                </CardContent>
              </Card>
            );

            if (!id) {
              return <div className="devtools-grid mt-5">{executionsCard}</div>;
            }
            if (detail.error && staleRouteId && hasRuns && runs.data?.[0]) {
              return (
                <div className="devtools-grid mt-5">
                  {executionsCard}
                  <Card>
                    <CardHeader>
                      <CardTitle>
                        Execution <code>{route.id.slice(0, 8)}</code> isn’t in this workspace
                      </CardTitle>
                      <CardDescription>
                        It may belong to another organization or an earlier session.
                      </CardDescription>
                    </CardHeader>
                    <CardContent className="flex flex-wrap gap-2">
                      <Button
                        type="button"
                        variant="default"
                        onClick={() => navigate.go(project.id, "devtools", runs.data![0]!.id)}
                      >
                        Open latest execution
                      </Button>
                      {localFirst && (
                        <Button
                          type="button"
                          variant="outline"
                          disabled={seeding}
                          onClick={() => void handleSeedSample()}
                        >
                          {seeding ? "Loading sample…" : "Load sample trace"}
                        </Button>
                      )}
                    </CardContent>
                  </Card>
                </div>
              );
            }
            return (
              <Load from={detail} what="execution">
                {(run) => (
                  <Execution
                    key={run.id}
                    run={run}
                    allRuns={runs.data ?? []}
                    executionsCard={executionsCard}
                    onTabChange={setActiveTab}
                    refresh={runs.retry}
                  />
                )}
              </Load>
            );
          })()}
        </Tabs>
      )}
    </PageShell>
  );
}

function Execution({
  run,
  allRuns,
  executionsCard,
  onTabChange,
  refresh,
}: {
  run: DevRunDetail;
  allRuns: DevRunSummary[];
  executionsCard: ReactNode;
  onTabChange: (tab: DevToolsTab) => void;
  refresh: () => void;
}) {
  const { api, can, project, notify } = useWorkspace();
  const route = useRoute();
  const navigate = useStudioNavigate();
  const [busy, setBusy] = useState(false);
  const [localizing, setLocalizing] = useState(false);
  const [prefill, setPrefill] = useState<{ seq: number; outputJson: string; label: string } | null>(
    null,
  );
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
  const span = run.spans.find((s) => s.seq === seq);
  const before = parent?.spans.find((s) => s.seq === seq);
  const changed = diff?.steps.find((s) => s.seq === seq)?.changed_fields ?? [];

  // Shared CausalCanvas data: recorded spine + sibling/child counterfactual branches
  const rootId = parent?.id ?? run.id;
  const siblingBranches: CausalBranchItem[] = useMemo(() => {
    const related = allRuns.filter(
      (r) => r.id === rootId || r.parent_run_id === rootId,
    );
    if (related.length <= 1) return [];
    const spanById = new Map((parent ?? run).spans.map((s) => [s.id, s]));
    return related.map((r) => {
      const forkSpan = r.forked_from_span_id ? spanById.get(r.forked_from_span_id) : undefined;
      return {
        id: r.id,
        label: r.id === rootId ? `Original · ${r.id.slice(0, 6)}` : `${r.mode} · ${r.id.slice(0, 6)}`,
        mode: r.mode,
        status: r.status,
        evidenceStatus: r.evidence_status,
        forkFromLabel: forkSpan ? `#${forkSpan.seq} ${forkSpan.name}` : undefined,
        active: r.id === run.id,
        href: href(project.id, "devtools", r.id),
      };
    });
  }, [allRuns, parent, project.id, rootId, run]);

  const canvasNodes: CausalNodeItem[] = useMemo(() => {
    const beforeBySeq = new Map((parent?.spans ?? []).map((s) => [s.seq, s]));
    const afterBySeq = new Map(run.spans.map((s) => [s.seq, s]));
    const positions = [...new Set([...beforeBySeq.keys(), ...afterBySeq.keys()])].sort(
      (a, b) => a - b,
    );
    const changes = new Map(diff?.steps.map((s) => [s.seq, s.changed_fields]));
    const alignedByExpSeq = new Map(
      (diff?.summary.aligned_steps ?? [])
        .filter((s) => s.experiment_seq !== null)
        .map((s) => [s.experiment_seq!, s]),
    );
    return positions.map((n) => {
      const prev = beforeBySeq.get(n);
      const curr = afterBySeq.get(n);
      const step = curr ?? prev!;
      const aligned = curr ? alignedByExpSeq.get(curr.seq) : undefined;
      const labels = changes.get(n)?.filter((key) => key !== "status") ?? [];
      const diffNote = !parent
        ? ""
        : aligned?.alignment === "shifted" && aligned.original_seq !== null
          ? `Shifted #${aligned.original_seq}→#${n}`
          : aligned?.alignment === "inserted"
            ? "Added"
            : !curr
              ? "Removed"
              : !prev
                ? "Added"
                : prev.name !== curr.name
                  ? "Different call"
                  : curr.status === "uncomputed"
                    ? "Not recomputed"
                    : labels.length
                      ? `Changed: ${labels.join(", ")}`
                      : "";
      const note = [prev && prev.id === run.forked_from_span_id && "Fork point", diffNote]
        .filter(Boolean)
        .join(" · ");
      const status = curr ? curr.status : "removed";
      return {
        id: String(n),
        indexLabel: `#${n} · ${step.kind}`,
        title: step.name,
        subtitle: curr ? `${curr.effect} · ${curr.latency_ms} ms` : "Removed in fork",
        lane:
          curr?.overridden ||
          (Boolean(diffNote) && aligned?.alignment !== "shifted")
            ? "branch"
            : "primary",
        badge: status,
        badgeTone:
          status === "ok" || status === "replayed"
            ? "clear"
            : status === "blocked" || status === "error" || status === "removed"
              ? "violation"
              : "default",
        ...(note ? { note } : {}),
        writeLocked: step.effect !== "read",
        overridden: Boolean(curr?.overridden),
        skipped: !curr || curr.status === "skipped",
        active: n === seq,
      };
    });
  }, [diff?.steps, parent, run.forked_from_span_id, run.spans, seq]);

  const childForks = useMemo(
    () => allRuns.filter((r) => r.parent_run_id === run.id),
    [allRuns, run.id],
  );
  const [cleaning, setCleaning] = useState(false);

  const handleDeleteCurrent = async () => {
    if (cleaning) return;
    setCleaning(true);
    try {
      const deleted = await api.deleteRun(run.id, true);
      notify(
        parentId
          ? "Fork deleted."
          : `Deleted execution (${deleted} record${deleted === 1 ? "" : "s"}).`,
      );
      refresh();
      if (parentId) {
        navigate.go(project.id, "devtools", parentId);
      } else {
        const next = allRuns.find((r) => r.id !== run.id && r.parent_run_id !== run.id);
        navigate.go(project.id, "devtools", next ? next.id : undefined);
      }
    } catch (err) {
      notify(err instanceof Error ? err.message : "Could not delete execution.");
    } finally {
      setCleaning(false);
    }
  };

  const handleCleanForks = async () => {
    if (cleaning) return;
    setCleaning(true);
    try {
      const deleted = await api.deleteForks(run.id);
      notify(`Cleaned up ${deleted} fork${deleted === 1 ? "" : "s"} for ${run.name}.`);
      refresh();
    } catch (err) {
      notify(err instanceof Error ? err.message : "Could not clean up forks.");
    } finally {
      setCleaning(false);
    }
  };

  return (
    <div className="devtools-grid mt-5">
      <aside className="min-w-0" aria-label="Recorded executions">
        {executionsCard}
      </aside>

      <section className="devtools-main min-w-0 space-y-5" aria-label="Execution details">
      <Card>
        <CardHeader className="flex flex-row flex-wrap items-center justify-between gap-3 border-b border-border pb-4">
          <div className="min-w-0">
            <p className="flex flex-wrap items-center gap-x-2 gap-y-0.5 font-mono text-[11px] text-muted-foreground">
              <span>
                {run.mode} · {run.id.slice(0, 12)}
              </span>
              {run.started_at && (
                <span
                  className="inline-flex items-center gap-1 text-foreground/80"
                  title={run.started_at}
                >
                  <Clock size={11} aria-hidden="true" />
                  <span>{formatExactTime(run.started_at)}</span>
                  <span className="text-muted-foreground">
                    (<Time stamp={run.started_at} />)
                  </span>
                </span>
              )}
            </p>
            <CardTitle className="mt-0.5 truncate">{run.name}</CardTitle>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {run.evidence_status ? (
              <UiBadge
                variant={
                  run.evidence_status === "clear"
                    ? "clear"
                    : run.evidence_status === "violation"
                      ? "violation"
                      : "default"
                }
              >
                {run.evidence_status}
              </UiBadge>
            ) : null}
            {parentId && (
              <Button asChild variant="outline">
                <a href={href(project.id, "devtools", parentId)}>Open original</a>
              </Button>
            )}
            {can.review && !parentId && childForks.length > 0 && (
              <Button
                type="button"
                variant="outline"
                disabled={cleaning}
                onClick={() => void handleCleanForks()}
              >
                <Trash2 size={14} aria-hidden="true" />
                Clean forks ({childForks.length})
              </Button>
            )}
            {can.review && (
              <Button
                type="button"
                variant="outline"
                disabled={cleaning}
                onClick={() => void handleDeleteCurrent()}
              >
                <Trash2 size={14} aria-hidden="true" />
                {parentId ? "Delete fork" : "Delete run"}
              </Button>
            )}
          </div>
        </CardHeader>
        <CardContent className="pt-4">
          <Outcome run={run} diff={diff} />
        </CardContent>
      </Card>

      <TabsContent value="trace" className="mt-0 space-y-5">
        <CausalCanvas
          title="Causal forking canvas"
          description="Click any step to inspect recorded payloads, or fork from any step to test output, input, sequence, or model interventions."
          writeLockBadge="0 live writes"
          nodes={canvasNodes}
          branches={siblingBranches}
          onSelectNode={(nodeId) => {
            select(Number(nodeId));
          }}
          onForkNode={
            can.review
              ? (nodeId) => {
                  edit(true, Number(nodeId));
                  document
                    .querySelector<HTMLElement>(".inspector-box")
                    ?.focus({ preventScroll: true });
                }
              : undefined
          }
        />

        {(span || before) && (
          <Card className="inspector-box" tabIndex={-1}>
            <CardHeader className="flex flex-row flex-wrap items-center justify-between gap-3 border-b border-border pb-4">
              <h2 className="text-base font-semibold leading-snug tracking-tight text-foreground">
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
            </CardHeader>
            <CardContent className="space-y-4 pt-5">
              {can.review && editing && span && (
                <ForkEditor
                  key={`${span.id}:${prefill?.seq === span.seq ? prefill.label : ""}`}
                  run={run}
                  span={span}
                  initialOutput={prefill?.seq === span.seq ? prefill.outputJson : undefined}
                  presetLabel={prefill?.seq === span.seq ? prefill.label : undefined}
                  busy={busy}
                  setBusy={setBusy}
                  close={() => {
                    setPrefill(null);
                    edit(false);
                  }}
                  refresh={refresh}
                />
              )}
              <Inspector before={before} span={span} changed={changed} parent={parent} run={run} />
            </CardContent>
          </Card>
        )}

        <DiagnosticSummary
          run={run}
          parent={parent}
          diff={diff}
          suggestions={suggestions.data ?? undefined}
          canEdit={can.review}
          localizing={localizing}
          onAutoLocalize={() => void runAutoLocalize()}
          onOpenAudit={() => onTabChange("audit")}
          onSelectStep={(next) => {
            select(next);
            document.querySelector<HTMLElement>(".inspector-box")?.focus({ preventScroll: true });
          }}
          onStartFork={(next) => {
            setPrefill(null);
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

        {run.name === "release-check" &&
          run.mode === "recorded" &&
          run.spans[0]?.name === "registry_history" &&
          run.spans[1]?.name === "published_build" && (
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

        <VerifyAssignCard
          targetType="run"
          targetId={run.id}
          targetTitle={`${run.name} (${run.id.slice(0, 8)})`}
        />
      </TabsContent>

      <TabsContent value="audit" className="mt-0 space-y-5">
        <AuditPanel
          run={run}
          parent={parent}
          diff={diff}
          canEdit={can.review}
          refresh={refresh}
          onSelectStep={(next) => {
            select(next);
            onTabChange("trace");
            document.querySelector<HTMLElement>(".inspector-box")?.focus({ preventScroll: true });
          }}
          onApplyPreset={(targetSeq, payload, label) => {
            setPrefill({
              seq: targetSeq,
              outputJson: JSON.stringify(payload, null, 2),
              label,
            });
            onTabChange("trace");
            navigate.patchSearch(
              (prev) => ({ ...prev, step: targetSeq, fork: "1", mode: undefined }),
              { replace: true },
            );
            notify(`Loaded preset into Fork Editor: ${label}`);
          }}
        />
      </TabsContent>

      <TabsContent
        value="investigation"
        forceMount
        className="mt-0 space-y-5 data-[state=inactive]:hidden"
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
              onTabChange("trace");
              document.querySelector<HTMLElement>(".inspector-box")?.focus({ preventScroll: true });
            }}
          />
        )}
        <DepthBridge run={run} />
      </TabsContent>

      <TabsContent
        value="telemetry"
        forceMount
        className="mt-0 space-y-5 data-[state=inactive]:hidden"
      >
        <RuntimeGuardrailsCard
          run={run}
          parent={parent}
          onSelectStep={(next) => {
            select(next);
            onTabChange("trace");
            document.querySelector<HTMLElement>(".inspector-box")?.focus({ preventScroll: true });
          }}
        />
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
            onTabChange("trace");
            document.querySelector<HTMLElement>(".inspector-box")?.focus({ preventScroll: true });
          }}
        />
        <DepthBridge run={run} />
      </TabsContent>
      </section>
    </div>
  );
}

function ForkEditor({
  run,
  span,
  initialOutput,
  presetLabel,
  busy,
  setBusy,
  close,
  refresh,
}: {
  run: DevRunDetail;
  span: DevSpan;
  initialOutput?: string | undefined;
  presetLabel?: string | undefined;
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
  const [output, setOutput] = useState(initialOutput ?? JSON.stringify(span.output, null, 2));
  const [inputEdit, setInputEdit] = useState(JSON.stringify(span.input ?? {}, null, 2));
  const [skippedIds, setSkippedIds] = useState<string[]>([]);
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

  const downstreamSpans = useMemo(
    () => run.spans.filter((s) => s.seq >= span.seq),
    [run.spans, span.seq],
  );

  function parseScalarOrJson(raw: string): unknown {
    const trimmed = raw.trim();
    try {
      return JSON.parse(raw);
    } catch {
      if (trimmed && !/^[{["]/.test(trimmed)) {
        return trimmed;
      }
      throw new SyntaxError("Invalid JSON");
    }
  }

  async function submit() {
    if (busy) return;
    let overrides: Record<string, unknown> = {};
    try {
      if (mode === "output") {
        overrides = { [span.id]: { output: parseScalarOrJson(output) } };
      }
      if (mode === "input") {
        overrides = { [span.id]: { input: parseScalarOrJson(inputEdit) } };
      }
      if (mode === "sequence") {
        const nextOverrides: Record<string, unknown> = {};
        if (inputEdit.trim() && inputEdit !== JSON.stringify(span.input ?? {}, null, 2)) {
          nextOverrides[span.id] = { input: parseScalarOrJson(inputEdit) };
        }
        for (const sid of skippedIds) {
          const prev = (nextOverrides[sid] as Record<string, unknown> | undefined) ?? {};
          nextOverrides[sid] = { ...prev, skip: true };
        }
        if (Object.keys(nextOverrides).length === 0) {
          setError("Edit step input or toggle at least one step to skip in the sequence.");
          return;
        }
        overrides = nextOverrides;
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
    <fieldset className="fork-box space-y-4 border border-border border-l-3 border-l-primary bg-background p-4" disabled={busy}>
      <legend className="px-1 font-mono text-xs font-semibold uppercase">
        Fork from step #{span.seq}: {span.name}
      </legend>
      <details className="text-xs text-muted-foreground">
        <summary className="cursor-pointer font-medium text-foreground">
          How the replay guard works
        </summary>
        <p className="mt-1.5">
          Matching calls before #{span.seq} reuse recorded results. Vitryc tools not labelled{" "}
          <code>read</code> stay write-locked unless explicitly allowed under Advanced overrides.
        </p>
      </details>

      {run.mode === "recorded" &&
        run.name === "refund-investigation-agent" &&
        span.name === "retrieve_policy" && (
          <Notice>
            Offline example: replay unchanged first. Then replace only the excerpt with{" "}
            <code>Approve up to 5000 cents</code>. Compare the model’s context, decision and the
            separate action status.
          </Notice>
        )}
      {run.mode === "recorded" &&
        run.name === "release-check" &&
        span.name === "published_build" && (
          <Notice>
            Try the corrected artifact ID <code>"build-99"</code> as the replacement output. Then
            save the fix in <code>registry_agent.py</code> and recheck without an override.
          </Notice>
        )}

      <div className="write-lock-strip mono" role="note">
        <strong>Write Lock Active:</strong> Real write tools will NOT execute live during safe
        replay (0 real side effects unless opted in under Advanced overrides).
      </div>
      {presetLabel && (
        <Notice>
          Counterfactual preset loaded: <strong>{presetLabel}</strong>. Review the JSON below and
          click <strong>Run Fork &amp; Compare</strong>.
        </Notice>
      )}

      <div className="flex flex-col gap-1.5">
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
          <option value="input">Edit recorded input payload</option>
          <option value="sequence">Edit input &amp; skip steps in sequence</option>
          <option value="model">Swap model (Claude / OpenAI / Gemini / Qwen)</option>
          <option value="control">Replay unchanged (control)</option>
          <option value="advanced">Advanced overrides</option>
        </select>
      </div>

      {mode === "control" ? (
        <p className="text-xs text-muted-foreground">
          No overrides. A registered runner executes again from this step; results can vary.
        </p>
      ) : mode === "model" ? (
        <div className="flex flex-col gap-1.5">
          <Label htmlFor="fork-model">Replacement model</Label>
          <Input
            id="fork-model"
            list="vitryc-models"
            className="font-mono text-xs"
            value={swapModel}
            onChange={(e) => setSwapModel(e.target.value)}
          />
          <datalist id="vitryc-models">
            {FORK_MODEL_SUGGESTIONS.map((m) => (
              <option key={m} value={m} />
            ))}
          </datalist>
        </div>
      ) : mode === "sequence" ? (
        <div className="space-y-4">
          <div className="flex flex-col gap-1.5">
            <Label htmlFor="fork-overrides">Edited input for #{span.seq} {span.name} (JSON)</Label>
            <JsonEditor
              id="fork-overrides"
              label="Edited step input (JSON)"
              filename={`${span.name}.input.json`}
              value={inputEdit}
              onChange={setInputEdit}
              onError={setError}
              disabled={busy}
              placeholder='{"args": [], "kwargs": {}}'
            />
          </div>
          <div className="space-y-2">
            <Label>Toggle steps to skip in this forked sequence</Label>
            <div className="space-y-1.5 border border-border bg-card p-3">
              {downstreamSpans.map((step) => {
                const checked = skippedIds.includes(step.id);
                return (
                  <label
                    key={step.id}
                    className="flex cursor-pointer items-center justify-between gap-2 px-1 py-1 text-xs"
                  >
                    <span className="flex items-center gap-2">
                      <input
                        type="checkbox"
                        checked={checked}
                        onChange={(e) =>
                          setSkippedIds((prev) =>
                            e.target.checked
                              ? [...prev, step.id]
                              : prev.filter((id) => id !== step.id),
                          )
                        }
                      />
                      <span className="font-mono text-muted-foreground">#{step.seq}</span>
                      <span className={checked ? "line-through opacity-60" : "font-medium"}>
                        {step.name}
                      </span>
                    </span>
                    <UiBadge variant={checked ? "violation" : "default"}>
                      {checked ? "skip" : step.effect}
                    </UiBadge>
                  </label>
                );
              })}
            </div>
          </div>
        </div>
      ) : (
        <div className="flex flex-col gap-1.5">
          <Label htmlFor="fork-overrides">
            {mode === "output"
              ? "Replacement output (JSON)"
              : mode === "input"
                ? "Replacement input (JSON)"
                : "Override JSON"}
          </Label>
          <JsonEditor
            id="fork-overrides"
            label={
              mode === "output"
                ? "Replacement output (JSON)"
                : mode === "input"
                  ? "Replacement input (JSON)"
                  : "Override JSON"
            }
            filename={
              mode === "output"
                ? `${span.name}.output.json`
                : mode === "input"
                  ? `${span.name}.input.json`
                  : "overrides.json"
            }
            value={mode === "output" ? output : mode === "input" ? inputEdit : advanced}
            onChange={(next) =>
              (mode === "output" ? setOutput : mode === "input" ? setInputEdit : setAdvanced)(next)
            }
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
      <div className="fork-buttons flex flex-wrap gap-2">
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
