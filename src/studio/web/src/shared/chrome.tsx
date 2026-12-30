import type { ReactNode } from "react";
import { Icon, Logo } from "./ui";

// Also rendered to static markup by the offline Neural Lab build.
export function RailBrand({ surface, close }: {
  surface: "Studio" | "Neural Lab";
  close?: () => void;
}) {
  return (
    <div className="brand">
      <Logo />
      <div className="brand-copy">
        <strong>VITRYC</strong>
        <span>{surface}</span>
      </div>
      <button className="square closer" onClick={close} aria-label="Close menu">
        <Icon name="close" />
      </button>
    </div>
  );
}

export function Topbar({ expanded = false, open, children }: {
  expanded?: boolean;
  open?: () => void;
  children: ReactNode;
}) {
  return (
    <header className="topbar">
      <button className="square opener" aria-label="Open menu" aria-expanded={expanded}
        aria-controls="rail" onClick={open}>
        <Icon name="menu" />
      </button>
      {children}
    </header>
  );
}
