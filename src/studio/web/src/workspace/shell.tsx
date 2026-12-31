import {
  Activity,
  BrainCircuit,
  Check,
  ChevronsUpDown,
  CreditCard,
  Database,
  FolderKanban,
  LayoutDashboard,
  LogOut,
  Moon,
  Plug,
  Plus,
  Sun,
  Terminal,
  Upload,
  Users,
} from "lucide-react";
import { useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import { StudioSearchModal } from "@/components/studio-search-modal";
import { Avatar, AvatarFallback } from "@/components/ui/avatar";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuGroup,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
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
import { DevToolsView } from "../devtools/devtools";
import { NeuralLabView } from "../neural/studio_neural";
import { CaseView } from "../review/case";
import { CasesView } from "../review/cases";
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
  type Theme,
  type View,
} from "./hooks";
import { useRevision } from "./revision";

/** Official shadcn sidebar-07 Team / Workspace & Multi-Project Switcher */
function TeamSwitcher({
  me,
  project,
  onSelectProject,
  onNewProject,
  onManageTeam,
}: {
  me: Me;
  project: Project;
  onSelectProject: (projectId: string) => void;
  onNewProject: () => void;
  onManageTeam: () => void;
}) {
  const { isMobile } = useSidebar();
  const organizations = [...new Set(me.projects.map((p) => p.organization))];

  return (
    <SidebarMenu>
      <SidebarMenuItem>
        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <SidebarMenuButton
              size="lg"
              aria-label="Switch workspace"
              data-active-project={project.id}
              tooltip={`${project.name} · ${project.organization}`}
              className="data-[state=open]:bg-sidebar-accent data-[state=open]:text-sidebar-accent-foreground"
            >
              <div className="flex size-8 shrink-0 items-center justify-center overflow-hidden bg-foreground">
                <Logo size={32} />
              </div>
              <div className="grid flex-1 text-left text-sm leading-tight">
                <span className="truncate font-serif text-base font-black tracking-wide">
                  {project.name}
                </span>
                <span className="truncate font-mono text-[10px] font-semibold tracking-wider text-primary uppercase">
                  {project.organization} · {project.role}
                </span>
              </div>
              <ChevronsUpDown className="ml-auto size-4 shrink-0 text-muted-foreground" />
            </SidebarMenuButton>
          </DropdownMenuTrigger>
          <DropdownMenuContent
            className="w-(--radix-dropdown-menu-trigger-width) min-w-60 border-border bg-card"
            align="start"
            side={isMobile ? "bottom" : "right"}
            sideOffset={6}
          >
            <DropdownMenuLabel className="font-mono text-[10px] tracking-widest text-muted-foreground uppercase">
              Workspaces
            </DropdownMenuLabel>
            {organizations.map((orgName, idx) => (
              <DropdownMenuGroup key={orgName}>
                {idx > 0 && <DropdownMenuSeparator />}
                <DropdownMenuLabel className="py-1 font-mono text-[10px] font-normal text-muted-foreground">
                  {orgName}
                </DropdownMenuLabel>
                {me.projects
                  .filter((p) => p.organization === orgName)
                  .map((p) => {
                    const active = p.id === project.id;
                    return (
                      <DropdownMenuItem
                        key={p.id}
                        onClick={() => onSelectProject(p.id)}
                        className="flex items-center justify-between gap-2 py-2"
                      >
                        <div className="min-w-0">
                          <p className="truncate text-sm font-medium">{p.name}</p>
                          <p className="truncate font-mono text-[10px] text-muted-foreground">
                            {p.role}
                          </p>
                        </div>
                        {active && (
                          <Check className="size-4 shrink-0 text-primary" />
                        )}
                      </DropdownMenuItem>
                    );
                  })}
              </DropdownMenuGroup>
            ))}
            {!tour && (
              <>
                <DropdownMenuSeparator />
                <DropdownMenuItem
                  onClick={onNewProject}
                  className="gap-2 py-2 font-medium"
                >
                  <Plus className="size-4 text-primary" />
                  <span>New project</span>
                </DropdownMenuItem>
                <DropdownMenuItem
                  onClick={onManageTeam}
                  className="gap-2 py-2 font-medium"
                >
                  <Users className="size-4 text-primary" />
                  <span>Manage orgs &amp; team</span>
                </DropdownMenuItem>
              </>
            )}
          </DropdownMenuContent>
        </DropdownMenu>
      </SidebarMenuItem>
    </SidebarMenu>
  );
}

