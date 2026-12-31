import { FolderKanban, GitPullRequest, Search as SearchIcon, ShieldCheck } from "lucide-react";
import { useEffect, useRef, useState, type KeyboardEvent } from "react";
import { PageHeader, PageShell, StudioTabsList } from "@/components/page-shell";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import {
  InputGroup,
  InputGroupAddon,
  InputGroupInput,
} from "@/components/ui/input-group";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Tabs, TabsTrigger } from "@/components/ui/tabs";
import { everything, kindLabel, matches, plural, type Filter } from "../shared/format";
import { filterToSearch, href, useStudioNavigate } from "../workspace/hooks";
import type { Item } from "../client/types";
import { Badge, Decision, Empty, Icon, Load, ShareLinkButton, Time } from "../shared/ui";
import { useWorkspace } from "../workspace/context";

export const CaseRows = ({ items }: { items: Item[] }) => {
  const { project, drafts } = useWorkspace();
  return (
    <ul className="rows">
      {items.map((item) => (
        <li key={item.id}>
          <a href={href(project.id, "case", item.id)}>
            <Badge status={item.status} />
            <span className="name">
              <strong>{item.title}</strong>
              <span className="mono">
                {kindLabel[item.kind]} · {item.run}
              </span>
            </span>
            <span className="source mono" title={`Source: ${item.source}`}>
              {item.source}
            </span>
            <span className="tags">
              <Decision value={item.disposition} />
              <span className="mono">
                {drafts.get(`${project.id}/${item.id}`)?.note.trim()
                  ? "Unsent note"
                  : item.version
                    ? plural(item.version, "note")
                    : "No notes"}
              </span>
            </span>
            <Time stamp={item.updated} />
          </a>
        </li>
      ))}
    </ul>
  );
};

export function CasesView() {
  const { overview, filter, setFilter, notify } = useWorkspace();
  const change = (next: Partial<Filter>) => setFilter({ ...filter, ...next });
  return (
    <PageShell>
      <PageHeader
        eyebrow="Decisions and runs"
        title="Cases"
        description="Policy playbacks, captured agent runs, and synced GitHub Actions checks."
        actions={
          <ShareLinkButton
            onCopied={() =>
              notify("Shareable queue link copied (filters encoded in URL).")
            }
          />
        }
      />
      <Tabs
        value={filter.kind}
        onValueChange={(kind) =>
          change({ kind: kind as Filter["kind"], status: "all" })
        }
        className="w-full gap-6"
      >
        <StudioTabsList label="Case type">
          <TabsTrigger value="all">
            <FolderKanban size={14} aria-hidden="true" />
            All
          </TabsTrigger>
          <TabsTrigger value="playback">
            <ShieldCheck size={14} aria-hidden="true" />
            Policy playbacks
          </TabsTrigger>
          <TabsTrigger value="capture">
            <GitPullRequest size={14} aria-hidden="true" />
            Captured runs
          </TabsTrigger>
        </StudioTabsList>
      </Tabs>
      <Load from={overview} what="cases">
        {({ items }) => {
          const shown = items.filter((item) => matches(item, filter));
          const filtered = Object.entries(filter).some(
            ([key, value]) => value !== everything[key as keyof Filter],
          );
          return (
            <Card className="gap-0 py-0">
              <CardContent className="p-0">
                <div className="flex flex-wrap items-center gap-3 border-b border-border p-4">
                  <div className="min-w-[220px] flex-1">
                    <InputGroup>
                      <InputGroupAddon align="inline-start">
                        <SearchIcon size={14} aria-hidden="true" />
                      </InputGroupAddon>
                      <InputGroupInput
                        type="search"
                        aria-label="Filter by text"
                        value={filter.query}
                        placeholder="Filter by title, run or source"
                        onChange={(event) => change({ query: event.target.value })}
                      />
                    </InputGroup>
                  </div>
                  <div className="w-44">
                    <Select
                      value={filter.status}
                      onValueChange={(value) =>
                        change({ status: value as Filter["status"] })
                      }
                    >
                      <SelectTrigger className="w-full text-xs" aria-label="Finding">
                        <SelectValue placeholder="Any finding" />
                      </SelectTrigger>
                      <SelectContent>
                        <SelectItem value="all">Any finding</SelectItem>
                        <SelectItem value="attention">Needs attention</SelectItem>
                        {filter.kind !== "capture" && (
                          <>
                            <SelectItem value="violation">Violation</SelectItem>
                            <SelectItem value="unknown">Unknown</SelectItem>
                            <SelectItem value="clear">Clear</SelectItem>
                          </>
                        )}
                        {filter.kind !== "playback" && (
                          <>
                            <SelectItem value="error">Run error</SelectItem>
                            <SelectItem value="ok">Run ok</SelectItem>
                          </>
                        )}
                      </SelectContent>
                    </Select>
                  </div>
                  <div className="w-44">
                    <Select
                      value={filter.disposition}
                      onValueChange={(value) =>
                        change({ disposition: value as Filter["disposition"] })
                      }
                    >
                      <SelectTrigger className="w-full text-xs" aria-label="Disposition">
                        <SelectValue placeholder="Any disposition" />
                      </SelectTrigger>
                      <SelectContent>
                        <SelectItem value="all">Any disposition</SelectItem>
                        <SelectItem value="open">Open</SelectItem>
                        <SelectItem value="escalate">Escalated</SelectItem>
                        <SelectItem value="resolved">Resolved</SelectItem>
                      </SelectContent>
                    </Select>
                  </div>
                  {filtered && (
                    <Button
                      type="button"
                      variant="outline"
                      onClick={() => setFilter(everything)}
                    >
                      Clear filters
                    </Button>
                  )}
                </div>
                <div className="tally">
                  <span role="status">
                    {filtered
                      ? `${shown.length} of ${plural(items.length, "case")}`
                      : plural(items.length, "case")}
                  </span>
                  <span>Newest activity first</span>
                </div>
                {shown.length ? (
                  <CaseRows items={shown} />
                ) : items.length ? (
                  <Empty title="No matching cases" icon="search">
                    Try fewer words or clear the filters.
                  </Empty>
                ) : (
                  <Empty title="No cases yet">
                    Imported playbacks and captured runs will be listed here.
                  </Empty>
                )}
              </CardContent>
            </Card>
          );
        }}
      </Load>
    </PageShell>
  );
}

