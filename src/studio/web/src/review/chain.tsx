import { useRef, useState, type KeyboardEvent, type ReactNode } from "react";
import type { Capture, Evidence, Frame, Status } from "../client/types";
import { clock, duration, statusLabel } from "../shared/format";
import { Badge, Empty, Icon } from "../shared/ui";

// Rows have a fixed height so dependency arcs can be drawn without measuring the page.
const ROW = 60;
const GUTTER = 34;

type Arc = { key: string; needs: boolean; context?: boolean };
type Node = {
  key: string;
  title: string;
  meta: string;
  tag?: string | undefined;
  past?: boolean;
  status: Status;
  label: string;
  arcs: Arc[];
  detail: (select: (key: string) => void) => ReactNode;
};

/** Nodes arrive newest first. The spine is order only; arcs are recorded dependencies. */
function Chain({
  nodes,
  intro,
  empty,
  children,
}: {
  nodes: Node[];
  intro: string;
  empty: string;
  children: ReactNode;
}) {
  const [picked, setPicked] = useState("");
  const list = useRef<HTMLOListElement>(null);
  // Until a node is picked, or once the cutoff hides it, follow the newest.
  const current = Math.max(
    0,
    nodes.findIndex((node) => node.key === picked),
  );
  const selected = nodes[current];
  const pick = (index: number) => {
    const node = nodes[index];
    if (!node) return;
    setPicked(node.key);
    list.current?.querySelectorAll("button")[index]?.focus();
  };
  const select = (key: string) =>
    pick(nodes.findIndex((node) => node.key === key));
  const move = (event: KeyboardEvent) => {
    const to = {
      ArrowUp: current - 1,
      ArrowDown: current + 1,
      Home: 0,
      End: nodes.length - 1,
    }[event.key];
    if (to === undefined || event.altKey || event.ctrlKey || event.metaKey)
      return;
    event.preventDefault();
    pick(to);
  };
  const y = (index: number) => index * ROW + ROW / 2;
  const arcs = (selected?.arcs ?? []).flatMap((arc) => {
    const to = nodes.findIndex((node) => node.key === arc.key);
    return to < 0 || to === current ? [] : [{ ...arc, to }];
  });
  return (
    <section className="panel" aria-labelledby="chain-title">
      <header>
        <h2 id="chain-title">Action chain</h2>
        <span className="mono">Newest at top</span>
      </header>
      <p className="tally">
        <span>{intro}</span>
      </p>
      {selected ? (
        <div className="chain">
          <div className="chain-list">
            <ol
              ref={list}
              onKeyDown={move}
              aria-label="Action chain, newest first"
            >
              {nodes.map((node, index) => (
                <li
                  key={node.key}
                  className={arcs.some((a) => a.to === index) ? "related" : ""}
                >
                  <button
                    className={node.past ? "past" : ""}
                    tabIndex={index === current ? 0 : -1}
                    aria-pressed={index === current}
                    aria-controls="chain-detail"
                    onClick={() => pick(index)}
                  >
                    <i className={`node ${node.status}`}>
                      <Icon name={node.status} />
                    </i>
                    <span className="sr">{node.label}: </span>
                    <span className="chain-name">
                      <b title={node.title}>{node.title}</b>
                      <small>{node.meta}</small>
                    </span>
                    {node.tag && <span className="mono">{node.tag}</span>}
                  </button>
                </li>
              ))}
              {arcs.length > 0 && (
                <svg
                  aria-hidden="true"
                  width={GUTTER}
                  height={nodes.length * ROW}
                >
                  {arcs.map(({ key, to, needs, context }) => {
                    const reach = 16 + 8 * Math.abs(to - current);
                    const bend = GUTTER - Math.min(40, reach);
                    return (
                      <g key={`${key}/${needs}/${context}`}>
                        <path
                          className={context ? "context" : ""}
                          d={`M${GUTTER} ${y(current)}C${bend} ${y(current)} ${bend} ${y(to)} ${GUTTER} ${y(to)}`}
                        />
                        <circle
                          cx={GUTTER - 3}
                          cy={y(needs ? to : current)}
                          r="3"
                        />
                      </g>
                    );
                  })}
                </svg>
              )}
            </ol>
            <p className="mono">Oldest</p>
          </div>
          <div
            className="chain-detail"
            id="chain-detail"
            role="region"
            aria-label="Selected node"
          >
            <div className="between">
              <h3>{selected.title}</h3>
              <span className={`badge ${selected.status}`}>
                <Icon name={selected.status} />
                {selected.label}
              </span>
            </div>
            {selected.detail(select)}
          </div>
        </div>
      ) : (
        <Empty title="Nothing known yet">{empty}</Empty>
      )}
      <p className="minor inset">{children}</p>
    </section>
  );
}