/** Official shadcn sidebar-07 Account / NavUser dropdown card */
function NavUser({
  actor,
  organization,
  role,
  theme,
  toggleTheme,
  unsent,
  onNavigateConnect,
  onSignOut,
}: {
  actor: string;
  organization: string;
  role: string;
  theme: Theme;
  toggleTheme: () => void;
  unsent: number;
  onNavigateConnect: (tab: "access" | "billing") => void;
  onSignOut: () => void;
}) {
  const { isMobile } = useSidebar();
  const [confirmLeave, setConfirmLeave] = useState(false);

  useEffect(() => {
    if (!unsent) setConfirmLeave(false);
  }, [unsent]);

  const initials = actor
    .split(/[\s@._-]+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase() ?? "")
    .join("") || "VT";

  const handleSignOutClick = () => {
    if (unsent > 0) {
      setConfirmLeave(true);
      return;
    }
    onSignOut();
  };

  return (
    <SidebarMenu>
      {confirmLeave && unsent > 0 && (
        <div
          className="mb-2 space-y-2 border border-border border-l-3 border-l-primary bg-card p-3 text-xs group-data-[collapsible=icon]:hidden"
          role="alertdialog"
          aria-label="Unsent notes"
        >
          <p className="text-foreground">
            {unsent === 1 ? "One unsent note" : `${unsent} unsent notes`} will be
            lost.
          </p>
          <div className="flex flex-wrap gap-1.5">
            <Button
              size="xs"
              variant="outline"
              onClick={() => setConfirmLeave(false)}
            >
              Stay
            </Button>
            <Button size="xs" variant="destructive" onClick={onSignOut}>
              Discard &amp; sign out
            </Button>
          </div>
        </div>
      )}
      <SidebarMenuItem>
        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <SidebarMenuButton
              size="lg"
              aria-label="Account menu"
              tooltip={actor}
              className="data-[state=open]:bg-sidebar-accent data-[state=open]:text-sidebar-accent-foreground"
            >
              <Avatar className="size-8 rounded-none border border-border">
                <AvatarFallback className="rounded-none bg-primary font-mono text-xs font-bold text-primary-foreground">
                  {initials}
                </AvatarFallback>
              </Avatar>
              <div className="grid flex-1 text-left text-sm leading-tight">
                <span className="truncate font-medium text-foreground">
                  {actor}
                </span>
                <span className="truncate font-mono text-[10px] text-muted-foreground">
                  {organization} · {role}
                </span>
              </div>
              <ChevronsUpDown className="ml-auto size-4 shrink-0 text-muted-foreground" />
            </SidebarMenuButton>
          </DropdownMenuTrigger>
          <DropdownMenuContent
            className="w-(--radix-dropdown-menu-trigger-width) min-w-56 border-border bg-card"
            side={isMobile ? "bottom" : "right"}
            align="end"
            sideOffset={6}
          >
            <DropdownMenuLabel className="p-0 font-normal">
              <div className="flex items-center gap-2.5 px-2 py-2 text-left text-sm">
                <Avatar className="size-8 rounded-none border border-border">
                  <AvatarFallback className="rounded-none bg-primary font-mono text-xs font-bold text-primary-foreground">
                    {initials}
                  </AvatarFallback>
                </Avatar>
                <div className="grid flex-1 text-left text-sm leading-tight">
                  <span className="truncate font-semibold">{actor}</span>
                  <span className="truncate font-mono text-[10px] text-muted-foreground">
                    {organization} · {role}
                  </span>
                </div>
              </div>
            </DropdownMenuLabel>
            <DropdownMenuSeparator />
            {!tour && (
              <DropdownMenuGroup>
                <DropdownMenuItem
                  onClick={() => onNavigateConnect("access")}
                  className="gap-2"
                >
                  <Users className="size-4 text-primary" />
                  <span>Team &amp; Access</span>
                </DropdownMenuItem>
                <DropdownMenuItem
                  onClick={() => onNavigateConnect("billing")}
                  className="gap-2"
                >
                  <CreditCard className="size-4 text-primary" />
                  <span>Plan &amp; Billing</span>
                </DropdownMenuItem>
              </DropdownMenuGroup>
            )}
            <DropdownMenuSeparator />
            <DropdownMenuItem onClick={toggleTheme} className="gap-2">
              {theme === "dark" ? (
                <Sun className="size-4 text-primary" />
              ) : (
                <Moon className="size-4 text-primary" />
              )}
              <span>Use {theme === "dark" ? "light" : "dark"} theme</span>
            </DropdownMenuItem>
            {!tour && (
              <>
                <DropdownMenuSeparator />
                <DropdownMenuItem
                  onClick={handleSignOutClick}
                  className="gap-2 text-destructive focus:text-destructive"
                >
                  <LogOut className="size-4" />
                  <span>Sign out</span>
                </DropdownMenuItem>
              </>
            )}
          </DropdownMenuContent>
        </DropdownMenu>
      </SidebarMenuItem>
    </SidebarMenu>
  );
}

