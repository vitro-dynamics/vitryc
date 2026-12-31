import { useCallback, useSyncExternalStore } from "react";
import { PageHeader, PageShell } from "@/components/page-shell";
import { Button } from "@/components/ui/button";
import { VerifyAssignCard } from "@/components/verify-assign";
import { initial, type Draft } from "./drafts";
import {
  duration,
  kindLabel,
  needsAttention,
  plural,
  statusLabel,
  total,
} from "../shared/format";
import { href, useResource, useRoute, useStudioNavigate } from "../workspace/hooks";
import { EvidenceChain, SpanChain } from "./chain";
import { DiscreteClockChart } from "./charts";
import { Notes } from "./notes";
import { Timeline } from "./timeline";
import type { Capture, Detail, Evidence, Frame, Playback } from "../client/types";
import { Badge, Decision, Empty, Icon, Load, Pin, ShareLinkButton, Time } from "../shared/ui";
import { useWorkspace } from "../workspace/context";

export function CaseView({ id }: { id: string }) {
  const { api, project, revision, overview } = useWorkspace();
  const detail = useResource(`${project.id}/${id}`, revision, () =>
    api.detail(id),
  );
  const queue = (overview.data?.items ?? []).filter(needsAttention);
  const here = queue.findIndex((item) => item.id === id);
  const next = queue[here + 1] ?? (here > 0 ? queue[0] : undefined);
  return (
    <>
      <div className="crumbs">
        <a href={href(project.id, "cases")}>
          <Icon name="back" />
          Cases
        </a>
        {next && next.id !== id && (
          <a href={href(project.id, "case", next.id)}>
            Next needing attention
            <Icon name="next" />
          </a>
        )}
      </div>
      {detail.error?.status === 404 ? (
        <section className="panel">
          <Empty title="Case not found" icon="search">
            It may belong to another project, or your access may have changed.
          </Empty>
        </section>
      ) : (
        <Load from={detail} what="this case">
          {(data) => <CaseDetail detail={data} />}
        </Load>
      )}
    </>
  );
}

function CaseDetail({ detail }: { detail: Detail }) {
  const { drafts, project, notify } = useWorkspace();
  const route = useRoute();
  const navigate = useStudioNavigate();
  const { item, payload, pin } = detail;
  const key = `${project.id}/${item.id}`;
  const stored = useSyncExternalStore(
    drafts.subscribe,
    useCallback(() => drafts.get(key), [drafts, key]),
  );
  const baseDraft = stored ?? initial(detail);
  const draft: Draft =
    payload.format === "vitryc-playback-1" &&
    !stored &&
    (route.search.before !== undefined || route.search.after !== undefined)
      ? {
          ...baseDraft,
          before: route.search.before ?? baseDraft.before,
          after: route.search.after ?? baseDraft.after,
        }
      : baseDraft;
  return (
    <PageShell>
      <PageHeader
        eyebrow={kindLabel[item.kind]}
        title={item.title}
        description={
          <span className="inline-flex flex-wrap items-center gap-2">
            <Badge status={item.status} />
            <Decision value={item.disposition} />
            <span>{item.source}</span>
            <span>
              Added <Time stamp={item.created} />
            </span>
          </span>
        }
        actions={
          <>
            <Button asChild variant="outline">
              <a href={href(project.id, "devtools")}>
                <Icon name="devtools" />
                Open in DevTools
              </a>
            </Button>
            <ShareLinkButton
              onCopied={() =>
                notify("Shareable case link copied (cutoffs & view encoded in URL).")
              }
            />
          </>
        }
      />
      <div className="columns case">
        <div className="space-y-5">
          {payload.format === "vitryc-playback-1" ? (
            <PlaybackDetail
              key={item.id}
              view={payload}
              draft={draft}
              select={(before, after) => {
                drafts.edit(key, detail, { before, after });
                navigate.patchSearch(
                  (prev) => ({ ...prev, before, after }),
                  { replace: true },
                );
              }}
            />
          ) : (
            <CaptureDetail key={item.id} run={payload} />
          )}
          <VerifyAssignCard
            targetType="case"
            targetId={item.id}
            targetTitle={item.title}
          />
          <details className="panel fold">
            <summary>Source and pins</summary>
            <dl>
              <dt>Run</dt>
              <dd>{payload.run}</dd>
              <dt>Case pin (SHA-256)</dt>
              <dd>
                <Pin value={pin} label="case pin" />
              </dd>
              {payload.format === "vitryc-playback-1" && (
                <>
                  <dt>Contract</dt>
                  <dd>{payload.contract}</dd>
                  <dt>Contract pin</dt>
                  <dd>
                    <Pin value={payload.contractPin} label="contract pin" />
                  </dd>
                  <dt>Target record</dt>
                  <dd>{payload.target}</dd>
                </>
              )}
              <dt>Case ID</dt>
              <dd>
                <Pin value={item.id} label="case ID" />
              </dd>
            </dl>
            <p className="minor">
              A pin identifies this exact content. It does not prove who
              produced the original records or that they are complete.
            </p>
          </details>
        </div>
        <Notes id={key} detail={detail} draft={draft} />
      </div>
    </PageShell>
  );
}

