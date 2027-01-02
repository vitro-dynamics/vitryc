import { useState } from "react";
import { PageHeader, PageShell } from "@/components/page-shell";
import { Button } from "@/components/ui/button";
import { CaseRows } from "./cases";
import { OverviewVerdictChart } from "./charts";
import {
  day,
  download,
  everything,
  needsAttention,
  plural,
  type Filter,
} from "../shared/format";
import { filterToSearch, href } from "../workspace/hooks";
import type { Activity, Item, Status } from "../client/types";
import { Empty, Icon, Load, Time } from "../shared/ui";
import { useWorkspace } from "../workspace/context";

export function ExportReport() {
  const { api, project, notify } = useWorkspace();
  const [busy, setBusy] = useState(false);
  const run = async () => {
    setBusy(true);
    try {
      const report = await api.report();
      const name = project.name.toLowerCase().replace(/[^a-z0-9]+/g, "-");
      const date = new Date().toISOString().slice(0, 10);
      download(`vitryc-report-${name}-${date}.json`, report);
      notify("Report ready. It has aggregate counts only, no notes.");
    } catch (cause) {
      notify(
        `Report not exported. ${cause instanceof Error ? cause.message : ""}`,
      );
    } finally {
      setBusy(false);
    }
  };
  return (
    <Button type="button" variant="outline" disabled={busy} onClick={() => void run()}>
      <Icon name="export" />
      {busy ? "Preparing…" : "Export report"}
    </Button>
  );
}

function Split({
  title,
  help,
  items,
  parts,
  kind,
}: {
  title: string;
  help: string;
  items: Item[];
  parts: [Status, string][];
  kind: Item["kind"];
}) {
  const { project } = useWorkspace();
  const mine = items.filter((item) => item.kind === kind);
  const counts = parts.map(
    ([status, label]) =>
      [status, label, mine.filter((i) => i.status === status).length] as const,
  );
  return (
    <section className="panel split">
      <header>
        <h2>{title}</h2>
        <span className="mono">{mine.length}</span>
      </header>
      <div className="bar" aria-hidden="true">
        {counts.map(
          ([status, , n]) =>
            n > 0 && (
              <i key={status} className={status} style={{ flexGrow: n }} />
            ),
        )}
      </div>
      <ul>
        {counts.map(([status, label, n]) => (
          <li key={status}>
            <a
              href={href(
                project.id,
                "cases",
                "",
                filterToSearch({ ...everything, kind, status }),
              )}
            >
              <i className={`dot ${status}`} aria-hidden="true" />
              {label}
              <b>{n}</b>
            </a>
          </li>
        ))}
      </ul>
      <p className="minor">{help}</p>
    </section>
  );
}

function FirstCase() {
  const { api, can, localFirst, project, notify, sync } = useWorkspace();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const add = async () => {
    setBusy(true);
    setError("");
    try {
      const { id } = await api.playback(JSON.stringify(await api.template()));
      notify("Example case added.");
      sync();
      window.location.hash = href(project.id, "case", id);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Import failed.");
      setBusy(false);
    }
  };
  if (!can.playback)
    return (
      <Empty title="No cases yet">
        A project owner can import a policy playback, or connect an app to send
        captured runs. New cases appear here on their own.
      </Empty>
    );
  return (
    <Empty
      title={localFirst ? "Start with one decision" : "Connect live CI or SDK telemetry"}
      icon="import"
      action={
        <>
          <div className="flex flex-wrap justify-center gap-2">
            {localFirst && (
              <Button
                type="button"
                variant="default"
                disabled={busy}
                onClick={() => void add()}
              >
                {busy ? "Adding…" : "Add the example case"}
              </Button>
            )}
            <Button asChild variant={localFirst ? "outline" : "default"}>
              <a href={href(project.id, "connect")}>Connect an app</a>
            </Button>
            <Button asChild variant="outline">
              <a href={href(project.id, "import")}>Import your own</a>
            </Button>
          </div>
          {error && (
            <p className="problem" role="alert">
              {error}
            </p>
          )}
        </>
      }
    >
      {localFirst
        ? "The example is a synthetic playback checked against a built-in policy. It stays in this project after you add it."
        : "Install the vitryc[bot] GitHub App, guard your agent with vitryc.guard(), or import a recorded trace to start triaging real policy findings."}
    </Empty>
  );
}

/** The seeded synthetic case. Imports can't use the "demo" source, so user cases never match. */
const isExample = (item: Item) =>
  item.kind === "playback" &&
  item.source === "demo" &&
  item.run === "dispute-S17" &&
  item.title === "Processor correction";

function Guide({ item }: { item: Item }) {
  const { project } = useWorkspace();
  return (
    <section className="panel guide-case" aria-labelledby="guide-title">
      <div>
        <p className="label">Synthetic example</p>
        <h2 id="guide-title">New here? Start with {item.title}</h2>
        <p>
          A payment record was corrected after the action. Compare what was
          known before and after.
        </p>
      </div>
      <Button asChild variant="outline">
        <a href={href(project.id, "case", item.id)}>
          Open the example
          <Icon name="next" />
        </a>
      </Button>
    </section>
  );
}

