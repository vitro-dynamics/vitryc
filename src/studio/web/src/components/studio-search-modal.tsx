import {
  Activity,
  BrainCircuit,
  CornerDownLeft,
  Database,
  FolderKanban,
  LayoutDashboard,
  Plug,
  Search,
  Terminal,
  Upload,
} from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import type { Item } from "../client/types";
import { kindLabel } from "../shared/format";
import { useStudioNavigate, type View } from "../workspace/hooks";

type SearchHit =
  | {
      kind: "view";
      id: string;
      title: string;
      subtitle: string;
      view: Exclude<View, "case">;
      icon: typeof LayoutDashboard;
    }
  | {
      kind: "case";
      id: string;
      title: string;
      subtitle: string;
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
  const [selected, setSelected] = useState(0);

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
          ["INPUT", "TEXTAREA", "SELECT"].includes(event.target.tagName)
        )
      ) {
        event.preventDefault();
        setOpen(true);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  const navHits = useMemo<SearchHit[]>(() => {
    const candidates: Array<Extract<SearchHit, { kind: "view" }>> = [
      {
        kind: "view",
        id: "nav-overview",
        title: "Overview",
        subtitle: "Workspace verdict summary and recent activity",
        view: "overview",
        icon: LayoutDashboard,
      },
      {
        kind: "view",
        id: "nav-devtools",
        title: "DevTools",
        subtitle: "Controlled experiments, 0-write replay & Auto-Localize",
        view: "devtools",
        icon: Terminal,
      },
      ...(openWeightConnected
        ? [
            {
              kind: "view" as const,
              id: "nav-neural",
              title: "Neural Lab",
              subtitle: "Open-weight interpretability canvas & patching",
              view: "neural" as const,
              icon: BrainCircuit,
            },
          ]
        : []),
      {
        kind: "view",
        id: "nav-cases",
        title: "Cases",
        subtitle: "Policy playbacks and captured agent runs",
        view: "cases",
        icon: FolderKanban,
      },
      {
        kind: "view",
        id: "nav-activity",
        title: "Activity",
        subtitle: "Timeline of imports, notes, and dispositions",
        view: "activity",
        icon: Activity,
      },
      {
        kind: "view",
        id: "nav-import",
        title: "Import",
        subtitle: "Upload JSON captures or policy playback files",
        view: "import",
        icon: Upload,
      },
      {
        kind: "view",
        id: "nav-database",
        title: "Database",
        subtitle: "PostgreSQL 17 storage, Electric sync & DSN tester",
        view: "database",
        icon: Database,
      },
      {
        kind: "view",
        id: "nav-connect",
        title: "Connect",
        subtitle: "GitHub App CI, open-weight models, API keys, billing & team",
        view: "connect",
        icon: Plug,
      },
    ];
    return candidates.filter((c) => allowed[c.view]);
  }, [allowed, openWeightConnected]);

  const results = useMemo<SearchHit[]>(() => {
    const q = query.trim().toLowerCase();
    const matchedViews = q
      ? navHits.filter(
          (v) =>
            v.title.toLowerCase().includes(q) ||
            v.subtitle.toLowerCase().includes(q),
        )
      : navHits;

    const matchedCases: SearchHit[] = items
      .filter((item) => {
        if (!q) return true;
        return (
          item.title.toLowerCase().includes(q) ||
          item.run.toLowerCase().includes(q) ||
          item.source.toLowerCase().includes(q) ||
          item.status.toLowerCase().includes(q)
        );
      })
      .slice(0, q ? 10 : 5)
      .map((item) => ({
        kind: "case",
        id: `case-${item.id}`,
        title: item.title,
        subtitle: `${kindLabel[item.kind]} · ${item.run} · ${item.source}`,
        status: item.status,
        caseId: item.id,
      }));

    return [...matchedCases, ...matchedViews];
  }, [items, navHits, query]);

  const handleOpenChange = (next: boolean) => {
    setOpen(next);
    if (!next) {
      setQuery("");
      setSelected(0);
    }
  };

  const selectHit = (hit: SearchHit) => {
    handleOpenChange(false);
    if (hit.kind === "case") {
      navigate.go(projectId, "case", hit.caseId);
    } else {
      navigate.go(projectId, hit.view);
    }
  };

  return (
    <>
      <button
        type="button"
        onClick={() => setOpen(true)}
        aria-label="Search Studio (Command K)"
        className="inline-flex h-8 w-full max-w-xs items-center justify-between gap-3 border border-border bg-card px-3 font-mono text-xs text-muted-foreground transition-colors hover:border-primary hover:text-foreground"
      >
        <span className="inline-flex min-w-0 items-center gap-2 truncate">
          <Search className="size-3.5 shrink-0 text-primary" aria-hidden="true" />
          <span className="truncate">Search cases, pages…</span>
        </span>
        <kbd className="hidden shrink-0 border border-border bg-background px-1.5 py-0.5 text-[10px] font-medium text-muted-foreground sm:inline-block">
          ⌘K
        </kbd>
      </button>

      <Dialog open={open} onOpenChange={handleOpenChange}>
        <DialogContent
          showCloseButton={false}
          className="top-[14vh] max-w-xl translate-y-0 gap-0 border-border bg-card p-0"
        >
          <DialogHeader className="sr-only">
            <DialogTitle>Search Vitryc Studio</DialogTitle>
            <DialogDescription>
              Jump to a recorded case, policy playback, or Studio section.
            </DialogDescription>
          </DialogHeader>

          <div className="flex items-center gap-2.5 border-b border-border px-4 py-3">
            <Search className="size-4 shrink-0 text-primary" aria-hidden="true" />
            <input
              type="search"
              autoFocus
              value={query}
              onChange={(event) => {
                setQuery(event.target.value);
                setSelected(0);
              }}
              onKeyDown={(event) => {
                if (event.key === "ArrowDown" && results.length > 0) {
                  event.preventDefault();
                  setSelected((i) => (i + 1) % results.length);
                } else if (event.key === "ArrowUp" && results.length > 0) {
                  event.preventDefault();
                  setSelected((i) => (i - 1 + results.length) % results.length);
                } else if (event.key === "Enter" && results[selected]) {
                  event.preventDefault();
                  selectHit(results[selected]!);
                }
              }}
              placeholder="Search cases, runs, or jump to any Studio page…"
              aria-label="Search Studio"
              className="w-full border-0 bg-transparent text-sm text-foreground outline-none placeholder:text-muted-foreground"
            />
            <kbd className="shrink-0 border border-border bg-background px-1.5 py-0.5 font-mono text-[10px] text-muted-foreground">
              ESC
            </kbd>
          </div>

          <div className="max-h-[55vh] overflow-y-auto p-2">
            {results.length === 0 ? (
              <p className="px-3 py-8 text-center font-mono text-xs text-muted-foreground">
                No matching cases or pages for &ldquo;{query}&rdquo;.
              </p>
            ) : (
              <ul role="listbox" aria-label="Search results" className="space-y-0.5">
                {results.map((hit, idx) => {
                  const active = idx === selected;
                  return (
                    <li
                      key={hit.id}
                      role="option"
                      aria-selected={active}
                    >
                      <button
                        type="button"
                        onMouseEnter={() => setSelected(idx)}
                        onClick={() => selectHit(hit)}
                        className={`flex w-full items-center justify-between gap-3 px-3 py-2.5 text-left transition-colors ${
                          active
                            ? "bg-primary/10 text-foreground shadow-[inset_3px_0_0_var(--primary)]"
                            : "text-foreground/85 hover:bg-muted"
                        }`}
                      >
                        <div className="flex min-w-0 items-center gap-2.5">
                          {hit.kind === "view" ? (
                            <hit.icon
                              className={`size-4 shrink-0 ${active ? "text-primary" : "text-muted-foreground"}`}
                              aria-hidden="true"
                            />
                          ) : (
                            <i
                              className={`dot ${hit.status} shrink-0`}
                              aria-hidden="true"
                            />
                          )}
                          <div className="min-w-0">
                            <p className="truncate text-sm font-medium">
                              {hit.title}
                            </p>
                            <p className="truncate font-mono text-[11px] text-muted-foreground">
                              {hit.subtitle}
                            </p>
                          </div>
                        </div>
                        <span className="inline-flex shrink-0 items-center gap-1.5 font-mono text-[10px] tracking-wider text-muted-foreground uppercase">
                          {hit.kind === "case" ? hit.status : "Page"}
                          {active && (
                            <CornerDownLeft
                              className="size-3 text-primary"
                              aria-hidden="true"
                            />
                          )}
                        </span>
                      </button>
                    </li>
                  );
                })}
              </ul>
            )}
          </div>

          <div className="flex items-center justify-between border-t border-border bg-muted/50 px-4 py-2 font-mono text-[10px] text-muted-foreground">
            <span>↑↓ Navigate · ↵ Open</span>
            <span>{items.length} indexed cases</span>
          </div>
        </DialogContent>
      </Dialog>
    </>
  );
}
