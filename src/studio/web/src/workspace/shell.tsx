import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { tour, type Api } from "../client/api";
import { ActivityView, OverviewView } from "../review/overview";
import { CasesView, Search } from "../review/cases";
import { CaseView } from "../review/case";
import { DevToolsView } from "../devtools/devtools";
import { ConnectView } from "../connect/connect";
import { SidebarUpgradeCard } from "../connect/billing_panel";
import { DatabaseView } from "../connect/database";
import type { Drafts } from "../review/drafts";
import { needsAttention, type Filter } from "../shared/format";
import {
  filterToSearch,
  href,
  searchToFilter,
  useResource,
  useRoute,
  useStudioNavigate,
  type View,
} from "./hooks";
import { ImportView } from "../connect/intake";
import { showTools, OfflineTools } from "../connect/tools";
import { access, type Me, type Project } from "../client/types";
import { Empty, Icon, type IconName } from "../shared/ui";
import { RailBrand, Topbar } from "../shared/chrome";
import { WorkspaceProvider, type Workspace } from "./context";

import { useRevision } from "./revision";

export function Shell({
  api: root,
  me,
  project,
  drafts,
  account,
  notify,
  onRefused,
}: {
  api: Api;
  me: Me;
  project: Project;
  drafts: Drafts;
  account: ReactNode;
  notify: (message: string) => void;
  onRefused: () => void;
}) {
  const route = useRoute();
  const navigate = useStudioNavigate();
  const can = access(project.role);
  const api = useMemo(() => root.project(project.id), [root, project.id]);
  const { revision, link, sync } = useRevision(api, can.read, onRefused);
  const filter = useMemo<Filter>(
    () => searchToFilter(route.search),
    [route.search],
  );
  const setFilter = (next: Filter) => {
    const search = filterToSearch(next);
    if (route.view === "cases" && route.project === project.id) {
      navigate.patchSearch(
        (prev) => ({
          ...prev,
          kind: search.kind,
          status: search.status,
          disposition: search.disposition,
          q: search.q,
        }),
        { replace: true },
      );
    } else {
      navigate.go(project.id, "cases", "", search);
    }
  };
  const [menu, setMenu] = useState(false);
  const main = useRef<HTMLElement>(null);
  const overview = useResource(project.id, revision, api.overview);
  const activity = useResource(project.id, revision, api.activity);
  const items = overview.data?.items ?? [];
  const attention = items.filter(needsAttention);

  const allowed: Record<View, boolean> = {
    overview: can.read,
    devtools: can.read && !tour,
    cases: can.read,
    case: can.read && route.id !== "",
    activity: can.read,
    import: can.capture,
    database: can.read && !tour,
    connect: true,
  };
  const view: View =
    route.project === project.id && allowed[route.view]
      ? route.view
      : allowed.devtools && me.experiment?.project === project.id
        ? "devtools"
        : can.read ? "overview" : "import";
  const title = {
    overview: "Overview",
    devtools: "DevTools",
    cases: "Cases",
    case: items.find((item) => item.id === route.id)?.title ?? "Case",
    activity: "Activity",
    import: "Import",
    database: "Database",
    connect: "Connect",
  }[view];
  useEffect(() => {
    document.title = `${title} · ${project.name} · Vitryc Studio`;
  }, [title, project.name]);
  const place = `${view}/${route.id}`;
  const lastPlace = useRef(place);
  useEffect(() => {
    if (lastPlace.current === place) return;
    lastPlace.current = place;
    setMenu(false);
    window.scrollTo(0, 0);
    main.current?.focus({ preventScroll: true });
  }, [place]);
  useEffect(() => {
    if (!menu) return;
    const close = (event: KeyboardEvent) =>
      event.key === "Escape" && setMenu(false);
    window.addEventListener("keydown", close);
    return () => window.removeEventListener("keydown", close);
  }, [menu]);

  const workspace: Workspace = {
    project,
    api,
    can,
    revision,
    overview,
    activity,
    drafts,
    filter,
    setFilter,
    sync,
    notify,
  };
  const nav = (
    to: Exclude<View, "case">,
    icon: IconName,
    label: string,
    count?: number,
  ) =>
    allowed[to] && (
      <a
        href={href(project.id, to)}
        aria-current={
          view === to || (to === "cases" && view === "case")
            ? "page"
            : undefined
        }
        onClick={() => {
          setMenu(false);
        }}
      >
        <Icon name={icon} />
        {label}
        {count !== undefined && <span className="count">{count}</span>}
      </a>
    );
  const organizations = [...new Set(me.projects.map((p) => p.organization))];

  return (
    <WorkspaceProvider value={workspace}>
      <a
        className="skip"
        href="#main"
        onClick={(event) => {
          event.preventDefault();
          main.current?.focus();
        }}
      >
        Skip to content
      </a>
      <div className={menu ? "shell open" : "shell"}>
        <aside className="rail" id="rail">
          <RailBrand surface="Studio" close={() => setMenu(false)} />
          <div className="switcher">
            <label htmlFor="project">Project</label>
            <select
              id="project"
              value={project.id}
              onChange={(event) => {
                navigate.go(event.target.value, "overview");
              }}
            >
              {organizations.map((name) => (
                <optgroup key={name} label={name}>
                  {me.projects
                    .filter((p) => p.organization === name)
                    .map((p) => (
                      <option key={p.id} value={p.id}>
                        {p.name}
                      </option>
                    ))}
                </optgroup>
              ))}
            </select>
            <p>
              <span>{project.organization}</span>
              <span className="role">{project.role}</span>
            </p>
          </div>
          <nav aria-label="Workspace">
            {nav("overview", "overview", "Overview")}
            {nav("devtools", "devtools", "DevTools")}
            {!tour && can.read && (
              <a href="/tools/Neural.html" target="_blank" rel="noopener noreferrer">
                <Icon name="neural" /> Neural Lab
                <span className="sr"> (offline research, opens in a new tab)</span>
                <Icon name="out" />
              </a>
            )}
            {nav(
              "cases",
              "cases",
              "Cases",
              overview.data ? items.length : undefined,
            )}
            {nav("activity", "activity", "Activity")}
            {nav("import", "import", "Import")}
            {!tour && nav("database", "database", "Database")}
            {!tour && nav("connect", "connect", "Connect")}
          </nav>
          {can.read && (
            <section className="queue" aria-labelledby="queue-title">
              <h2 id="queue-title">
                Needs attention <span>{overview.data && attention.length}</span>
              </h2>
              {attention.slice(0, 8).map((item) => (
                <a
                  key={item.id}
                  href={href(project.id, "case", item.id)}
                  aria-current={
                    view === "case" && route.id === item.id ? "page" : undefined
                  }
                  onClick={() => setMenu(false)}
                >
                  <i className={`dot ${item.status}`} aria-hidden="true" />
                  <span>{item.title}</span>
                </a>
              ))}
              {overview.data && !attention.length && (
                <p className="minor">
                  {items.length ? "All caught up." : "No cases yet."}
                </p>
              )}
            </section>
          )}
          {showTools && (
            <section className="aside-tools">
              <h2>Offline tools</h2>
              <OfflineTools />
            </section>
          )}
          {!tour && can.read && (
            <SidebarUpgradeCard
              projectId={project.id}
              connectHref={href(project.id, "connect")}
              onNavigate={() => setMenu(false)}
            />
          )}
          {account}
        </aside>
        <button
          className="shade"
          aria-label="Close menu"
          tabIndex={-1}
          onClick={() => setMenu(false)}
        />
        <div className="stage">
          <Topbar expanded={menu} open={() => setMenu(true)}>
            {can.read ? <Search items={items} /> : <span />}
            {can.read && (
              <span
                className={link ? "sync off" : "sync"}
                role="status"
                title={
                  link
                    ? link.message
                    : tour
                      ? "Read-only synthetic data"
                      : "Checks for changes every 5 seconds while this tab is visible"
                }
              >
                {link
                  ? "Reconnecting"
                  : revision === null
                    ? "Connecting"
                    : tour
                      ? "Offline tour"
                      : "Live"}
              </span>
            )}
          </Topbar>
          <main id="main" ref={main} tabIndex={-1}>
            {revision === null && link && can.read && view !== "connect" ? (
              <Empty
                title="Can’t reach this project"
                icon="violation"
                action={
                  <button className="button" onClick={workspace.sync}>
                    Try again
                  </button>
                }
              >
                {link.message}
              </Empty>
            ) : view === "overview" ? (
              <OverviewView />
            ) : view === "devtools" ? (
              <DevToolsView
                key={project.id}
                agent={me.experiment?.project === project.id ? me.experiment.agent : undefined}
              />
            ) : view === "cases" ? (
              <CasesView />
            ) : view === "case" ? (
              <CaseView key={route.id} id={route.id} />
            ) : view === "activity" ? (
              <ActivityView />
            ) : view === "import" ? (
              <ImportView />
            ) : view === "database" ? (
              <DatabaseView />
            ) : (
              <ConnectView />
            )}
          </main>
        </div>
      </div>
    </WorkspaceProvider>
  );
}
