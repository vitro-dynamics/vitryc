import {
  Activity,
  BrainCircuit,
  Database,
  FolderKanban,
  LayoutDashboard,
  Plug,
  Terminal,
  Upload,
} from "lucide-react";
import { useEffect, useMemo, useRef, type ReactNode } from "react";
import { Separator } from "@/components/ui/separator";
import {
  Sidebar,
  SidebarContent,
  SidebarFooter,
  SidebarGroup,
  SidebarGroupContent,
  SidebarGroupLabel,
  SidebarHeader,
  SidebarInset,
  SidebarMenu,
  SidebarMenuBadge,
  SidebarMenuButton,
  SidebarMenuItem,
  SidebarProvider,
  SidebarRail,
  SidebarTrigger,
  useSidebar,
} from "@/components/ui/sidebar";
import { tour, type Api } from "../client/api";
import { access, type Me, type Project } from "../client/types";
import { SidebarUpgradeCard } from "../connect/billing_panel";
import { ConnectView } from "../connect/connect";
import { DatabaseView } from "../connect/database";
import { ImportView } from "../connect/intake";
import { useOpenWeightModel } from "../connect/models";
import { OfflineTools, showTools } from "../connect/tools";
import { DevToolsView } from "../devtools/devtools";
import { NeuralLabView } from "../neural/studio_neural";
import { CaseView } from "../review/case";
import { CasesView, Search } from "../review/cases";
import type { Drafts } from "../review/drafts";
import { ActivityView, OverviewView } from "../review/overview";
import { needsAttention, type Filter } from "../shared/format";
import { Empty, Logo } from "../shared/ui";
import { WorkspaceProvider, type Workspace } from "./context";
import {
  filterToSearch,
  href,
  searchToFilter,
  useResource,
  useRoute,
  useStudioNavigate,
  type View,
} from "./hooks";
import { useRevision } from "./revision";

