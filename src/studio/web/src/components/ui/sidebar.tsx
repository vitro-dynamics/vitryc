import { Slot } from "@radix-ui/react-slot";
import { PanelLeft } from "lucide-react";
import * as React from "react";
import { cn } from "../../lib/utils";

const SIDEBAR_STORAGE_KEY = "vitryc-sidebar-state";
const SIDEBAR_KEYBOARD_SHORTCUT = "b";

type SidebarContextValue = {
  state: "expanded" | "collapsed";
  open: boolean;
  setOpen: (value: boolean | ((prev: boolean) => boolean)) => void;
  openMobile: boolean;
  setOpenMobile: (value: boolean | ((prev: boolean) => boolean)) => void;
  toggleSidebar: () => void;
};

const SidebarContext = React.createContext<SidebarContextValue | null>(null);

export function useSidebar(): SidebarContextValue {
  const ctx = React.useContext(SidebarContext);
  if (!ctx) {
    throw new Error("useSidebar must be used within a SidebarProvider.");
  }
  return ctx;
}

/**
 * shadcn/ui Sidebar-07 provider (collapsible-to-icon left sidebar with Cmd/Ctrl+B shortcut
 * and responsive mobile drawer).
 */
export function SidebarProvider({
  defaultOpen = true,
  className,
  children,
  ...props
}: React.ComponentProps<"div"> & { defaultOpen?: boolean }) {
  const [open, setOpenState] = React.useState<boolean>(() => {
    try {
      const saved = localStorage.getItem(SIDEBAR_STORAGE_KEY);
      if (saved === "collapsed") return false;
      if (saved === "expanded") return true;
    } catch {
      // Storage unavailable
    }
    return defaultOpen;
  });
  const [openMobile, setOpenMobile] = React.useState(false);

  const setOpen = React.useCallback(
    (value: boolean | ((prev: boolean) => boolean)) => {
      setOpenState((prev) => {
        const next = typeof value === "function" ? value(prev) : value;
        try {
          localStorage.setItem(
            SIDEBAR_STORAGE_KEY,
            next ? "expanded" : "collapsed",
          );
        } catch {
          // Ignore storage errors
        }
        return next;
      });
    },
    [],
  );

  const toggleSidebar = React.useCallback(() => {
    if (typeof window !== "undefined" && window.innerWidth < 920) {
      setOpenMobile((prev) => !prev);
    } else {
      setOpen((prev) => !prev);
    }
  }, [setOpen]);

  React.useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if (
        event.key.toLowerCase() === SIDEBAR_KEYBOARD_SHORTCUT &&
        (event.metaKey || event.ctrlKey)
      ) {
        event.preventDefault();
        toggleSidebar();
      } else if (event.key === "Escape" && openMobile) {
        setOpenMobile(false);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [toggleSidebar, openMobile]);

  const state: "expanded" | "collapsed" = open ? "expanded" : "collapsed";
  const value = React.useMemo(
    () => ({ state, open, setOpen, openMobile, setOpenMobile, toggleSidebar }),
    [state, open, setOpen, openMobile, toggleSidebar],
  );

  return (
    <SidebarContext.Provider value={value}>
      <div
        data-slot="sidebar-wrapper"
        data-state={state}
        data-mobile-open={openMobile ? "true" : "false"}
        className={cn(
          "shell sb-wrapper",
          openMobile && "open",
          !open && "sb-collapsed",
          className,
        )}
        {...props}
      >
        {children}
      </div>
    </SidebarContext.Provider>
  );
}

export function Sidebar({
  collapsible = "icon",
  className,
  children,
  ...props
}: React.ComponentProps<"aside"> & { collapsible?: "icon" | "offcanvas" | "none" }) {
  const { state, openMobile, setOpenMobile } = useSidebar();
  return (
    <>
      <aside
        data-slot="sidebar"
        data-state={state}
        data-collapsible={state === "collapsed" ? collapsible : ""}
        className={cn("rail sb-sidebar", className)}
        {...props}
      >
        {children}
      </aside>
      <button
        type="button"
        className={cn("shade", openMobile && "is-open")}
        aria-label="Close sidebar"
        tabIndex={-1}
        onClick={() => setOpenMobile(false)}
      />
    </>
  );
}

