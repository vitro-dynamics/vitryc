import { useEffect, useMemo, useState, useSyncExternalStore } from "react";
import { ApiError } from "../client/api";

export type View =
  "overview" | "devtools" | "cases" | "case" | "activity" | "import" | "connect";
const views: readonly string[] = [
  "overview",
  "devtools",
  "cases",
  "case",
  "activity",
  "import",
  "connect",
];
export type Route = { project: string; view: View; id: string };

const watchHash = (listener: () => void) => {
  window.addEventListener("hashchange", listener);
  return () => window.removeEventListener("hashchange", listener);
};
export const href = (project: string, view: View, id = "") =>
  `#/${encodeURIComponent(project)}/${view}${id && `/${encodeURIComponent(id)}`}`;

export function useRoute(): Route {
  const hash = useSyncExternalStore(watchHash, () => window.location.hash);
  return useMemo(() => {
    try {
      const [project = "", view = "", id = ""] = hash
        .replace(/^#\/?/, "")
        .split("/")
        .map(decodeURIComponent);
      return {
        project,
        view: views.includes(view) ? (view as View) : "overview",
        id,
      };
    } catch {
      return { project: "", view: "overview", id: "" };
    }
  }, [hash]);
}

export type Resource<T> = {
  data: T | null;
  error: ApiError | null;
  loading: boolean;
  retry: () => void;
};

/**
 * Loads when `key` or `revision` changes. A new key drops the old data at once; a new revision
 * keeps showing it until the replacement arrives. A null revision waits.
 */
export function useResource<T>(
  key: string,
  revision: number | null,
  load: () => Promise<T>,
): Resource<T> {
  const [state, setState] = useState<{
    key: string;
    data: T | null;
    error: ApiError | null;
    loading: boolean;
  }>({ key, data: null, error: null, loading: true });
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    if (revision === null) return;
    let live = true;
    setState((old) => ({
      key,
      data: old.key === key ? old.data : null,
      error: null,
      loading: true,
    }));
    load().then(
      (data) => live && setState({ key, data, error: null, loading: false }),
      (cause: unknown) =>
        live &&
        setState((old) => ({
          ...old,
          loading: false,
          error:
            cause instanceof ApiError
              ? cause
              : new ApiError(0, "Something went wrong."),
        })),
    );
    return () => {
      live = false;
    };
    // `load` is a fresh closure on each render; `key` identifies what it reads.
  }, [key, revision, attempt]);
  const current = state.key === key;
  return {
    data: current ? state.data : null,
    error: current ? state.error : null,
    loading: current ? state.loading : true,
    retry: () => setAttempt((n) => n + 1),
  };
}

export type Theme = "light" | "dark";
const THEME = "vitryc-theme";
export function useTheme(): [Theme, () => void] {
  const [theme, setTheme] = useState<Theme>(() => {
    try {
      const saved = localStorage.getItem(THEME);
      if (saved === "light" || saved === "dark") return saved;
    } catch {
      // Storage can be blocked. The system preference still works.
    }
    return window.matchMedia("(prefers-color-scheme: dark)").matches
      ? "dark"
      : "light";
  });
  useEffect(() => {
    document.documentElement.dataset.theme = theme;
  }, [theme]);
  return [
    theme,
    () => {
      const next = theme === "dark" ? "light" : "dark";
      setTheme(next);
      try {
        localStorage.setItem(THEME, next);
      } catch {
        // Keep the choice for this visit only.
      }
    },
  ];
}
