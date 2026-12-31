import { createContext, useContext } from "react";
import type { ProjectApi } from "../client/api";
import type { Drafts } from "../review/drafts";
import type { Filter } from "../shared/format";
import type { Resource } from "./hooks";
import type { access, Activity, Overview, Project } from "../client/types";

export type Workspace = {
  project: Project;
  api: ProjectApi;
  can: ReturnType<typeof access>;
  localFirst: boolean;
  revision: number | null;
  overview: Resource<Overview>;
  activity: Resource<Activity>;
  drafts: Drafts;
  filter: Filter;
  setFilter: (filter: Filter) => void;
  /** Check the server revision now instead of at the next poll. */
  sync: () => void;
  notify: (message: string) => void;
};
const Context = createContext<Workspace | null>(null);
export const WorkspaceProvider = Context.Provider;
export function useWorkspace(): Workspace {
  const value = useContext(Context);
  if (!value) throw Error("Outside a workspace");
  return value;
}