function explain(frame: Frame) {
  const parts = [
    frame.failed.length && `Failed: ${frame.failed.join(", ")}.`,
    frame.next.length && `Still needed: ${frame.next.join("; ")}.`,
    frame.affected.length &&
      `Potentially affected: ${frame.affected.join(", ")}.`,
  ].filter(Boolean);
  return parts.join(" ") || "No outstanding policy checks at this cutoff.";
}

function PlaybackDetail({
  view,
  draft,
  select,
}: {
  view: Playback;
  draft: Draft;
  select: (before: number, after: number) => void;
}) {
  const { frames } = view;
  const find = (known: number | null) =>
    Math.max(
      0,
      frames.findIndex((frame) => frame.known === known),
    );
  const a = find(draft.before);
  const b = find(draft.after);
  const before = frames[a]!;
  const after = frames[b]!;
  const latest = frames.at(-1)!;
  const choose = (from: number, to: number) =>
    select(frames[Math.min(from, to)]!.known, frames[to]!.known);
  const locked = draft.phase !== "editing";
  return (
    <>
      <section className="panel">
        <header>
          <h2>Two clocks</h2>
          <div className="stepper">
            <button
              className="square"
              disabled={locked || b === 0}
              onClick={() => choose(Math.max(0, b - 2), b - 1)}
              aria-label="Previous cutoff"
            >
              <Icon name="back" />
            </button>
            <span className="mono" role="status">
              Known by T{after.known}
            </span>
            <button
              className="square"
              disabled={locked || b === frames.length - 1}
              onClick={() => choose(b, b + 1)}
              aria-label="Next cutoff"
            >
              <Icon name="next" />
            </button>
          </div>
        </header>
        <p className="lead">{view.description}</p>
        <div className={`finding ${after.status}`}>
          <p className="mono">
            {after === latest ? "Latest finding" : "Finding at this cutoff"} ·
            Known by T{after.known}
          </p>
          <strong>
            <Icon name={after.status} />
            {statusLabel[after.status]}
          </strong>
          <p>{explain(after)}</p>
          {after !== latest && (
            <p className="minor">
              Latest finding: {statusLabel[latest.status]}, known by T
              {latest.known}.
            </p>
          )}
        </div>
        <p className="minor inset">
          T numbers come from this trace’s own clock, so they may not be calendar
          times. The action is at T{view.at}. “Known by” counts only records
          available by that time, so later corrections don’t rewrite earlier
          findings.
        </p>
        <Timeline
          view={view}
          before={before.known}
          after={after.known}
          locked={locked}
          onPick={(known) => {
            const to = find(known);
            choose(to > a ? a : Math.max(0, to - 1), to);
          }}
        />
        <DiscreteClockChart
          view={view}
          before={before.known}
          after={after.known}
          locked={locked}
          onPick={(known) => {
            const to = find(known);
            choose(to > a ? a : Math.max(0, to - 1), to);
          }}
        />
        <div className="pair">
          {(
            [
              ["Earlier view", before, a],
              ["Later view", after, b],
            ] as const
          ).map(([label, frame, index], side) => (
            <div key={label} className={`state ${frame.status}`}>
              <label>
                {label}
                <select
                  value={index}
                  disabled={locked}
                  onChange={(event) => {
                    const pick = Number(event.target.value);
                    if (side === 0) choose(pick, Math.max(pick, b));
                    else choose(a, pick);
                  }}
                >
                  {frames.map((f, i) => (
                    <option key={f.known} value={i}>
                      Known by T{f.known} · {statusLabel[f.status]}
                    </option>
                  ))}
                </select>
              </label>
              <strong>{statusLabel[frame.status]}</strong>
              <span className="mono">Evidence {frame.state}</span>
            </div>
          ))}
        </div>
      </section>
      <EvidenceChain frames={frames} known={after.known} at={view.at} />
      <Diff before={before} after={after} />
      <Checks frame={after} />
    </>
  );
}

