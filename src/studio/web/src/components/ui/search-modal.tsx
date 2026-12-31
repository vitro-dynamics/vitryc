import { Search, SearchX } from "lucide-react";
import { Dialog as DialogPrimitive } from "radix-ui";
import * as React from "react";
import { cn } from "@/lib/utils";
import { UiBadge } from "./badge";
import { Button } from "./button";

/**
 * Sede-style SearchModal kit adapted to Vitro Dynamics Signal Orange tokens.
 * Blurred scrim, floating glass command panel near top, "I'm looking for…" scope tags,
 * grouped results with counts, leading icon tiles, recent picks, and keyboard navigation.
 */
const MOD =
  typeof navigator !== "undefined" && /Mac|iPhone|iPad/.test(navigator.userAgent)
    ? "⌘"
    : "Ctrl ";

export interface SearchTag {
  id: string;
  label: string;
  icon?: React.ReactNode;
}

export interface SearchResult {
  id: string;
  title: React.ReactNode;
  meta?: React.ReactNode;
  leading?: React.ReactNode;
  chip?: React.ReactNode;
  trailing?: React.ReactNode;
  shortcut?: string | undefined;
}

export interface SearchResultGroup {
  id: string;
  heading: string;
  results: readonly SearchResult[];
}

export interface RecentSearch {
  id: string;
  group: string;
  title: string;
  meta?: string | null;
}

interface SearchModalProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  title?: string;
  description?: string;
  onKeyDown?: React.KeyboardEventHandler<HTMLDivElement>;
  className?: string;
  children: React.ReactNode;
}

export function SearchModal({
  open,
  onOpenChange,
  title = "Search",
  description = "Type to search. Arrow keys move, Enter opens, Escape closes.",
  onKeyDown,
  className,
  children,
}: SearchModalProps) {
  return (
    <DialogPrimitive.Root open={open} onOpenChange={onOpenChange}>
      <DialogPrimitive.Portal>
        <DialogPrimitive.Overlay className="fixed inset-0 z-50 bg-black/40 backdrop-blur-sm duration-200 data-[state=open]:animate-in data-[state=closed]:animate-out data-[state=closed]:fade-out-0 data-[state=open]:fade-in-0 motion-reduce:animate-none dark:bg-black/60" />
        <DialogPrimitive.Content
          data-testid="search-modal"
          onKeyDown={(event) => {
            onKeyDown?.(event);
            if (event.defaultPrevented || !(event.metaKey || event.ctrlKey)) {
              return;
            }
            const hit = event.currentTarget.querySelector<HTMLElement>(
              `[data-shortcut="${event.key.toUpperCase()}"]`,
            );
            if (hit && event.key.length === 1) {
              event.preventDefault();
              hit.click();
            }
          }}
          className={cn(
            "fixed inset-x-4 top-16 z-50 mx-auto flex max-h-[calc(100dvh-6rem)] max-w-xl flex-col overflow-hidden border border-border bg-popover/92 text-popover-foreground shadow-2xl backdrop-blur-xl duration-200 ease-out data-[state=open]:animate-in data-[state=closed]:animate-out data-[state=closed]:fade-out-0 data-[state=open]:fade-in-0 data-[state=closed]:zoom-out-95 data-[state=open]:zoom-in-95 motion-reduce:animate-none sm:top-24",
            className,
          )}
        >
          <DialogPrimitive.Title className="sr-only">{title}</DialogPrimitive.Title>
          <DialogPrimitive.Description className="sr-only">
            {description}
          </DialogPrimitive.Description>
          {children}
        </DialogPrimitive.Content>
      </DialogPrimitive.Portal>
    </DialogPrimitive.Root>
  );
}

export function SearchModalShortcut({
  className,
  ...props
}: React.HTMLAttributes<HTMLElement>) {
  return (
    <kbd
      className={cn(
        "ml-auto inline-flex shrink-0 items-center bg-muted px-1.5 py-0.5 font-mono text-[11px] font-medium text-muted-foreground ring-1 ring-inset ring-border",
        className,
      )}
      {...props}
    />
  );
}

