import type { ReactNode } from "react";
import { TabsList } from "@/components/ui/tabs";
import { cn } from "@/lib/utils";

/**
 * Unified page shell ensuring consistent vertical rhythm (`space-y-6`) across
 * every view in Vitryc Studio.
 */
export function PageShell({
  className,
  children,
}: {
  className?: string;
  children: ReactNode;
}) {
  return <div className={cn("space-y-6", className)}>{children}</div>;
}

/**
 * Unified page header: Signal Orange eyebrow, H1 title, concise 1-line
 * description, and right-aligned actions on the 36px (h-9) control scale.
 */
export function PageHeader({
  eyebrow,
  title,
  description,
  actions,
}: {
  eyebrow: string;
  title: string;
  description: ReactNode;
  actions?: ReactNode;
}) {
  return (
    <header className="flex flex-wrap items-end justify-between gap-4">
      <div className="min-w-0 space-y-1">
        <p className="label">{eyebrow}</p>
        <h1 className="text-2xl font-semibold tracking-tight text-foreground sm:text-3xl">
          {title}
        </h1>
        <p className="text-sm text-muted-foreground">{description}</p>
      </div>
      {actions ? (
        <div className="flex flex-wrap items-center gap-2">{actions}</div>
      ) : null}
    </header>
  );
}

/**
 * Unified Studio underline tab bar (thick 3px Signal Orange active indicator)
 * shared by Controlled Experiments, Neural Lab, Database, and Connect.
 */
export function StudioTabsList({
  label,
  className,
  children,
}: {
  label: string;
  className?: string;
  children: ReactNode;
}) {
  return (
    <TabsList
      variant="line"
      aria-label={label}
      className={cn(
        "h-auto w-full justify-start overflow-x-auto border-b border-border pb-0",
        className,
      )}
    >
      {children}
    </TabsList>
  );
}
