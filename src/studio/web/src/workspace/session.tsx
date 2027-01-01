import {
  useCallback,
  useEffect,
  useState,
  useSyncExternalStore,
} from "react";
import { Button } from "@/components/ui/button";
import { tour, type Api } from "../client/api";
import type { Me } from "../client/types";
import { Drafts } from "../review/drafts";
import { Empty } from "../shared/ui";
import { useRoute, type Theme } from "./hooks";
import { Shell } from "./shell";

export function Session({
  api,
  initial,
  theme,
  toggleTheme,
  onLeave,
}: {
  api: Api;
  initial: Me;
  theme: Theme;
  toggleTheme: () => void;
  onLeave: (message: string) => void;
}) {
  const [me, setMe] = useState(initial);
  const [drafts] = useState(() => new Drafts());
  const [toast, setToast] = useState("");
  const route = useRoute();
  const unsent = useSyncExternalStore(drafts.subscribe, drafts.unsent);

  api.onUnauthorized = () =>
    onLeave(
      drafts.unsent()
        ? "Your access ended. Workspace data and unsent notes were cleared."
        : "Your access ended. Workspace data was cleared.",
    );
  useEffect(() => () => api.close(), [api]);
  useEffect(() => {
    if (!unsent) return;
    const warn = (event: BeforeUnloadEvent) => event.preventDefault();
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [unsent]);
  useEffect(() => {
    if (!toast) return;
    const timer = window.setTimeout(() => setToast(""), 6000);
    return () => window.clearTimeout(timer);
  }, [toast]);

  const recheck = useCallback(() => {
    // A refused request usually means a changed role or membership.
    api.me().then(setMe, () => {});
  }, [api]);

  api.onForbidden = recheck;

  const project =
    me.projects.find((p) => p.id === route.project) ?? me.projects[0];
  if (!project)
    return (
      <main className="crash">
        <Empty
          title="No projects yet"
          icon="overview"
          action={
            <Button type="button" variant="outline" onClick={recheck}>
              Check again
            </Button>
          }
        >
          This token works, but it has no project access. Ask a project owner to
          grant you a role.
        </Empty>
        {!tour && (
          <Button type="button" variant="outline" onClick={() => onLeave("")}>
            Sign out
          </Button>
        )}
      </main>
    );
  return (
    <>
      <Shell
        key={`${project.id}/${project.role}`}
        api={api}
        me={me}
        project={project}
        drafts={drafts}
        theme={theme}
        toggleTheme={toggleTheme}
        unsent={unsent}
        onSignOut={() => onLeave("")}
        notify={setToast}
        onRefused={recheck}
        onRefreshMe={recheck}
      />
      <div className="toast" role="status">
        {toast}
      </div>
    </>
  );
}