export function SearchModalInput({
  value,
  onChange,
  onKeyDown,
  placeholder = "Search…",
  ariaLabel = "Search",
}: {
  value: string;
  onChange: (value: string) => void;
  onKeyDown?: React.KeyboardEventHandler<HTMLInputElement>;
  placeholder?: string;
  ariaLabel?: string;
}) {
  const inputRef = React.useRef<HTMLInputElement>(null);
  React.useEffect(() => {
    inputRef.current?.focus();
  }, []);
  return (
    <div className="flex items-center gap-2 border-b border-border px-4 py-3">
      <Search aria-hidden="true" className="size-4 shrink-0 text-primary" />
      <input
        ref={inputRef}
        data-slot="search-input"
        type="search"
        value={value}
        onChange={(e) => onChange(e.target.value)}
        onKeyDown={onKeyDown}
        placeholder={placeholder}
        aria-label={ariaLabel}
        className="min-h-9 min-w-0 flex-1 bg-transparent text-sm text-foreground outline-none placeholder:text-muted-foreground"
      />
      <SearchModalShortcut aria-hidden="true">{MOD}K</SearchModalShortcut>
    </div>
  );
}

export function SearchModalTags({
  tags,
  active,
  onToggle,
  label = "I’m looking for…",
}: {
  tags: readonly SearchTag[];
  active: string | null;
  onToggle: (id: string) => void;
  label?: string;
}) {
  if (tags.length === 0) return null;
  return (
    <div className="border-b border-border px-4 py-2.5">
      <span className="text-xs text-muted-foreground">{label}</span>
      <fieldset className="mt-2 flex flex-wrap items-center gap-1.5 border-0 p-0" aria-label={label}>
        {tags.map((tag) => {
          const on = tag.id === active;
          return (
            <Button
              key={tag.id}
              type="button"
              size="xs"
              variant={on ? "default" : "outline"}
              aria-pressed={on}
              data-testid={`search-tag-${tag.id}`}
              onClick={() => onToggle(tag.id)}
              className={cn(
                "h-9 gap-1.5 px-3 text-xs",
                on
                  ? "border-primary bg-primary text-primary-foreground hover:bg-primary/90"
                  : "border-border bg-card text-foreground hover:border-primary/60 hover:bg-primary/10",
              )}
            >
              {tag.icon}
              {tag.label}
            </Button>
          );
        })}
      </fieldset>
    </div>
  );
}

export function SearchModalHeading({ label, count }: { label: string; count: number }) {
  return (
    <div className="flex items-center px-2.5 pt-2 pb-1 text-xs font-medium text-muted-foreground">
      <span>{label}</span>
      <span className="ml-1.5 font-mono text-foreground tabular-nums">{count}</span>
    </div>
  );
}

