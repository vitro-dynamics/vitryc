import { useEffect, useRef, useState, type KeyboardEvent } from "react";
import { PageHeader, PageShell } from "@/components/page-shell";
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
  const kinds = [
    ["all", "All"],
    ["playback", "Policy playbacks"],
    ["capture", "Captured runs"],
  ] as const;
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
      <Load from={overview} what="cases">
        {({ items }) => {
          const shown = items.filter((item) => matches(item, filter));
          const filtered = Object.entries(filter).some(
            ([key, value]) => value !== everything[key as keyof Filter],
          );
          return (
            <section className="panel">
              <div className="filters">
                <div className="segments" role="group" aria-label="Case type">
                  {kinds.map(([kind, label]) => (
                    <button
                      key={kind}
                      aria-pressed={filter.kind === kind}
                      onClick={() => change({ kind, status: "all" })}
                    >
                      {label}
                    </button>
                  ))}
                </div>
                <label>
                  <span className="sr">Filter by text</span>
                  <input
                    type="search"
                    value={filter.query}
                    placeholder="Filter by title, run or source"
                    onChange={(event) => change({ query: event.target.value })}
                  />
                </label>
                <label>
                  <span className="sr">Finding</span>
                  <select
                    value={filter.status}
                    onChange={(event) =>
                      change({ status: event.target.value as Filter["status"] })
                    }
                  >
                    <option value="all">Any finding</option>
                    <option value="attention">Needs attention</option>
                    {filter.kind !== "capture" && (
                      <optgroup label="Policy">
                        <option value="violation">Violation</option>
                        <option value="unknown">Unknown</option>
                        <option value="clear">Clear</option>
                      </optgroup>
                    )}
                    {filter.kind !== "playback" && (
                      <optgroup label="Run">
                        <option value="error">Run error</option>
                        <option value="ok">Run ok</option>
                      </optgroup>
                    )}
                  </select>
                </label>
                <label>
                  <span className="sr">Disposition</span>
                  <select
                    value={filter.disposition}
                    onChange={(event) =>
                      change({
                        disposition: event.target
                          .value as Filter["disposition"],
                      })
                    }
                  >
                    <option value="all">Any disposition</option>
                    <option value="open">Open</option>
                    <option value="escalate">Escalated</option>
                    <option value="resolved">Resolved</option>
                  </select>
                </label>
              </div>
              <div className="tally">
                <span role="status">
                  {filtered
                    ? `${shown.length} of ${plural(items.length, "case")}`
                    : plural(items.length, "case")}
                </span>
                {filtered && (
                  <button
                    className="more"
                    onClick={() => setFilter(everything)}
                  >
                    Clear filters
                  </button>
                )}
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
            </section>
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
