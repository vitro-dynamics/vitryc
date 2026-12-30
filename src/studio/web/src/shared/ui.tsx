import { useEffect, useRef, useState, type ReactNode } from "react";
import type { Resource } from "../workspace/hooks";
import { ago, dispositionLabel, statusLabel } from "./format";
import type { Disposition, Status } from "../client/types";
import { UiBadge } from "../components/ui/badge";
import { Button } from "../components/ui/button";

import {
  Activity,
  Check,
  ChevronLeft,
  ChevronRight,
  CircleHelp,
  CodeXml,
  Copy as CopyIcon,
  Database,
  Download,
  ExternalLink,
  FlaskConical,
  GitBranch,
  LayoutDashboard,
  Link2,
  List,
  LogOut,
  Menu,
  Moon,
  Search,
  Sun,
  TriangleAlert,
  Upload,
  X,
} from "lucide-react";

const icons = {
  overview: LayoutDashboard,
  devtools: GitBranch,
  neural: FlaskConical,
  cases: List,
  activity: Activity,
  import: Upload,
  export: Download,
  connect: CodeXml,
  database: Database,
  search: Search,
  dark: Moon,
  light: Sun,
  exit: LogOut,
  out: ExternalLink,
  menu: Menu,
  close: X,
  copy: CopyIcon,
  link: Link2,
  back: ChevronLeft,
  next: ChevronRight,
  clear: Check,
  ok: Check,
  unknown: CircleHelp,
  violation: TriangleAlert,
  error: X,
};
export type IconName = keyof typeof icons;
export function Icon({ name }: { name: IconName }) {
  const Glyph = icons[name];
  return <Glyph className="icon" aria-hidden="true" focusable="false" />;
}

export const Logo = () => (
  <svg className="logo" viewBox="0 0 36 36" aria-hidden="true">
    <defs>
      <pattern id="mesh" width="4" height="4" patternUnits="userSpaceOnUse">
        <circle cx="2" cy="2" r=".8" fill="#67645c" />
      </pattern>
    </defs>
    <rect width="36" height="36" fill="#0e0e0e" />
    <rect x="4" y="4" width="28" height="28" fill="url(#mesh)" />
    <path
      d="M6 10L18 26 30 10M10 10L18 21 26 10"
      fill="none"
      stroke="#ff5900"
      strokeWidth="2.3"
      strokeDasharray="2 2.8"
    />
  </svg>
);

export const Badge = ({ status }: { status: Status }) => (
  <UiBadge variant={status}>
    <Icon name={status} />
    {statusLabel[status]}
  </UiBadge>
);
export const Decision = ({ value }: { value: Disposition }) => (
  <span className={`decision ${value}`}>{dispositionLabel[value]}</span>
);

export const Time = ({ stamp }: { stamp: string }) => (
  <time dateTime={stamp} title={stamp}>
    {ago(stamp)}
  </time>
);

export function Empty({
  title,
  children,
  icon = "cases",
  action,
}: {
  title: string;
  children: ReactNode;
  icon?: IconName;
  action?: ReactNode;
}) {
  return (
    <div className="empty">
      <Icon name={icon} />
      <h3>{title}</h3>
      <p>{children}</p>
      {action}
    </div>
  );
}

export const Notice = ({
  tone = "warn",
  children,
  action,
}: {
  tone?: "warn" | "bad" | "good";
  children: ReactNode;
  action?: ReactNode;
}) => (
  <div className={`notice ${tone}`} role={tone === "bad" ? "alert" : "status"}>
    <div>{children}</div>
    {action}
  </div>
);

/** Shows a skeleton, a retryable failure, or the data with a warning when a refresh failed. */
export function Load<T>({
  from,
  what,
  children,
}: {
  from: Resource<T>;
  what: string;
  children: (data: T) => ReactNode;
}) {
  const retry = (
    <Button onClick={from.retry}>
      Try again
    </Button>
  );
  if (from.data === null)
    return from.error ? (
      <Empty title={`Couldn’t load ${what}`} icon="violation" action={retry}>
        {from.error.message}
      </Empty>
    ) : (
      <div className="skeleton" role="status" aria-label={`Loading ${what}`}>
        <i />
        <i />
        <i />
        <i />
      </div>
    );
  return (
    <>
      {from.error && (
        <Notice action={retry}>
          Showing the last loaded data. {from.error.message}
        </Notice>
      )}
      {children(from.data)}
    </>
  );
}

export function Copy({ value, label }: { value: string; label: string }) {
  const [state, setState] = useState<"" | "Copied" | "Select to copy">("");
  const timer = useRef(0);
  useEffect(() => () => window.clearTimeout(timer.current), []);
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(value);
      setState("Copied");
    } catch {
      setState("Select to copy");
    }
    window.clearTimeout(timer.current);
    timer.current = window.setTimeout(() => setState(""), 2000);
  };
  return (
    <button
      className="copy"
      onClick={() => void copy()}
      aria-label={`Copy ${label}`}
      title={`Copy ${label}`}
    >
      <Icon name={state === "Copied" ? "clear" : "copy"} />
      <span role="status">{state}</span>
    </button>
  );
}
export const Pin = ({ value, label }: { value: string; label: string }) => (
  <span className="pin">
    <code>{value}</code>
    <Copy value={value} label={label} />
  </span>
);

/** Copies the live shareable URL-as-state link (never includes auth tokens). */
export function ShareLinkButton({
  label = "Share link",
  onCopied,
}: {
  label?: string;
  onCopied?: (url: string) => void;
}) {
  const [copied, setCopied] = useState(false);
  const timer = useRef(0);
  useEffect(() => () => window.clearTimeout(timer.current), []);
  const share = async () => {
    const url = window.location.href;
    try {
      await navigator.clipboard.writeText(url);
      setCopied(true);
      onCopied?.(url);
    } catch {
      onCopied?.(url);
    }
    window.clearTimeout(timer.current);
    timer.current = window.setTimeout(() => setCopied(false), 2200);
  };
  return (
    <Button
      size="sm"
      onClick={() => void share()}
      aria-label={copied ? "Link copied" : label}
      title="Copy a direct link to this exact view, filter, or step"
    >
      <Icon name={copied ? "clear" : "link"} />
      {copied ? "Link copied" : label}
    </Button>
  );
}
