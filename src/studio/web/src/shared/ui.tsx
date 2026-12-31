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

const MARK_ON_V = (r: number, c: number) =>
  Math.abs(c - r * 0.5) < 0.76 || Math.abs(c - (6 - r * 0.5)) < 0.76;
const MARK_INSIDE_V = (r: number, c: number) => c > r * 0.5 && c < 6 - r * 0.5;
const MARK_SCAN_PATH: ReadonlyArray<readonly [number, number]> = [
  ...Array.from({ length: 7 }, (_, r) => [r, Math.round(r * 0.5 - 0.01)] as const),
  ...Array.from({ length: 6 }, (_, k) => {
    const r = 5 - k;
    return [r, Math.round(6 - r * 0.5 + 0.01)] as const;
  }),
];

function computeMarkDots(tick: number): string[] {
  const ORANGE = "#FF4F00";
  const HI = "#EDEDE9";
  const OFF = "#2A2A27";
  // Cycle: boot (0..18) -> idle (19..75) -> scan (76..101) -> fill (102..123) -> repeat idle/scan/fill
  const cycle = tick < 19 ? tick : 19 + ((tick - 19) % 105);
  const mode =
    cycle < 19 ? "boot" : cycle < 76 ? "idle" : cycle < 102 ? "scan" : "fill";
  const t =
    mode === "boot"
      ? cycle
      : mode === "scan"
        ? cycle - 76
        : mode === "fill"
          ? cycle - 102
          : 0;
  let seed = t * 7919 + 17;
  const rnd = () => {
    seed = (seed * 9301 + 49297) % 233280;
    return seed / 233280;
  };
  const level =
    t < 2 ? 7 : t < 9 ? 7 - (t - 2) : t < 13 ? 0 : t < 20 ? t - 13 : 7;
  const cur = MARK_SCAN_PATH[t % MARK_SCAN_PATH.length] ?? [0, 0];
  const out: string[] = [];
  for (let r = 0; r < 7; r++) {
    for (let c = 0; c < 7; c++) {
      const v = MARK_ON_V(r, c);
      let col = v ? ORANGE : OFF;
      if (mode === "boot") {
        if (t < 8) col = rnd() < 0.35 ? HI : OFF;
        else if (t < 11) col = v ? (rnd() < 0.7 ? HI : OFF) : rnd() < 0.08 ? HI : OFF;
        else if (t < 13) col = v ? HI : OFF;
        else if (t < 19) col = v ? (t % 2 === 1 ? ORANGE : HI) : OFF;
      } else if (mode === "scan") {
        col = r === cur[0] && c === cur[1] ? HI : col;
      } else if (mode === "fill") {
        col = v ? ORANGE : MARK_INSIDE_V(r, c) && r >= level ? HI : OFF;
      }
      out.push(col);
    }
  }
  return out;
}

const IDLE_MARK_DOTS = computeMarkDots(30);

/** Canonical Vitro Dynamics animated 7x7 dot-matrix V mark (identical to vitrodynamics.io). */
export function Logo({ size = 28 }: { size?: number }) {
  const [dots, setDots] = useState<string[]>(IDLE_MARK_DOTS);

  useEffect(() => {
    if (
      typeof window === "undefined" ||
      window.matchMedia("(prefers-reduced-motion: reduce)").matches
    ) {
      return;
    }
    let tick = 0;
    setDots(computeMarkDots(tick));
    const timer = window.setInterval(() => {
      if (document.hidden) return;
      tick += 1;
      setDots(computeMarkDots(tick));
    }, 140);
    return () => window.clearInterval(timer);
  }, []);

  return (
    <svg
      className="logo"
      viewBox="0 0 96 96"
      width={size}
      height={size}
      aria-hidden="true"
    >
      <rect width="96" height="96" fill="#0E0E0E" />
      {dots.map((fill, idx) => {
        const r = Math.floor(idx / 7);
        const c = idx % 7;
        return (
          <circle
            key={idx}
            cx={15 + c * 11}
            cy={15 + r * 11}
            r="4"
            fill={fill}
          />
        );
      })}
    </svg>
  );
}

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
      variant="outline"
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