export function SidebarHeader({
  className,
  ...props
}: React.ComponentProps<"div">) {
  return (
    <div
      data-slot="sidebar-header"
      className={cn("sb-header", className)}
      {...props}
    />
  );
}

export function SidebarContent({
  className,
  ...props
}: React.ComponentProps<"div">) {
  return (
    <div
      data-slot="sidebar-content"
      className={cn("sb-content", className)}
      {...props}
    />
  );
}

export function SidebarFooter({
  className,
  ...props
}: React.ComponentProps<"div">) {
  return (
    <div
      data-slot="sidebar-footer"
      className={cn("sb-footer", className)}
      {...props}
    />
  );
}

export function SidebarGroup({
  className,
  ...props
}: React.ComponentProps<"section">) {
  return (
    <section
      data-slot="sidebar-group"
      className={cn("sb-group", className)}
      {...props}
    />
  );
}

export function SidebarGroupLabel({
  className,
  ...props
}: React.ComponentProps<"p">) {
  return (
    <p
      data-slot="sidebar-group-label"
      className={cn("sb-group-label", className)}
      {...props}
    />
  );
}

export function SidebarMenu({
  className,
  ...props
}: React.ComponentProps<"ul">) {
  return (
    <ul
      data-slot="sidebar-menu"
      className={cn("sb-menu", className)}
      {...props}
    />
  );
}

export function SidebarMenuItem({
  className,
  ...props
}: React.ComponentProps<"li">) {
  return (
    <li
      data-slot="sidebar-menu-item"
      className={cn("sb-menu-item", className)}
      {...props}
    />
  );
}

export function SidebarMenuButton({
  asChild = false,
  isActive = false,
  tooltip,
  className,
  children,
  ...props
}: React.ComponentProps<"button"> & {
  asChild?: boolean;
  isActive?: boolean;
  tooltip?: string;
}) {
  const { state } = useSidebar();
  const Comp = asChild ? Slot : "button";
  return (
    <Comp
      data-slot="sidebar-menu-button"
      data-active={isActive ? "true" : undefined}
      title={state === "collapsed" ? tooltip : undefined}
      className={cn("sb-menu-button", className)}
      {...props}
    >
      {children}
    </Comp>
  );
}

export function SidebarRail({
  className,
  ...props
}: React.ComponentProps<"button">) {
  const { toggleSidebar, state } = useSidebar();
  return (
    <button
      type="button"
      data-slot="sidebar-rail"
      aria-label={state === "expanded" ? "Collapse sidebar" : "Expand sidebar"}
      title="Toggle sidebar (⌘B)"
      onClick={toggleSidebar}
      className={cn("sb-rail", className)}
      {...props}
    />
  );
}

export function SidebarInset({
  className,
  ...props
}: React.ComponentProps<"div">) {
  return (
    <div
      data-slot="sidebar-inset"
      className={cn("stage sb-inset", className)}
      {...props}
    />
  );
}

export function SidebarTrigger({
  className,
  onClick,
  ...props
}: React.ComponentProps<"button">) {
  const { toggleSidebar, state } = useSidebar();
  return (
    <button
      type="button"
      data-slot="sidebar-trigger"
      aria-label="Toggle sidebar"
      aria-expanded={state === "expanded"}
      title="Toggle sidebar (⌘B)"
      className={cn("square sb-trigger", className)}
      onClick={(event) => {
        onClick?.(event);
        toggleSidebar();
      }}
      {...props}
    >
      <PanelLeft size={16} aria-hidden="true" />
    </button>
  );
}
