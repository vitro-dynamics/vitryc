/**
 * TanStack Router URL-as-state for Vitryc Studio.
 *
 * Uses hash history so every view, filter, selected execution step, fork mode,
 * and two-clock cutoff lives in a clean, shareable URL that survives sign-in,
 * static hosting, and reverse proxies without ever putting credentials in links.
 */
import {
  createHashHistory,
  createRootRoute,
  createRoute,
  createRouter,
  useRouter,
  useRouterState,
  type RouteComponent,
} from "@tanstack/react-router";
import type { Filter } from "../shared/format";

export type View =
  | "overview"
  | "devtools"
  | "neural"
  | "cases"
  | "case"
  | "activity"
  | "import"
  | "database"
  | "connect";

export const VIEWS: readonly View[] = [
  "overview",
  "devtools",
  "neural",
  "cases",
  "case",
  "activity",
  "import",
  "database",
  "connect",
];

const KINDS = new Set(["playback", "capture"]);
const STATUSES = new Set([
  "attention",
  "clear",
  "unknown",
  "violation",
  "ok",
  "error",
]);
const DISPOSITIONS = new Set(["open", "escalate", "resolved"]);
const FORK_MODES = new Set(["output", "input", "sequence", "model", "control", "advanced"]);
const METRICS = new Set(["latency", "tokens"]);

export type ForkMode = "output" | "input" | "sequence" | "model" | "control" | "advanced";
export type ChartMetric = "latency" | "tokens";

const CONNECT_TABS = new Set(["quickstart", "models", "alerts", "auth", "billing", "access"]);

export type ConnectTab = "quickstart" | "models" | "alerts" | "auth" | "billing" | "access";

export type StudioSearch = {
  // Cases triage filters
  kind?: Exclude<Filter["kind"], "all"> | undefined;
  status?: Exclude<Filter["status"], "all"> | undefined;
  disposition?: Exclude<Filter["disposition"], "all"> | undefined;
  q?: string | undefined;
  // DevTools execution & fork state
  step?: number | undefined;
  fork?: "1" | undefined;
  mode?: ForkMode | undefined;
  metric?: ChartMetric | undefined;
  // Case two-clock playback & capture state
  before?: number | undefined;
  after?: number | undefined;
  changed?: "1" | undefined;
  sort?: "slowest" | undefined;
  // Connect page single-focus tab & optional org invite token
  tab?: ConnectTab | undefined;
  invite?: string | undefined;
};

function nonNegInt(raw: unknown): number | undefined {
  if (raw === undefined || raw === null || raw === "") return undefined;
  const n = typeof raw === "number" ? raw : Number(String(raw));
  return Number.isInteger(n) && n >= 0 ? n : undefined;
}

export function validateStudioSearch(
  raw: Record<string, unknown>,
): StudioSearch {
  const out: StudioSearch = {};
  if (typeof raw.kind === "string" && KINDS.has(raw.kind)) {
    out.kind = raw.kind as StudioSearch["kind"];
  }
  if (typeof raw.status === "string" && STATUSES.has(raw.status)) {
    out.status = raw.status as StudioSearch["status"];
  }
  if (
    typeof raw.disposition === "string" &&
    DISPOSITIONS.has(raw.disposition)
  ) {
    out.disposition = raw.disposition as StudioSearch["disposition"];
  }
  if (typeof raw.q === "string" && raw.q.trim() !== "") {
    out.q = raw.q;
  }
  const step = nonNegInt(raw.step);
  if (step !== undefined) out.step = step;
  if (raw.fork === "1" || raw.fork === 1 || raw.fork === true) out.fork = "1";
  if (typeof raw.mode === "string" && FORK_MODES.has(raw.mode)) {
    out.mode = raw.mode as ForkMode;
  }
  if (typeof raw.metric === "string" && METRICS.has(raw.metric)) {
    out.metric = raw.metric as ChartMetric;
  }
  const before = nonNegInt(raw.before);
  if (before !== undefined) out.before = before;
  const after = nonNegInt(raw.after);
  if (after !== undefined) out.after = after;
  if (raw.changed === "1" || raw.changed === 1 || raw.changed === true) {
    out.changed = "1";
  }
  if (raw.sort === "slowest") out.sort = "slowest";
  if (typeof raw.tab === "string" && CONNECT_TABS.has(raw.tab)) {
    out.tab = raw.tab as ConnectTab;
  }
  if (typeof raw.invite === "string" && raw.invite.trim() !== "") {
    out.invite = raw.invite.trim();
  }
  return out;
}

/** Human-readable URLSearchParams (no JSON quotes) for Slack/PR-friendly links. */
export function parsePlainSearch(searchStr: string): Record<string, unknown> {
  const params = new URLSearchParams(
    searchStr.startsWith("?") ? searchStr.slice(1) : searchStr,
  );
  const out: Record<string, unknown> = {};
  for (const [key, value] of params.entries()) {
    out[key] = value;
  }
  return out;
}

