import { useEffect, useRef, useState } from "react";
import { ApiError, tour, type ProjectApi } from "../client/api";

export function useRevision(
  api: ProjectApi,
  readable: boolean,
  onRefused: () => void,
) {
  const [revision, setRevision] = useState<number | null>(null);
  const [link, setLink] = useState<ApiError | null>(null);
  const poll = useRef<() => void>(() => {});

  // Resources wait for the first revision, so a change made while they load is never missed.
  useEffect(() => {
    if (!readable) return;
    let live = true;
    let timer = 0;
    let running = false;
    let again = false;
    const run = async () => {
      window.clearTimeout(timer);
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
        void run();
      } else if (!tour && document.visibilityState === "visible")
        timer = window.setTimeout(() => void run(), api.pollMs);
    };
    const wake = () => {
      if (document.visibilityState === "visible") void run();
      else window.clearTimeout(timer);
    };
    poll.current = () => void run();
    document.addEventListener("visibilitychange", wake);
    void run();
    return () => {
      live = false;
      window.clearTimeout(timer);
      document.removeEventListener("visibilitychange", wake);
    };
  }, [api, readable, onRefused]);

  return { revision, link, sync: () => poll.current() };
}
