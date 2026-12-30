import { useEffect, useState } from "react";
import { ApiError } from "../client/api";
export {
  href,
  useRoute,
  useStudioNavigate,
  filterToSearch,
  searchToFilter,
  type ChartMetric,
  type ConnectTab,
  type ForkMode,
  type Route,
  type StudioSearch,
  type View,
} from "./router";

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