/** Every revision visible by the cutoff. Later frames are never read, so nothing leaks back. */
export function EvidenceChain({
  frames,
  known,
  at,
}: {
  frames: Frame[];
  known: number;
  at: number;
}) {
  const key = (e: Evidence) => `${e.id}/${e.at}/${e.seen}`;
  const seen = new Map<string, Evidence>();
  for (const frame of frames)
    if (frame.known <= known)
      for (const event of frame.events) seen.set(key(event), event);
  const events = [...seen.values()].sort(
    (x, y) => y.seen - x.seen || y.at - x.at || (x.id < y.id ? 1 : -1),
  );
  const revisions = new Map<string, Evidence[]>();
  for (const event of events)
    revisions.set(event.id, [...(revisions.get(event.id) ?? []), event]);
  const latest = [...revisions.values()].map((all) => all[0]!);

  const nodes = events.map((event): Node => {
    const all = revisions.get(event.id)!;
    const index = all.indexOf(event);
    const older = all[index + 1];
    const was = new Map(older?.facts.map((f) => [f.key, f.value]));
    const is = new Set(event.facts.map((f) => f.key));
    const dropped = older?.facts.filter((f) => !is.has(f.key)) ?? [];
    const open = event.checks.filter((check) => check.status !== "clear");
    const neededBy = latest.filter((e) => e.requires?.includes(event.id));
    const newest = (id: string) => revisions.get(id)?.[0];
    const arc =
      (needs: boolean, context = false) =>
      (e?: Evidence) =>
        e ? [{ key: key(e), needs, context }] : [];
    return {
      key: key(event),
      title: event.id,
      meta: `${event.agent} · known ${clock(event.seen)}`,
      tag: index > 0 ? "Superseded" : older ? "Revised" : undefined,
      past: index > 0,
      status: event.status,
      label: statusLabel[event.status],
      arcs: [
        ...(event.requires ?? []).map(newest).flatMap(arc(true)),
        ...neededBy.flatMap(arc(false)),
        ...(event.links ?? []).map(newest).flatMap(arc(true, true)),
      ],
      detail: (select) => {
        const refs = (ids: string[]) =>
          ids.map((id) => {
            const target = newest(id);
            return target ? (
              <button
                key={id}
                className="more"
                onClick={() => select(key(target))}
              >
                {id}
              </button>
            ) : (
              <span key={id}>
                {id} <small>(not known by {clock(known)})</small>
              </span>
            );
          });
        return (
          <>
            <dl>
              <dt>Source</dt>
              <dd>{event.agent}</dd>
              <dt>Happened</dt>
              <dd>{clock(event.at)}</dd>
              <dt>Became known</dt>
              <dd>
                {clock(event.seen)}
                {event.seen > at && `, after the action at ${clock(at)}`}
              </dd>
              {all.length > 1 && (
                <>
                  <dt>Revision</dt>
                  <dd>
                    {all.length - index} of {all.length} shown
                    {index > 0 && ", since superseded"}
                  </dd>
                </>
              )}
              <dt>Role</dt>
              <dd>{event.required ? "Required by the policy" : "Context"}</dd>
              <dt>Needs</dt>
              <dd className="refs">
                {!event.requires
                  ? "Not included in this case"
                  : event.requires.length
                    ? refs(event.requires)
                    : "None recorded"}
              </dd>
              {neededBy.length > 0 && (
                <>
                  <dt>Needed by</dt>
                  <dd className="refs">{refs(neededBy.map((e) => e.id))}</dd>
                </>
              )}
              {!!event.links?.length && (
                <>
                  <dt>Context links</dt>
                  <dd className="refs">{refs(event.links)}</dd>
                </>
              )}
            </dl>
            <h4>Recorded facts</h4>
            <dl className="values">
              {event.facts.map(({ key: name, value }) => (
                <div key={name}>
                  <dt>{name}</dt>
                  <dd>
                    {value}
                    {older && was.get(name) !== value && (
                      <em>
                        {was.has(name) ? `was ${was.get(name)}` : "added"}
                      </em>
                    )}
                  </dd>
                </div>
              ))}
              {dropped.map(({ key: name, value }) => (
                <div key={name}>
                  <dt>{name}</dt>
                  <dd>
                    — <em>was {value}</em>
                  </dd>
                </div>
              ))}
            </dl>
            {!event.facts.length && !dropped.length && (
              <p className="minor">None recorded.</p>
            )}
            {open.length > 0 && (
              <>
                <h4>Checks not clear</h4>
                <ul>
                  {open.map((check, i) => (
                    <li key={i} className="between">
                      <span>{check.check}</span>
                      <Badge status={check.status} />
                    </li>
                  ))}
                </ul>
              </>
            )}
          </>
        );
      },
    };
  });
  return (
    <Chain
      nodes={nodes}
      intro={`Records known by ${clock(known)}, placed by when they became known. Select a node to inspect it.`}
      empty="No records were visible by this cutoff."
    >
      The straight line is time order, not cause. Curves are recorded
      dependencies of the selected node, with a dot at the record being relied
      on (dashed for context links). They name a record, so they point to its
      latest revision shown. Corrections replaced before the action may not be
      in this case.
    </Chain>
  );
}

export function SpanChain({ run }: { run: Capture }) {
  const nodes = run.spans
    .map((span, index): Node => {
      const tokens = (value: number | null) =>
        value?.toLocaleString("en-US") ?? "Not reported";
      return {
        key: String(index),
        title: span.name,
        meta: `${span.kind} · ${duration(span.duration_ms)}`,
        tag: String(index + 1).padStart(2, "0"),
        status: span.status,
        label: span.status === "ok" ? "Ok" : "Failed",
        arcs: [],
        detail: () => (
          <dl>
            <dt>Position</dt>
            <dd>
              {index + 1} of {run.spans.length} in recorded order
            </dd>
            <dt>Kind</dt>
            <dd>{span.kind}</dd>
            <dt>Duration</dt>
            <dd>{duration(span.duration_ms)}</dd>
            <dt>Input tokens</dt>
            <dd>{tokens(span.input_tokens)}</dd>
            <dt>Output tokens</dt>
            <dd>{tokens(span.output_tokens)}</dd>
            <dt>Dependencies</dt>
            <dd>Not captured</dd>
          </dl>
        ),
      };
    })
    .reverse();
  return (
    <Chain
      nodes={nodes}
      intro="Read upward from the first recorded span. Select a node to inspect it."
      empty="This run has no spans."
    >
      The line is recorded order, not dependency: spans can overlap or contain
      one another, and this format has no start times or parent links. Only run
      metadata is shown, not the agent’s reasoning.
    </Chain>
  );
}
