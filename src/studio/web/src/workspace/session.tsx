import {
  useCallback,
  useEffect,
  useState,
  useSyncExternalStore,
  type ReactNode,
} from "react";
import { tour, type Api } from "../client/api";
import { Drafts } from "../review/drafts";
import { useRoute } from "./hooks";
import { Shell } from "./shell";
import type { Me } from "../client/types";
import { Empty, Icon } from "../shared/ui";

export function Session({
  api,
  initial,
  themeButton,
  onLeave,
}: {
  api: Api;
  initial: Me;
  themeButton: ReactNode;
  onLeave: (message: string) => void;
}) {
  const [me, setMe] = useState(initial);
  const [drafts] = useState(() => new Drafts());
  const [toast, setToast] = useState("");
  const [leaving, setLeaving] = useState(false);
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
  useEffect(() => {
    if (!unsent) setLeaving(false);
  }, [unsent]);
  const leave = () => {
    if (unsent) return setLeaving(true);
    onLeave("");
  };
  const account = (
    <div className="account">
      <span className="avatar" aria-hidden="true">
        {me.actor.slice(0, 2)}
      </span>
      <span className="who" title={me.actor}>
        {me.actor}
      </span>
      {themeButton}
      {!tour && (
        <button
          className="square"
          onClick={leave}
          aria-label="Sign out"
          title="Sign out"
        >
          <Icon name="exit" />
        </button>
      )}
      {leaving && unsent > 0 && (
        <div className="confirm" role="alertdialog" aria-label="Unsent notes">
          <p>
            {unsent === 1 ? "One unsent note" : `${unsent} unsent notes`} will
            be lost.
          </p>
          <button className="button" onClick={() => setLeaving(false)}>
            Stay
          </button>
          <button className="button danger" onClick={() => onLeave("")}>
            Discard and sign out
          </button>
        </div>
      )}
    </div>
  );

  const project =
    me.projects.find((p) => p.id === route.project) ?? me.projects[0];
  if (!project)
    return (
      <main className="crash">
        <Empty
          title="No projects yet"
          icon="overview"
          action={
            <button className="button" onClick={recheck}>
              Check again
            </button>
          }
        >
          This token works, but it has no project access. Ask a project owner to
          grant you a role.
        </Empty>
        {account}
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
        account={account}
        notify={setToast}
        onRefused={recheck}
      />
      <div className="toast" role="status">
        {toast}
      </div>
    </>
  );
}