function Diff({ before, after }: { before: Frame; after: Frame }) {
  const route = useRoute();
  const navigate = useStudioNavigate();
  const changedOnly = route.search.changed === "1";
  const setChangedOnly = (next: boolean) =>
    navigate.patchSearch(
      (prev) => ({ ...prev, changed: next ? "1" : undefined }),
      { replace: true },
    );
  const older = new Map(before.events.map((e) => [e.id, e]));
  const newer = new Map(after.events.map((e) => [e.id, e]));
  const rows = [...new Set([...newer.keys(), ...older.keys()])].map((id) => {
    const old = older.get(id);
    const now = newer.get(id);
    const was = new Map(old?.facts.map((f) => [f.key, f.value]));
    const is = new Map(now?.facts.map((f) => [f.key, f.value]));
    const fields = [...new Set([...was.keys(), ...is.keys()])].map((key) => ({
      key,
      old: was.get(key),
      now: is.get(key),
      changed: was.get(key) !== is.get(key),
    }));
    const change = !old
      ? "New"
      : !now
        ? "Withdrawn"
        : old.seen !== now.seen || fields.some((f) => f.changed)
          ? "Revised"
          : "Unchanged";
    return { id, record: (now ?? old) as Evidence, fields, change };
  });
  const shown = changedOnly
    ? rows.filter((row) => row.change !== "Unchanged")
    : rows;
  const changes = rows.filter((row) => row.change !== "Unchanged").length;
  return (
    <section className="panel">
      <header>
        <h2>Evidence</h2>
        <button
          className="toggle"
          aria-pressed={changedOnly}
          onClick={() => setChangedOnly(!changedOnly)}
        >
          Changes only
        </button>
      </header>
      <p className="tally">
        <span>
          {before.known === after.known
            ? `At T${after.known}`
            : `${plural(changes, "record")} changed between T${before.known} and T${after.known}`}
        </span>
      </p>
      {shown.length ? (
        <table className="diff">
          <thead>
            <tr>
              <th scope="col">Field</th>
              <th scope="col">Known by T{before.known}</th>
              <th scope="col">Known by T{after.known}</th>
            </tr>
          </thead>
          {shown.map(({ id, record, fields, change }) => (
            <tbody key={id}>
              <tr className="record">
                <th scope="rowgroup" colSpan={3}>
                  <strong>{id}</strong>
                  <span>
                    {record.agent} · happened T{record.at}, recorded T
                    {record.seen}
                    {!record.required && " · context"}
                  </span>
                  <em className={change.toLowerCase()}>{change}</em>
                </th>
              </tr>
              {fields
                .filter((field) => !changedOnly || field.changed)
                .map((field) => (
                  <tr
                    key={field.key}
                    className={field.changed ? "changed" : ""}
                  >
                    <th scope="row">{field.key}</th>
                    <td>{field.old ?? <i aria-label="Not recorded">—</i>}</td>
                    <td>{field.now ?? <i aria-label="Not recorded">—</i>}</td>
                  </tr>
                ))}
            </tbody>
          ))}
        </table>
      ) : (
        <Empty title={changedOnly ? "No records changed" : "Nothing known yet"}>
          {changedOnly
            ? "The same evidence was available at both cutoffs."
            : "No records were visible by these cutoffs."}
        </Empty>
      )}
    </section>
  );
}