function ShellFrame({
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
  const { setOpenMobile } = useSidebar();
  const can = access(project.role);
  const api = useMemo(() => root.project(project.id), [root, project.id]);
  const { revision, link, sync } = useRevision(api, can.read, onRefused);
  const { connected: openWeightConnected } = useOpenWeightModel(project.id);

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
  const main = useRef<HTMLElement>(null);
  const overview = useResource(project.id, revision, api.overview);
  const activity = useResource(project.id, revision, api.activity);
  const items = overview.data?.items ?? [];
  const attention = items.filter(needsAttention);

  const allowed: Record<View, boolean> = {
    overview: can.read,
    devtools: can.read && !tour,
    neural: can.read && !tour,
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
        : can.read
          ? "overview"
          : "import";
  const title = {
    overview: "Overview",
    devtools: "DevTools",
    neural: "Neural Lab",
    cases: "Cases",
    case: items.find((item) => item.id === route.id)?.title ?? "Case",
    activity: "Activity",
    import: "Import",
    database: "Database",
    connect: "Connect",
  }[view];
  useEffect(() => {
    document.title = `Vitryc | ${title} · ${project.name}`;
  }, [title, project.name]);

  const place = `${view}/${route.id}`;
  const lastPlace = useRef(place);
  useEffect(() => {
    if (lastPlace.current === place) return;
    lastPlace.current = place;
    setOpenMobile(false);
    window.scrollTo(0, 0);
    main.current?.focus({ preventScroll: true });
  }, [place, setOpenMobile]);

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

  const navItem = (
    to: Exclude<View, "case">,
    IconComp: typeof LayoutDashboard,
    label: string,
    count?: number,
  ) => {
    if (!allowed[to]) return null;
    const active = view === to || (to === "cases" && view === "case");
    return (
      <SidebarMenuItem key={to}>
        <SidebarMenuButton asChild isActive={active} tooltip={label}>
          <a
            href={href(project.id, to)}
            aria-current={active ? "page" : undefined}
            onClick={() => setOpenMobile(false)}
          >
            <IconComp className={active ? "text-primary" : undefined} />
            <span>{label}</span>
          </a>
        </SidebarMenuButton>
        {count !== undefined && <SidebarMenuBadge>{count}</SidebarMenuBadge>}
      </SidebarMenuItem>
    );
  };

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

      <Sidebar collapsible="icon">
        <SidebarHeader>
          <SidebarMenu>
            <SidebarMenuItem>
              <SidebarMenuButton size="lg" asChild tooltip="Vitryc Studio">
                <a href={href(project.id, "overview")}>
                  <div className="flex size-8 shrink-0 items-center justify-center overflow-hidden bg-foreground">
                    <Logo size={32} />
                  </div>
                  <div className="grid flex-1 text-left leading-tight">
                    <span className="truncate font-serif text-base font-black tracking-wide">
                      VITRYC
                    </span>
                    <span className="truncate font-mono text-[10px] font-semibold tracking-widest text-primary uppercase">
                      Studio
                    </span>
                  </div>
                </a>
              </SidebarMenuButton>
            </SidebarMenuItem>
          </SidebarMenu>

          <div className="switcher group-data-[collapsible=icon]:hidden">
            <label htmlFor="project">Workspace</label>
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
        </SidebarHeader>

        <SidebarContent>
          <SidebarGroup>
            <SidebarGroupLabel>Workspace</SidebarGroupLabel>
            <SidebarGroupContent>
              <SidebarMenu>
                {navItem("overview", LayoutDashboard, "Overview")}
                {navItem("devtools", Terminal, "DevTools")}
                {openWeightConnected &&
                  navItem("neural", BrainCircuit, "Neural Lab")}
                {navItem(
                  "cases",
                  FolderKanban,
                  "Cases",
                  overview.data ? items.length : undefined,
                )}
                {navItem("activity", Activity, "Activity")}
              </SidebarMenu>
            </SidebarGroupContent>
          </SidebarGroup>

          <SidebarGroup>
            <SidebarGroupLabel>Operations</SidebarGroupLabel>
            <SidebarGroupContent>
              <SidebarMenu>
                {navItem("import", Upload, "Import")}
                {!tour && navItem("database", Database, "Database")}
                {!tour && navItem("connect", Plug, "Connect")}
              </SidebarMenu>
            </SidebarGroupContent>
          </SidebarGroup>

          {can.read && (
            <SidebarGroup className="group-data-[collapsible=icon]:hidden">
              <SidebarGroupLabel>
                Needs attention
                {overview.data ? ` (${attention.length})` : ""}
              </SidebarGroupLabel>
              <SidebarGroupContent>
                <div className="queue">
                  {attention.slice(0, 6).map((item) => (
                    <a
                      key={item.id}
                      href={href(project.id, "case", item.id)}
                      aria-current={
                        view === "case" && route.id === item.id
                          ? "page"
                          : undefined
                      }
                      onClick={() => setOpenMobile(false)}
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
                </div>
              </SidebarGroupContent>
            </SidebarGroup>
          )}

          {showTools && (
            <SidebarGroup className="group-data-[collapsible=icon]:hidden">
              <SidebarGroupLabel>Offline tools</SidebarGroupLabel>
              <SidebarGroupContent>
                <div className="aside-tools">
                  <OfflineTools />
                </div>
              </SidebarGroupContent>
            </SidebarGroup>
          )}
        </SidebarContent>

        <SidebarFooter>
          {!tour && can.read && (
            <div className="group-data-[collapsible=icon]:hidden">
              <SidebarUpgradeCard
                projectId={project.id}
                connectHref={href(project.id, "connect", "", {
                  tab: "billing",
                })}
                onNavigate={() => setOpenMobile(false)}
              />
            </div>
          )}
          <div className="group-data-[collapsible=icon]:hidden">{account}</div>
        </SidebarFooter>

        <SidebarRail />
      </Sidebar>

      <SidebarInset className="min-w-0">
        <header className="sticky top-0 z-10 flex h-14 shrink-0 items-center justify-between gap-3 border-b border-border bg-background/95 px-4 backdrop-blur md:px-6">
          <div className="flex min-w-0 items-center gap-2">
            <SidebarTrigger className="-ml-1" />
            <Separator orientation="vertical" className="mr-1 h-4" />
            <span className="truncate font-mono text-xs font-semibold tracking-wider text-foreground uppercase">
              {title}
            </span>
          </div>
          <div className="flex flex-1 items-center justify-end gap-3">
            {can.read ? <Search items={items} /> : null}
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
          </div>
        </header>

        <div
          id="main"
          ref={main as React.RefObject<HTMLDivElement>}
          tabIndex={-1}
          className="mx-auto w-full max-w-[1320px] min-w-0 flex-1 px-4 py-6 md:px-7 md:py-7"
        >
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
              agent={
                me.experiment?.project === project.id
                  ? me.experiment.agent
                  : undefined
              }
            />
          ) : view === "neural" ? (
            <NeuralLabView />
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
        </div>
      </SidebarInset>
    </WorkspaceProvider>
  );
}

export function Shell(props: Parameters<typeof ShellFrame>[0]) {
  return (
    <SidebarProvider>
      <ShellFrame {...props} />
    </SidebarProvider>
  );
}
