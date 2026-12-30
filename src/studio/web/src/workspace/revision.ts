import { useEffect, useRef, useState } from "react";
import { ApiError, tour, type ProjectApi } from "../client/api";

/** Event-driven project revision state backed by Server-Sent Events (no polling loop). */
export function useRevision(
  api: ProjectApi,
  readable: boolean,
  onRefused: () => void,
) {
  const [revision, setRevision] = useState<number | null>(null);
  const [link, setLink] = useState<ApiError | null>(null);
  const refresh = useRef<() => void>(() => {});

  // Resources wait for the first revision, so a change made while they load is never missed.
  useEffect(() => {
    if (!readable) return;
    let live = true;
    let running = false;
    let again = false;
    let reconnectTimer = 0;
    let streamController: AbortController | null = null;

    const fetchOnce = async () => {
      if (running) {
        again = true;
        return;
      }
      running = true;
      try {
        const next = await api.revision();
        if (!live) return;
        setRevision(next.revision);
        setLink(null);
      } catch (cause) {
        if (!live) return;
        if (cause instanceof ApiError) {
          setLink(cause);
          if (cause.status === 404) onRefused();
        }
      } finally {
        running = false;
      }
      if (again) {
        again = false;
        void fetchOnce();
      }
    };

    const connectStream = async () => {
      if (!live || tour || document.visibilityState !== "visible") return;
      streamController?.abort();
      const ctrl = new AbortController();
      streamController = ctrl;
      const streamed = await api.subscribeEvents((rev) => {
        if (!live) return;
        setRevision(rev);
        setLink(null);
      }, ctrl.signal);
      if (!live || ctrl.signal.aborted) return;
      if (streamed) {
        // Reconnect event stream cleanly if server restarted or dropped the connection.
        reconnectTimer = window.setTimeout(() => void connectStream(), 2000);
      }
    };

    const wake = () => {
      if (document.visibilityState === "visible") {
        void fetchOnce();
        void connectStream();
      } else {
        window.clearTimeout(reconnectTimer);
        streamController?.abort();
      }
    };

    refresh.current = () => void fetchOnce();
    document.addEventListener("visibilitychange", wake);
    void fetchOnce();
    void connectStream();
    return () => {
      live = false;
      window.clearTimeout(reconnectTimer);
      streamController?.abort();
      document.removeEventListener("visibilitychange", wake);
    };
  }, [api, readable, onRefused]);

  return { revision, link, sync: () => refresh.current() };
}