export function SearchModalGroups({
  groups,
  activeKey,
  onHover,
  onSelect,
}: {
  groups: readonly SearchResultGroup[];
  activeKey: string | null;
  onHover: (key: string) => void;
  onSelect: (result: SearchResult, group: SearchResultGroup) => void;
}) {
  const nonEmpty = groups.filter((g) => g.results.length > 0);
  return (
    <div role="listbox" aria-label="Search results" className="min-h-0 flex-1 overflow-y-auto px-1.5 pb-1.5">
      {nonEmpty.map((group, groupIndex) => (
        <div
          key={group.id}
          className={cn("py-1", groupIndex > 0 && "border-t border-border")}
        >
          <SearchModalHeading label={group.heading} count={group.results.length} />
          <div className="space-y-0.5">
            {group.results.map((result) => {
              const rowKey = `${group.id}:${result.id}`;
              const isSelected = activeKey === rowKey;
              return (
                <div key={rowKey} role="option" aria-selected={isSelected}>
                  <button
                    type="button"
                    data-shortcut={result.shortcut?.toUpperCase()}
                    onMouseEnter={() => onHover(rowKey)}
                    onClick={() => onSelect(result, group)}
                    className={cn(
                      "group flex w-full items-center gap-2.5 px-2.5 py-2 text-left transition-colors outline-none",
                      isSelected
                        ? "bg-primary/15 text-foreground shadow-[inset_3px_0_0_var(--primary)]"
                        : "text-foreground/90 hover:bg-primary/10",
                    )}
                  >
                    {result.leading ? (
                      <span
                        className={cn(
                          "flex size-8 shrink-0 items-center justify-center text-xs font-semibold transition-colors",
                          isSelected
                            ? "bg-primary text-primary-foreground"
                            : "bg-muted text-muted-foreground",
                        )}
                      >
                        {result.leading}
                      </span>
                    ) : null}
                    <span className="flex min-w-0 flex-1 flex-col">
                      <span className="flex items-center gap-1.5 truncate text-sm font-medium">
                        <span className="truncate">{result.title}</span>
                        {result.chip ? (
                          <UiBadge
                            variant="default"
                            className="shrink-0 px-1.5 py-0 font-mono text-[10px] uppercase"
                          >
                            {result.chip}
                          </UiBadge>
                        ) : null}
                      </span>
                      {result.meta ? (
                        <span className="truncate text-xs text-muted-foreground">
                          {result.meta}
                        </span>
                      ) : null}
                    </span>
                    {result.trailing ? (
                      <span className="ml-auto shrink-0 font-mono text-[11px] text-muted-foreground tabular-nums">
                        {result.trailing}
                      </span>
                    ) : null}
                    {result.shortcut ? (
                      <SearchModalShortcut>{`${MOD}${result.shortcut.toUpperCase()}`}</SearchModalShortcut>
                    ) : null}
                  </button>
                </div>
              );
            })}
          </div>
        </div>
      ))}
    </div>
  );
}

export function SearchModalEmpty({
  title,
  description,
}: {
  title: string;
  description?: string;
}) {
  return (
    <div className="flex flex-col items-center justify-center gap-2 px-4 py-10 text-center">
      <SearchX className="size-5 text-primary" aria-hidden="true" />
      <p className="text-sm font-medium text-foreground">{title}</p>
      {description ? (
        <p className="max-w-xs text-xs text-muted-foreground">{description}</p>
      ) : null}
    </div>
  );
}

function isRecentSearch(value: unknown): value is RecentSearch {
  return (
    typeof value === "object" &&
    value !== null &&
    "id" in value &&
    typeof value.id === "string" &&
    "group" in value &&
    typeof value.group === "string" &&
    "title" in value &&
    typeof value.title === "string"
  );
}

export function useRecentSearches(
  storageKey: string | null,
  max = 5,
): [readonly RecentSearch[], (row: RecentSearch) => void] {
  const read = React.useCallback((): RecentSearch[] => {
    if (!storageKey || typeof window === "undefined") return [];
    try {
      const parsed: unknown = JSON.parse(window.localStorage.getItem(storageKey) ?? "[]");
      return Array.isArray(parsed) ? parsed.filter(isRecentSearch).slice(0, max) : [];
    } catch {
      return [];
    }
  }, [storageKey, max]);

  const [rows, setRows] = React.useState<RecentSearch[]>(read);
  React.useEffect(() => setRows(read()), [read]);

  const remember = React.useCallback(
    (row: RecentSearch) =>
      setRows((prev) => {
        const next = [row, ...prev.filter((entry) => entry.id !== row.id)].slice(0, max);
        try {
          if (storageKey) window.localStorage.setItem(storageKey, JSON.stringify(next));
        } catch {
          // Ignore storage quota or private-mode failures.
        }
        return next;
      }),
    [storageKey, max],
  );

  return [rows, remember];
}