function ShellFrame({
  api: root,
  me,
  project,
  drafts,
  theme,
  toggleTheme,
  unsent,
  onSignOut,
  notify,
  onRefused,
  onRefreshMe,
}: {
  api: Api;
  me: Me;
  project: Project;
  drafts: Drafts;
  theme: Theme;
  toggleTheme: () => void;
  unsent: number;
  onSignOut: () => void;
  notify: (message: string) => void;
  onRefused: () => void;
  onRefreshMe?: () => void;
}) {
  const route = useRoute();
  const navigate = useStudioNavigate();
  const { setOpenMobile } = useSidebar();
  const can = access(project.role);
  const api = useMemo(() => root.project(project.id), [root, project.id]);
  const { revision, link, sync } = useRevision(api, can.read, onRefused);
  const { connected: openWeightConnected } = useOpenWeightModel(project.id);
  const [newProjOpen, setNewProjOpen] = useState(false);
  const [newProjName, setNewProjName] = useState("");
  const [newProjDesc, setNewProjDesc] = useState("");
  const [creatingProj, setCreatingProj] = useState(false);

  async function handleCreateProject(e: FormEvent) {
    e.preventDefault();
    const clean = newProjName.trim();
    if (!clean || creatingProj) return;
    setCreatingProj(true);
    try {
      const created = await api.createProject({
        name: clean,
        ...(newProjDesc.trim() ? { description: newProjDesc.trim() } : {}),
      });
      const slug = created && typeof created.slug === "string" ? created.slug : "";
      setNewProjName("");
      setNewProjDesc("");
      setNewProjOpen(false);
      onRefreshMe?.();
      notify(`Created project "${clean}" under ${project.organization}.`);
      if (slug) {
        navigate.go(slug, "overview");
      }
    } catch (err) {
      notify(err instanceof Error ? err.message : "Could not create project.");
    } finally {
      setCreatingProj(false);
    }
  }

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
  const main = useRef<HTMLDivElement>(null);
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
    localFirst: me.settings.localFirst !== false,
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
          <TeamSwitcher
            me={me}
            project={project}
            onSelectProject={(projectId) => {
              setOpenMobile(false);
              navigate.go(projectId, "overview");
            }}
            onNewProject={() => {
              setOpenMobile(false);
              setNewProjOpen(true);
            }}
            onManageTeam={() => {
              setOpenMobile(false);
              navigate.go(project.id, "connect", "", { tab: "access" });
            }}
          />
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
                <div className="space-y-0.5 px-1">
                  {attention.slice(0, 6).map((item) => {
                    const isCase = view === "case" && route.id === item.id;
                    return (
                      <a
                        key={item.id}
                        href={href(project.id, "case", item.id)}
                        aria-current={isCase ? "page" : undefined}
                        onClick={() => setOpenMobile(false)}
                        className={`flex items-center gap-2 px-2 py-1.5 text-xs transition-colors ${
                          isCase
                            ? "bg-primary/10 font-semibold text-primary shadow-[inset_3px_0_0_var(--primary)]"
                            : "text-sidebar-foreground/85 hover:bg-sidebar-accent hover:text-sidebar-accent-foreground"
                        }`}
                      >
                        <i
                          className={`dot ${item.status} shrink-0`}
                          aria-hidden="true"
                        />
                        <span className="truncate">{item.title}</span>
                      </a>
                    );
                  })}
                  {overview.data && !attention.length && (
                    <p className="px-2 py-1 text-xs text-muted-foreground">
                      {items.length ? "All caught up." : "No cases yet."}
                    </p>
                  )}
                </div>
              </SidebarGroupContent>
            </SidebarGroup>
          )}
        </SidebarContent>

        <SidebarFooter className="gap-2 border-t border-sidebar-border">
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
          <NavUser
            actor={me.actor}
            organization={project.organization}
            role={project.role}
            theme={theme}
            toggleTheme={toggleTheme}
            unsent={unsent}
            onNavigateConnect={(tab) => {
              setOpenMobile(false);
              navigate.go(project.id, "connect", "", { tab });
            }}
            onSignOut={onSignOut}
          />
        </SidebarFooter>

        <SidebarRail />
      </Sidebar>

      <SidebarInset className="min-w-0">
        <header className="sticky top-0 z-10 flex h-14 shrink-0 items-center justify-between gap-3 border-b border-border bg-background/95 px-4 backdrop-blur md:px-6">
          <div className="flex min-w-0 items-center gap-2">
            <SidebarTrigger className="-ml-1" />
            <Separator
              orientation="vertical"
              className="mr-2 data-[orientation=vertical]:h-4"
            />
            <span className="truncate font-mono text-xs font-semibold tracking-wider text-foreground uppercase">
              {title}
            </span>
          </div>
          <div className="flex flex-1 items-center justify-end gap-3">
            {can.read && (
              <StudioSearchModal
                projectId={project.id}
                items={items}
                allowed={allowed}
                openWeightConnected={openWeightConnected}
              />
            )}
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
          ref={main}
          tabIndex={-1}
          className="mx-auto w-full max-w-[1320px] min-w-0 flex-1 px-4 py-6 md:px-7 md:py-7"
        >
          {revision === null && link && can.read && view !== "connect" ? (
            <Empty
              title="Can’t reach this project"
              icon="violation"
              action={
                <Button variant="outline" onClick={workspace.sync}>
                  Try again
                </Button>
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

      <Dialog open={newProjOpen} onOpenChange={setNewProjOpen}>
        <DialogContent className="sm:max-w-md">
          <DialogHeader>
            <DialogTitle>Create project in {project.organization}</DialogTitle>
            <DialogDescription>
              Isolate agent executions, CI checks, and policy cases per repo or product
              (for example, <code>vitryc</code> or <code>sede</code>) while sharing the same team &amp; RBAC.
            </DialogDescription>
          </DialogHeader>
          <form onSubmit={(e) => void handleCreateProject(e)} className="space-y-4">
            <div className="flex flex-col gap-1.5">
              <Label htmlFor="new-proj-name">Project name</Label>
              <Input
                id="new-proj-name"
                value={newProjName}
                onChange={(e) => setNewProjName(e.target.value)}
                placeholder="e.g. vitryc or sede"
                autoFocus
                required
              />
            </div>
            <div className="flex flex-col gap-1.5">
              <Label htmlFor="new-proj-desc">Description (optional)</Label>
              <Input
                id="new-proj-desc"
                value={newProjDesc}
                onChange={(e) => setNewProjDesc(e.target.value)}
                placeholder="Production agent verification & CI telemetry"
              />
            </div>
            <DialogFooter>
              <Button
                type="button"
                variant="outline"
                onClick={() => setNewProjOpen(false)}
              >
                Cancel
              </Button>
              <Button
                type="submit"
                variant="default"
                disabled={creatingProj || !newProjName.trim()}
              >
                {creatingProj ? "Creating…" : "Create project"}
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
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