export function stringifyPlainSearch(search: Record<string, unknown>): string {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(search)) {
    if (value === undefined || value === null || value === "") continue;
    params.set(key, String(value));
  }
  const qs = params.toString();
  return qs ? `?${qs}` : "";
}

export function filterToSearch(filter: Filter): StudioSearch {
  const out: StudioSearch = {};
  if (filter.kind !== "all") out.kind = filter.kind;
  if (filter.status !== "all") out.status = filter.status;
  if (filter.disposition !== "all") out.disposition = filter.disposition;
  if (filter.query.trim() !== "") out.q = filter.query;
  return out;
}

export function searchToFilter(search: StudioSearch): Filter {
  return {
    kind: search.kind ?? "all",
    status: search.status ?? "all",
    disposition: search.disposition ?? "all",
    query: search.q ?? "",
  };
}

export function buildPath(project: string, view: View, id = ""): string {
  return `/${encodeURIComponent(project)}/${view}${id ? `/${encodeURIComponent(id)}` : ""}`;
}

export function href(
  project: string,
  view: View,
  id = "",
  search?: StudioSearch,
): string {
  const path = buildPath(project, view, id);
  const qs = search ? stringifyPlainSearch(validateStudioSearch(search)) : "";
  return `#${path}${qs}`;
}

export type Route = {
  project: string;
  view: View;
  id: string;
  search: StudioSearch;
};

export function parseLocation(
  pathname: string,
  search: StudioSearch,
): Route {
  try {
    const parts = pathname
      .replace(/^\/+/, "")
      .split("/")
      .filter((p) => p !== "")
      .map(decodeURIComponent);
    const [project = "", rawView = "", id = ""] = parts;
    const view: View = VIEWS.includes(rawView as View)
      ? (rawView as View)
      : "overview";
    return { project, view, id, search: validateStudioSearch(search) };
  } catch {
    return { project: "", view: "overview", id: "", search: {} };
  }
}

export function createStudioRouter(rootComponent?: RouteComponent) {
  const rootRoute = createRootRoute({
    validateSearch: validateStudioSearch,
    ...(rootComponent ? { component: rootComponent } : {}),
  });

  const indexRoute = createRoute({
    getParentRoute: () => rootRoute,
    path: "/",
    validateSearch: validateStudioSearch,
  });

  const projectViewRoute = createRoute({
    getParentRoute: () => rootRoute,
    path: "/$project/$view",
    validateSearch: validateStudioSearch,
  });

  const projectItemRoute = createRoute({
    getParentRoute: () => rootRoute,
    path: "/$project/$view/$id",
    validateSearch: validateStudioSearch,
  });

  const fallbackRoute = createRoute({
    getParentRoute: () => rootRoute,
    path: "/$",
    validateSearch: validateStudioSearch,
  });

  const routeTree = rootRoute.addChildren([
    indexRoute,
    projectViewRoute,
    projectItemRoute,
    fallbackRoute,
  ]);

  const history = createHashHistory();
  if (typeof window !== "undefined") {
    window.addEventListener("hashchange", () => {
      const target = window.location.hash.replace(/^#/, "") || "/";
      const current = `${history.location.pathname}${history.location.search}`;
      if (target !== current) {
        history.replace(target);
      }
    });
  }

  return createRouter({
    routeTree,
    history,
    parseSearch: parsePlainSearch,
    stringifySearch: stringifyPlainSearch,
    defaultNotFoundComponent: () => null,
  });
}

export type StudioRouter = ReturnType<typeof createStudioRouter>;

export function useRoute(): Route {
  return useRouterState({
    select: (state) => {
      const search = validateStudioSearch(
        (state.location.search ?? {}) as Record<string, unknown>,
      );
      return parseLocation(state.location.pathname, search);
    },
  });
}

export function useStudioNavigate() {
  const router = useRouter();
  return {
    go(
      project: string,
      view: View,
      id = "",
      search?: StudioSearch,
      options?: { replace?: boolean },
    ) {
      const to = buildPath(project, view, id);
      const clean = search ? validateStudioSearch(search) : {};
      void router.navigate({
        to: to as never,
        search: clean as never,
        replace: options?.replace ?? false,
      });
    },
    patchSearch(
      updater: (prev: StudioSearch) => StudioSearch,
      options?: { replace?: boolean },
    ) {
      const loc = router.state.location;
      const prev = validateStudioSearch(
        (loc.search ?? {}) as Record<string, unknown>,
      );
      const next = validateStudioSearch(updater(prev));
      void router.navigate({
        to: loc.pathname as never,
        search: next as never,
        replace: options?.replace ?? true,
        resetScroll: false,
      });
    },
  };
}
