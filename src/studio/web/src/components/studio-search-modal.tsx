import {
  Activity,
  BrainCircuit,
  Clock,
  Database,
  FolderKanban,
  LayoutDashboard,
  Plug,
  Search,
  Terminal,
  Upload,
} from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { Button } from "@/components/ui/button";
import {
  SearchModal,
  SearchModalEmpty,
  SearchModalGroups,
  SearchModalInput,
  SearchModalShortcut,
  SearchModalTags,
  useRecentSearches,
  type SearchResult,
  type SearchResultGroup,
  type SearchTag,
} from "@/components/ui/search-modal";
import type { Item } from "../client/types";
import { kindLabel } from "../shared/format";
import { useStudioNavigate, type View } from "../workspace/hooks";

type StudioEntry =
  | {
      kind: "view";
      id: string;
      scope: "pages" | "connect";
      title: string;
      meta: string;
      view: Exclude<View, "case">;
      icon: typeof LayoutDashboard;
      shortcut?: string;
    }
  | {
      kind: "case";
      id: string;
      scope: "cases";
      title: string;
      meta: string;
      status: Item["status"];
      caseId: string;
    };

export function StudioSearchModal({
  projectId,
  items,
  allowed,
  openWeightConnected,
}: {
  projectId: string;
  items: Item[];
  allowed: Record<View, boolean>;
  openWeightConnected: boolean;
}) {
  const navigate = useStudioNavigate();
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [scope, setScope] = useState<string | null>(null);
  const [activeKey, setActiveKey] = useState<string | null>(null);
  const [recent, remember] = useRecentSearches(`vitryc.studio.recent.${projectId}`, 5);

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        setOpen((prev) => !prev);
        return;
      }
      if (
        event.key === "/" &&
        !event.metaKey &&
        !event.ctrlKey &&
        !event.altKey &&
        !(
          event.target instanceof HTMLElement &&
          (["INPUT", "TEXTAREA", "SELECT"].includes(event.target.tagName) ||
            event.target.isContentEditable)
        )
      ) {
        event.preventDefault();
        setOpen(true);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  const tags = useMemo<SearchTag[]>(
    () => [
      { id: "cases", label: "Cases", icon: <FolderKanban className="size-3.5" /> },
      { id: "pages", label: "Pages", icon: <LayoutDashboard className="size-3.5" /> },
      { id: "connect", label: "Connect", icon: <Plug className="size-3.5" /> },
    ],
    [],
  );

  const navEntries = useMemo<Array<Extract<StudioEntry, { kind: "view" }>>>(() => {
    const candidates: Array<Extract<StudioEntry, { kind: "view" }>> = [
      {
        kind: "view",
        id: "view-overview",
        scope: "pages",
        title: "Overview",
        meta: "Workspace verdict summary and recent activity",
        view: "overview",
        icon: LayoutDashboard,
      },
      {
        kind: "view",
        id: "view-devtools",
        scope: "pages",
        title: "DevTools",
        meta: "Controlled experiments, 0-write replay & Auto-Localize",
        view: "devtools",
        icon: Terminal,
        shortcut: "D",
      },
      ...(openWeightConnected
        ? [
            {
              kind: "view" as const,
              id: "view-neural",
              scope: "pages" as const,
              title: "Neural Lab",
              meta: "Open-weight interpretability canvas & patching",
              view: "neural" as const,
              icon: BrainCircuit,
            },
          ]
        : []),
      {
        kind: "view",
        id: "view-cases",
        scope: "pages",
        title: "Cases",
        meta: "Policy playbacks and captured agent runs",
        view: "cases",
        icon: FolderKanban,
      },
      {
        kind: "view",
        id: "view-activity",
        scope: "pages",
        title: "Activity",
        meta: "Timeline of imports, notes, and dispositions",
        view: "activity",
        icon: Activity,
      },
      {
        kind: "view",
        id: "view-import",
        scope: "pages",
        title: "Import",
        meta: "Upload JSON captures or policy playback files",
        view: "import",
        icon: Upload,
        shortcut: "I",
      },
      {
        kind: "view",
        id: "view-database",
        scope: "connect",
        title: "Database",
        meta: "PostgreSQL 17 storage, Electric sync & DSN tester",
        view: "database",
        icon: Database,
      },
      {
        kind: "view",
        id: "view-connect",
        scope: "connect",
        title: "Connect",
        meta: "GitHub App CI, open-weight models, API keys, billing & team",
        view: "connect",
        icon: Plug,
      },
    ];
    return candidates.filter((c) => allowed[c.view]);
  }, [allowed, openWeightConnected]);

  const entryMap = useMemo(() => {
    const map = new Map<string, StudioEntry>();
    for (const v of navEntries) map.set(v.id, v);
    for (const item of items) {
      map.set(`case-${item.id}`, {
        kind: "case",
        id: `case-${item.id}`,
        scope: "cases",
        title: item.title,
        meta: `${kindLabel[item.kind]} · ${item.run} · ${item.source}`,
        status: item.status,
        caseId: item.id,
      });
    }
    return map;
  }, [items, navEntries]);

  const groups = useMemo<SearchResultGroup[]>(() => {
    const q = query.trim().toLowerCase();
    const out: SearchResultGroup[] = [];

    if (!q && !scope && recent.length > 0) {
      const recentRows: SearchResult[] = recent
        .filter((r) => entryMap.has(r.id))
        .map((r) => ({
          id: r.id,
          title: r.title,
          meta: r.meta ?? undefined,
          leading: <Clock className="size-4" aria-hidden="true" />,
        }));
      if (recentRows.length > 0) {
        out.push({ id: "recent", heading: "Recent", results: recentRows });
      }
    }

    if (!scope || scope === "cases") {
      const matchedCases: SearchResult[] = items
        .filter((item) => {
          if (!q) return true;
          return (
            item.title.toLowerCase().includes(q) ||
            item.run.toLowerCase().includes(q) ||
            item.source.toLowerCase().includes(q) ||
            item.status.toLowerCase().includes(q)
          );
        })
        .slice(0, q || scope === "cases" ? 12 : 4)
        .map((item) => ({
          id: `case-${item.id}`,
          title: item.title,
          meta: `${kindLabel[item.kind]} · ${item.run} · ${item.source}`,
          chip: item.status,
          leading: <i className={`dot ${item.status}`} aria-hidden="true" />,
        }));
      if (matchedCases.length > 0) {
        out.push({ id: "cases", heading: "Cases", results: matchedCases });
      }
    }

    if (!scope || scope === "pages" || scope === "connect") {
      const matchedPages: SearchResult[] = navEntries
        .filter((entry) => {
          if (scope && entry.scope !== scope) return false;
          if (!q) return true;
          return (
            entry.title.toLowerCase().includes(q) ||
            entry.meta.toLowerCase().includes(q)
          );
        })
        .map((entry) => ({
          id: entry.id,
          title: entry.title,
          meta: entry.meta,
          leading: <entry.icon className="size-4" aria-hidden="true" />,
          shortcut: entry.shortcut,
        }));
      if (matchedPages.length > 0) {
        out.push({
          id: scope === "connect" ? "connect" : "pages",
          heading: scope === "connect" ? "Connect & Infra" : "Pages",
          results: matchedPages,
        });
      }
    }

    return out;
  }, [entryMap, items, navEntries, query, recent, scope]);

  const flatRows = useMemo(
    () =>
      groups.flatMap((group) =>
        group.results.map((result) => ({
          key: `${group.id}:${result.id}`,
          result,
          group,
        })),
      ),
    [groups],
  );

  const effectiveActiveKey =
    activeKey && flatRows.some((r) => r.key === activeKey)
      ? activeKey
      : (flatRows[0]?.key ?? null);

  const handleOpenChange = (next: boolean) => {
    setOpen(next);
    if (!next) {
      setQuery("");
      setScope(null);
      setActiveKey(null);
    }
  };

  const selectResult = (result: SearchResult, group: SearchResultGroup) => {
    const entry = entryMap.get(result.id);
    if (!entry) return;
    remember({
      id: entry.id,
      group: group.id,
      title: entry.title,
      meta: entry.meta,
    });
    handleOpenChange(false);
    if (entry.kind === "case") {
      navigate.go(projectId, "case", entry.caseId);
    } else {
      navigate.go(projectId, entry.view);
    }
  };

  const handleKeyDown: React.KeyboardEventHandler<HTMLInputElement> = (event) => {
    if (flatRows.length === 0) return;
    const currentIndex = Math.max(
      0,
      flatRows.findIndex((row) => row.key === effectiveActiveKey),
    );
    if (event.key === "ArrowDown") {
      event.preventDefault();
      const next = flatRows[(currentIndex + 1) % flatRows.length];
      if (next) setActiveKey(next.key);
    } else if (event.key === "ArrowUp") {
      event.preventDefault();
      const prev = flatRows[(currentIndex - 1 + flatRows.length) % flatRows.length];
      if (prev) setActiveKey(prev.key);
    } else if (event.key === "Enter") {
      event.preventDefault();
      const target = flatRows[currentIndex];
      if (target) selectResult(target.result, target.group);
    }
  };

  return (
    <>
      <Button
        type="button"
        variant="outline"
        size="sm"
        aria-label="Search Studio (Command K)"
        data-testid="header-search-trigger"
        onClick={() => setOpen(true)}
        className="hidden h-9 w-56 justify-start gap-2 border-border bg-muted/40 px-3 font-normal text-muted-foreground hover:border-primary hover:bg-card hover:text-foreground sm:inline-flex"
      >
        <Search className="size-3.5 shrink-0 text-primary" aria-hidden="true" />
        <span className="truncate text-xs">Search</span>
        <SearchModalShortcut>⌘K</SearchModalShortcut>
      </Button>
      <Button
        type="button"
        variant="ghost"
        size="icon"
        aria-label="Search Studio (Command K)"
        onClick={() => setOpen(true)}
        className="size-9 sm:hidden"
      >
        <Search className="size-4 text-primary" aria-hidden="true" />
      </Button>

      <SearchModal
        open={open}
        onOpenChange={handleOpenChange}
        title="Search Vitryc Studio"
        description="Search recorded cases, executions, or jump to any Studio page."
      >
        <SearchModalInput
          value={query}
          onChange={(next) => {
            setQuery(next);
            setActiveKey(null);
          }}
          onKeyDown={handleKeyDown}
          placeholder="Search cases, runs, or jump to a Studio page…"
          ariaLabel="Search Studio"
        />
        <SearchModalTags
          tags={tags}
          active={scope}
          onToggle={(id) => {
            setScope((prev) => (prev === id ? null : id));
            setActiveKey(null);
          }}
        />
        {flatRows.length === 0 ? (
          <SearchModalEmpty
            title="No matching results"
            description={`Nothing in Studio matched “${query}”. Try another term or clear the scope filter.`}
          />
        ) : (
          <SearchModalGroups
            groups={groups}
            activeKey={effectiveActiveKey}
            onHover={setActiveKey}
            onSelect={selectResult}
          />
        )}
      </SearchModal>
    </>
  );
}