/** Jump to a case from anywhere. Enter without a choice opens the filtered list. */
export function Search({ items }: { items: Item[] }) {
  const { project } = useWorkspace();
  const navigate = useStudioNavigate();
  const [query, setQuery] = useState("");
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(-1);
  const input = useRef<HTMLInputElement>(null);
  useEffect(() => {
    const focus = (event: globalThis.KeyboardEvent) => {
      const target = event.target;
      const typing =
        target instanceof HTMLElement &&
        target.closest("input, textarea, select, [contenteditable]");
      if (
        (event.key === "/" && !typing && !event.ctrlKey && !event.metaKey) ||
        (event.key.toLowerCase() === "k" && (event.ctrlKey || event.metaKey))
      ) {
        event.preventDefault();
        input.current?.focus();
        input.current?.select();
      }
    };
    window.addEventListener("keydown", focus);
    return () => window.removeEventListener("keydown", focus);
  }, []);
  const found = query.trim()
    ? items.filter((item) => matches(item, { ...everything, query }))
    : [];
  const hits = found.slice(0, 7);
  const show = open && query.trim() !== "";
  const go = (item?: Item) => {
    if (item) navigate.go(project.id, "case", item.id);
    else {
      navigate.go(
        project.id,
        "cases",
        "",
        filterToSearch({ ...everything, query: query.trim() }),
      );
    }
    setOpen(false);
    setQuery("");
    setActive(-1);
    input.current?.blur();
  };
  const keys = (event: KeyboardEvent) => {
    if (event.key === "Escape") {
      setOpen(false);
      setActive(-1);
    } else if (!show || event.nativeEvent.isComposing) return;
    else if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      const size = hits.length + 1;
      const step = event.key === "ArrowDown" ? 1 : -1;
      setActive(((active + 1 + step + size) % size) - 1);
    } else if (event.key === "Enter") {
      event.preventDefault();
      go(hits[active]);
    }
  };
  return (
    <div className="search">
      <Icon name="search" />
      <input
        ref={input}
        type="search"
        role="combobox"
        aria-label="Search cases"
        aria-expanded={show}
        aria-controls="search-hits"
        aria-autocomplete="list"
        aria-activedescendant={
          show && active >= 0 ? `hit-${active}` : undefined
        }
        placeholder="Search cases"
        value={query}
        onChange={(event) => {
          setQuery(event.target.value);
          setActive(-1);
          setOpen(true);
        }}
        onFocus={() => setOpen(true)}
        onBlur={() => setOpen(false)}
        onKeyDown={keys}
      />
      <kbd aria-hidden="true">/</kbd>
      {show && (
        // Keep focus in the input so blur does not close the list before the click lands.
        <div className="hits" onMouseDown={(event) => event.preventDefault()}>
          <ul id="search-hits" role="listbox" aria-label="Matching cases">
            {hits.map((item, index) => (
              <li
                key={item.id}
                id={`hit-${index}`}
                role="option"
                aria-selected={index === active}
                onClick={() => go(item)}
              >
                <i className={`dot ${item.status}`} aria-hidden="true" />
                <span>
                  <b>{item.title}</b>
                  <span className="mono">{item.run}</span>
                </span>
              </li>
            ))}
          </ul>
          <p>
            {found.length ? (
              <button tabIndex={-1} onClick={() => go()}>
                Show {plural(found.length, "match", "matches")} in Cases
              </button>
            ) : (
              "No matching cases"
            )}
          </p>
        </div>
      )}
    </div>
  );
}
