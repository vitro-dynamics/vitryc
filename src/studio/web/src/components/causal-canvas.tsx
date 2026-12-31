import {
  ArrowRight,
  GitBranch,
  Lock,
  Plus,
  ShieldAlert,
  ShieldCheck,
  Trash2,
} from "lucide-react";
import type { ReactNode } from "react";
import { UiBadge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { cn } from "@/lib/utils";

export interface CausalNodeItem {
  id: string;
  indexLabel: string;
  title: string;
  subtitle: string;
  lane: "primary" | "branch";
  badge?: string;
  badgeTone?: "default" | "clear" | "violation" | "unknown";
  note?: string;
  writeLocked?: boolean;
  overridden?: boolean;
  skipped?: boolean;
  active?: boolean;
  removable?: boolean;
}

export interface CausalBranchItem {
  id: string;
  label: string;
  mode: string;
  status: string;
  evidenceStatus?: string | null;
  forkFromLabel?: string | undefined;
  active?: boolean | undefined;
  href?: string | undefined;
  onSelect?: (() => void) | undefined;
}

/**
 * Shared Causal Forking Canvas used across both Controlled Experiments (DevTools)
 * and Neural Lab so intervention graphs, counterfactual branches, and step
 * inspections share one clean, DRY official-shadcn visual grammar.
 */
export function CausalCanvas({
  title,
  description,
  nodes,
  branches = [],
  writeLockBadge,
  headerActions,
  onSelectNode,
  onForkNode,
  onRemoveNode,
  emptyMessage = "No steps recorded yet.",
}: {
  title: string;
  description: ReactNode;
  nodes: CausalNodeItem[];
  branches?: CausalBranchItem[];
  writeLockBadge?: string;
  headerActions?: ReactNode;
  onSelectNode?: ((id: string) => void) | undefined;
  onForkNode?: ((id: string) => void) | undefined;
  onRemoveNode?: ((id: string) => void) | undefined;
  emptyMessage?: string;
}) {
  return (
    <Card>
      <CardHeader className="flex flex-row flex-wrap items-start justify-between gap-3 border-b border-border pb-4">
        <div className="min-w-0 space-y-1">
          <div className="flex flex-wrap items-center gap-2">
            <CardTitle>{title}</CardTitle>
            {writeLockBadge ? (
              <UiBadge variant="clear">
                <Lock size={11} aria-hidden="true" />
                {writeLockBadge}
              </UiBadge>
            ) : null}
          </div>
          <CardDescription>{description}</CardDescription>
        </div>
        {headerActions ? (
          <div className="flex flex-wrap items-center gap-2">{headerActions}</div>
        ) : null}
      </CardHeader>

      <CardContent className="space-y-4 pt-5">
        {nodes.length === 0 ? (
          <p className="text-sm text-muted-foreground">{emptyMessage}</p>
        ) : (
          <div className="overflow-x-auto pb-1">
            <div className="flex min-w-max items-stretch gap-2">
              {nodes.map((node, idx) => {
                const interactive = Boolean(onSelectNode);
                return (
                  <div key={node.id} className="flex items-center gap-2">
                    <div
                      role={interactive ? "button" : undefined}
                      tabIndex={interactive ? 0 : undefined}
                      aria-pressed={interactive ? Boolean(node.active) : undefined}
                      onClick={interactive ? () => onSelectNode?.(node.id) : undefined}
                      onKeyDown={
                        interactive
                          ? (e) => {
                              if (e.key === "Enter" || e.key === " ") {
                                e.preventDefault();
                                onSelectNode?.(node.id);
                              }
                            }
                          : undefined
                      }
                      className={cn(
                        "span-node flex w-56 shrink-0 flex-col justify-between gap-3 border bg-background p-3.5 text-left transition-colors",
                        node.active
                          ? "border-primary border-t-2 border-t-primary bg-primary/5"
                          : node.overridden
                            ? "border-border border-t-2 border-t-primary"
                            : "border-border hover:border-foreground/40",
                        node.skipped && "opacity-65",
                        interactive && "cursor-pointer",
                      )}
                    >
                      <div className="space-y-1.5">
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-mono text-[10px] font-semibold tracking-wider text-primary uppercase">
                            {node.indexLabel}
                          </span>
                          {node.writeLocked ? (
                            <span className="inline-flex items-center gap-1 font-mono text-[10px] text-muted-foreground">
                              <Lock size={10} className="text-primary" aria-hidden="true" />
                              0-write
                            </span>
                          ) : null}
                        </div>
                        <p className="truncate text-sm font-semibold text-foreground">
                          {node.title}
                        </p>
                        <p className="truncate font-mono text-[11px] text-muted-foreground">
                          {node.subtitle}
                        </p>
                      </div>

                      <div className="flex flex-wrap items-center justify-between gap-1.5 border-t border-border/70 pt-2">
                        <div className="flex flex-wrap items-center gap-1.5">
                          {node.badge ? (
                            <UiBadge variant={node.badgeTone ?? "default"}>
                              {node.badge}
                            </UiBadge>
                          ) : null}
                          {node.note ? (
                            <span className="font-mono text-[10px] font-semibold text-primary">
                              {node.note}
                            </span>
                          ) : node.overridden ? (
                            <span className="font-mono text-[10px] font-semibold text-primary">
                              {node.skipped ? "skipped" : "patched"}
                            </span>
                          ) : null}
                        </div>
                        <div className="flex items-center gap-1">
                          {onForkNode ? (
                            <Button
                              type="button"
                              variant="ghost"
                              size="xs"
                              onClick={(e) => {
                                e.stopPropagation();
                                onForkNode(node.id);
                              }}
                            >
                              <GitBranch size={11} aria-hidden="true" />
                              Fork
                            </Button>
                          ) : null}
                          {node.removable && onRemoveNode ? (
                            <Button
                              type="button"
                              variant="ghost"
                              size="xs"
                              className="text-destructive hover:bg-destructive/10 hover:text-destructive"
                              onClick={(e) => {
                                e.stopPropagation();
                                onRemoveNode(node.id);
                              }}
                            >
                              <Trash2 size={11} aria-hidden="true" />
                            </Button>
                          ) : null}
                        </div>
                      </div>
                    </div>

                    {idx < nodes.length - 1 ? (
                      <ArrowRight
                        size={14}
                        className="shrink-0 text-muted-foreground"
                        aria-hidden="true"
                      />
                    ) : null}
                  </div>
                );
              })}
            </div>
          </div>
        )}

        {branches.length > 0 ? (
          <div className="space-y-2 border-t border-border pt-4">
            <div className="flex items-center justify-between gap-2">
              <p className="font-mono text-[10px] font-semibold tracking-widest text-muted-foreground uppercase">
                Counterfactual branches ({branches.length})
              </p>
              <span className="font-mono text-[10px] text-muted-foreground">
                Click any branch to inspect &amp; compare against original
              </span>
            </div>
            <div className="flex flex-wrap gap-2">
              {branches.map((branch) => {
                const tone =
                  branch.evidenceStatus === "clear"
                    ? "clear"
                    : branch.evidenceStatus === "violation"
                      ? "violation"
                      : "default";
                const content = (
                  <>
                    <GitBranch
                      size={12}
                      className={branch.active ? "text-primary-foreground" : "text-primary"}
                      aria-hidden="true"
                    />
                    <span className="max-w-[180px] truncate">{branch.label}</span>
                    {branch.forkFromLabel ? (
                      <span className="font-mono text-[10px] opacity-75">
                        @{branch.forkFromLabel}
                      </span>
                    ) : null}
                    {branch.evidenceStatus === "clear" ? (
                      <ShieldCheck size={12} aria-hidden="true" />
                    ) : branch.evidenceStatus === "violation" ? (
                      <ShieldAlert size={12} aria-hidden="true" />
                    ) : null}
                    {!branch.active && (
                      <UiBadge variant={tone}>{branch.evidenceStatus || branch.mode}</UiBadge>
                    )}
                  </>
                );
                if (branch.href) {
                  return (
                    <Button
                      key={branch.id}
                      asChild
                      variant={branch.active ? "default" : "outline"}
                      className="gap-1.5"
                    >
                      <a href={branch.href}>{content}</a>
                    </Button>
                  );
                }
                return (
                  <Button
                    key={branch.id}
                    type="button"
                    variant={branch.active ? "default" : "outline"}
                    className="gap-1.5"
                    onClick={branch.onSelect}
                  >
                    {content}
                  </Button>
                );
              })}
            </div>
          </div>
        ) : null}
      </CardContent>
    </Card>
  );
}

export { Plus };