export function OverviewView() {
  const { overview, activity, project, can } = useWorkspace();
  return (
    <PageShell>
      <PageHeader
        eyebrow={project.organization}
        title={project.name}
        description="Workspace verdict summary, synced CI checks, and recent decisions."
        actions={
          <>
            <ExportReport />
            <Button asChild variant="outline">
              <a href={href(project.id, "devtools")}>
                <Icon name="devtools" />
                DevTools
              </a>
            </Button>
            {can.playback && (
              <Button asChild variant="default">
                <a href={href(project.id, "import")}>
                  <Icon name="import" />
                  Import
                </a>
              </Button>
            )}
          </>
        }
      />
      <Load from={overview} what="the overview">
        {({ items }) => {
          if (!items.length)
            return (
              <section className="panel">
                <FirstCase />
              </section>
            );
          const example = items.find(isExample);
          const attention = items.filter(needsAttention);
          const tiles: [string, number, string, Partial<Filter>][] = [
            [
              "Needs attention",
              attention.length,
              "Unresolved findings, run errors and escalations",
              { status: "attention" },
            ],
            [
              "Escalated",
              items.filter((i) => i.disposition === "escalate").length,
              "Waiting for a second opinion",
              { disposition: "escalate" },
            ],
            [
              "Open",
              items.filter((i) => i.disposition === "open").length,
              "No final disposition yet",
              { disposition: "open" },
            ],
            [
              "Resolved",
              items.filter((i) => i.disposition === "resolved").length,
              "Closed by a reviewer",
              { disposition: "resolved" },
            ],
          ];
          return (
            <>
              {example && example.disposition !== "resolved" && (
                <Guide item={example} />
              )}
              <div className="tiles">
                {tiles.map(([label, value, help, preset], index) => (
                  <a
                    key={label}
                    className={index === 0 && value ? "tile hot" : "tile"}
                    href={href(
                      project.id,
                      "cases",
                      "",
                      filterToSearch({ ...everything, ...preset }),
                    )}
                  >
                    <span className="mono">{label}</span>
                    <strong>{value}</strong>
                    <span className="minor">{help}</span>
                  </a>
                ))}
              </div>
              <div className="columns">
                <div>
                  <section className="panel">
                    <header>
                      <h2>Needs attention</h2>
                      <a
                        className="more"
                        href={href(
                          project.id,
                          "cases",
                          "",
                          filterToSearch({ ...everything, status: "attention" }),
                        )}
                      >
                        {attention.length > 6
                          ? `View all ${attention.length}`
                          : "Open list"}
                        <Icon name="next" />
                      </a>
                    </header>
                    {attention.length ? (
                      <CaseRows items={attention.slice(0, 6)} />
                    ) : (
                      <Empty title="All caught up" icon="clear">
                        No unresolved findings, run errors or escalations.
                      </Empty>
                    )}
                  </section>
                  <OverviewVerdictChart items={items} />
                  <div className="halves">
                    <Split
                      title="Policy findings"
                      kind="playback"
                      items={items}
                      parts={[
                        ["violation", "Violation"],
                        ["unknown", "Unknown"],
                        ["clear", "Clear"],
                      ]}
                      help="Latest finding for each playback, checked against its policy."
                    />
                    <Split
                      title="Captured runs"
                      kind="capture"
                      items={items}
                      parts={[
                        ["error", "Run error"],
                        ["ok", "Run ok"],
                      ]}
                      help="Execution only. A run that finished is not cleared by policy."
                    />
                  </div>
                </div>
                <section className="panel">
                  <header>
                    <h2>Recent activity</h2>
                    <a className="more" href={href(project.id, "activity")}>
                      View all
                      <Icon name="next" />
                    </a>
                  </header>
                  <Load from={activity} what="activity">
                    {({ events }) => <Events events={events.slice(0, 8)} />}
                  </Load>
                </section>
              </div>
            </>
          );
        }}
      </Load>
    </PageShell>
  );
}

const Events = ({ events }: { events: Activity["events"] }) => {
  const { project } = useWorkspace();
  if (!events.length)
    return (
      <Empty title="No activity yet" icon="activity">
        Imports and review notes will appear here.
      </Empty>
    );
  return (
    <ol className="events">
      {events.map((event, index) => (
        <li key={`${event.revision}/${index}`}>
          <span className="avatar" aria-hidden="true">
            {event.actor.slice(0, 2)}
          </span>
          <div>
            <p>
              <b>{event.actor}</b> {event.action.replace(/[_.-]+/g, " ")}
            </p>
            <a href={href(project.id, "case", event.case_id)}>{event.title}</a>
          </div>
          <Time stamp={event.created} />
        </li>
      ))}
    </ol>
  );
};

export function ActivityView() {
  const { activity } = useWorkspace();
  return (
    <PageShell>
      <PageHeader
        eyebrow="Project history"
        title="Activity"
        description="Chronological log of imports, CI verifications, notes, and dispositions."
      />
      <Load from={activity} what="activity">
        {({ events }) => {
          const days = new Map<string, Activity["events"]>();
          for (const event of events) {
            const key = day(event.created);
            days.set(key, [...(days.get(key) ?? []), event]);
          }
          return (
            <>
              {!events.length && (
                <section className="panel">
                  <Events events={events} />
                </section>
              )}
              {[...days].map(([name, group]) => (
                <section className="panel" key={name}>
                  <header>
                    <h2>{name}</h2>
                    <span className="minor">
                      {plural(group.length, "event")}
                    </span>
                  </header>
                  <Events events={group} />
                </section>
              ))}
            </>
          );
        }}
      </Load>
    </PageShell>
  );
}