const Checks = ({ frame }: { frame: Frame }) => (
  <details className="panel fold">
    <summary>Rule checks at T{frame.known}</summary>
    <p className="minor">
      Every leaf check is listed, including inactive alternatives. The finding
      follows the full policy, so these are not votes.
    </p>
    {!frame.events.length && <p>No visible records.</p>}
    {frame.events.map((event) => (
      <div key={event.id} className="checks">
        <h3>
          {event.id}
          <Badge status={event.status} />
        </h3>
        <ul>
          {event.checks.map((check, index) => (
            <li key={index}>
              <span>
                {check.check}
                {check.missing.length > 0 && (
                  <small> Missing: {check.missing.join(", ")}</small>
                )}
              </span>
              <Badge status={check.status} />
            </li>
          ))}
        </ul>
      </div>
    ))}
  </details>
);

function CaptureDetail({ run }: { run: Capture }) {
  const route = useRoute();
  const navigate = useStudioNavigate();
  const sorted = route.search.sort === "slowest";
  const setSorted = (next: boolean) =>
    navigate.patchSearch(
      (prev) => ({ ...prev, sort: next ? "slowest" : undefined }),
      { replace: true },
    );
  const input = total(run.spans.map((s) => s.input_tokens));
  const output = total(run.spans.map((s) => s.output_tokens));
  const failed = run.spans.filter((s) => s.status === "error").length;
  const longest = Math.max(1, ...run.spans.map((s) => s.duration_ms));
  const spans = run.spans.map((span, index) => ({ span, index }));
  if (sorted) spans.sort((x, y) => y.span.duration_ms - x.span.duration_ms);
  const tokens = (value: ReturnType<typeof total>) =>
    value ? value.sum.toLocaleString("en-US") : "—";
  const partial = input?.partial || output?.partial;
  return (
    <>
      <div className="tiles small">
        <div className="tile">
          <span className="mono">Duration</span>
          <strong>{duration(run.duration_ms)}</strong>
        </div>
        <div className="tile">
          <span className="mono">Spans</span>
          <strong>{run.spans.length}</strong>
          <span className="minor">
            {failed ? `${failed} failed` : "None failed"}
          </span>
        </div>
        <div className="tile">
          <span className="mono">Input tokens</span>
          <strong>{tokens(input)}</strong>
          {input?.partial && <span className="minor">Reported spans only</span>}
        </div>
        <div className="tile">
          <span className="mono">Output tokens</span>
          <strong>{tokens(output)}</strong>
          {output?.partial && (
            <span className="minor">Reported spans only</span>
          )}
        </div>
      </div>
      <SpanChain run={run} />
      <section className="panel">
        <header>
          <h2>Capture timeline</h2>
          <button
            className="toggle"
            aria-pressed={sorted}
            onClick={() => setSorted(!sorted)}
          >
            Slowest first
          </button>
        </header>
        <p className="tally">
          <span>
            {sorted ? "Sorted by duration" : "In recorded order"}. Bars compare
            durations, not start times.
          </span>
        </p>
        <ol className="spans">
          {spans.map(({ span, index }) => (
            <li key={index} className={span.status}>
              <span className="mono">{String(index + 1).padStart(2, "0")}</span>
              <div>
                <b>{span.name}</b>
                <span className={`kind ${span.kind}`}>{span.kind}</span>
                {span.status === "error" && <Badge status="error" />}
              </div>
              <span className="mono">
                {span.input_tokens !== null || span.output_tokens !== null
                  ? `${span.input_tokens?.toLocaleString("en-US") ?? "—"} in / ${span.output_tokens?.toLocaleString("en-US") ?? "—"} out`
                  : ""}
              </span>
              <span className="mono">{duration(span.duration_ms)}</span>
              <i
                aria-hidden="true"
                style={{ width: `${(span.duration_ms / longest) * 100}%` }}
              />
            </li>
          ))}
        </ol>
        <p className="minor inset">
          {partial && "A dash means no token count was reported. "}
          This is run metadata sent by {run.source}. Prompts, outputs and error
          messages are not recorded, and success here is not policy clearance.
        </p>
      </section>
    </>
  );
}
