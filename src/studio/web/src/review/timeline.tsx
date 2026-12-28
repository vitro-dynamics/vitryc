import { useState, type CSSProperties } from "react";
import { clock, statusLabel } from "../shared/format";
import type { Playback } from "../client/types";
import { Icon } from "../shared/ui";

type Version = { at: number; seen: number };
const LANES = 12;

/** One lane per record: hollow marks when it happened, solid marks when it became known. */
export function Timeline({
  view,
  before,
  after,
  locked,
  onPick,
}: {
  view: Playback;
  before: number;
  after: number;
  locked: boolean;
  onPick: (known: number) => void;
}) {
  const [all, setAll] = useState(false);
  const lanes = new Map<string, { agent: string; versions: Version[] }>();
  const times = new Set([view.at]);
  for (const frame of view.frames) {
    times.add(frame.known);
    for (const { id, agent, at, seen } of frame.events) {
      const lane = lanes.get(id) ?? { agent, versions: [] };
      if (!lane.versions.some((v) => v.seen === seen && v.at === at))
        lane.versions.push({ at, seen });
      lanes.set(id, lane);
      times.add(at).add(seen);
    }
  }
  const axis = [...times].sort((x, y) => x - y);
  const column = new Map(axis.map((time, index) => [time, index + 2]));
  const col = (time: number) => column.get(time)!;
  // Every lane needs the same explicit width, or its columns would drift from the axis.
  // A date wraps onto two lines; its longer half is "HH:MM:SS UTC".
  const last = clock(axis.at(-1)!);
  const step = Math.max(
    56,
    (last.startsWith("T") ? last.length : 12) * 7 + 18,
  );
  const grid: CSSProperties = {
    gridTemplateColumns: `var(--gutter) repeat(${axis.length}, minmax(${step}px, 1fr))`,
    minWidth: `calc(var(--gutter) + ${axis.length * step}px)`,
  };
  const guides = [...new Set([before, after])].map((known) => (
    <i
      key={known}
      className={known === after ? "guide now" : "guide"}
      style={{ gridColumn: col(known) }}
    />
  ));
  const shown = [...lanes].slice(0, all ? undefined : LANES);
  return (
    <div className="timeline">
      <div className="scroller" tabIndex={0} role="group" aria-label="Timeline">
        <div className="lane axis" style={grid}>
          <span>Time</span>
          {axis.map((time) => (
            <span key={time} className={time === view.at ? "action" : ""}>
              {clock(time)}
              {time === view.at && <small>Action</small>}
            </span>
          ))}
        </div>
        {shown.map(([id, { agent, versions }]) => (
          <div className="lane" key={id} style={grid}>
            <span className="what">
              <b title={id}>{id}</b>
              <small title={agent}>{agent}</small>
            </span>
            {guides}
            {versions.map(({ at, seen }) => {
              const state =
                seen > after ? " later" : seen > before ? " fresh" : "";
              const span = col(seen) - col(at) + 1;
              return (
                <span key={`${at}/${seen}`} className="version">
                  {span > 1 && (
                    <i
                      className={`link${state}`}
                      style={{
                        gridColumn: `${col(at)} / ${col(seen) + 1}`,
                        marginInline: `${50 / span}%`,
                      }}
                    />
                  )}
                  <i
                    className={`event hollow${state}`}
                    style={{ gridColumn: col(at) }}
                  />
                  <i
                    className={`event${state}`}
                    style={{ gridColumn: col(seen) }}
                  />
                  <span className="sr">
                    Happened {clock(at)}, known {clock(seen)}
                    {seen > after && ", after this cutoff"}.
                  </span>
                </span>
              );
            })}
          </div>
        ))}
        <div className="lane cutoffs" style={grid}>
          <span className="what">
            <b>Finding</b>
            <small>Pick a cutoff</small>
          </span>
          {view.frames.map((frame) => (
            <button
              key={frame.known}
              className={frame.status}
              style={{ gridColumn: col(frame.known) }}
              disabled={locked}
              aria-pressed={frame.known === after}
              aria-label={`Known by ${clock(frame.known)}: ${statusLabel[frame.status]}`}
              title={statusLabel[frame.status]}
              onClick={() => onPick(frame.known)}
            >
              <Icon name={frame.status} />
            </button>
          ))}
        </div>
      </div>
      <p className="legend">
        <span>
          <i className="event hollow" /> Happened
        </span>
        <span>
          <i className="event" /> Became known
        </span>
        <span>
          <i className="event later" /> After this cutoff
        </span>
        <span>Evenly spaced, not to scale</span>
        {lanes.size > LANES && (
          <button className="more" onClick={() => setAll(!all)}>
            {all ? "Show fewer records" : `Show all ${lanes.size} records`}
          </button>
        )}
      </p>
    </div>
  );
}
