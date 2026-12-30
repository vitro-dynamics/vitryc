/**
 * TanStack DB reactive client collections for Vitryc Studio.
 *
 * - Standalone SQLite mode: normalized `localOnlyCollectionOptions` synced from GraphQL + SSE.
 * - Postgres 17 + Electric SQL mode: live `electricCollectionOptions` wired to the
 *   project-scoped `/api/projects/:id/electric/v1/shape` proxy.
 */
import { createCollection, localOnlyCollectionOptions } from "@tanstack/db";
import { electricCollectionOptions } from "@tanstack/electric-db-collection";
import type { DevRunSummary } from "../devtools/types";

export type StudioRunRow = DevRunSummary & {
  [key: string]: unknown;
};

export function createLocalRunsCollection(id = "vitryc-runs") {
  return createCollection(
    localOnlyCollectionOptions<StudioRunRow, string>({
      id,
      getKey: (row) => row.id,
    }),
  );
}

export function createElectricRunsCollection(opts: {
  project: string;
  shapeUrl: string;
  token?: string;
}) {
  return createCollection(
    electricCollectionOptions<StudioRunRow>({
      id: `vitryc-electric-runs-${opts.project}`,
      shapeOptions: {
        url: opts.shapeUrl,
        params: { table: "runs" },
        ...(opts.token ? { headers: { Authorization: `Bearer ${opts.token}` } } : {}),
      },
      getKey: (row) => String(row.id),
    }),
  );
}

/** Upsert a fresh batch of runs from GraphQL into a local TanStack DB collection without flicker. */
export function syncRunsCollection(
  collection: ReturnType<typeof createLocalRunsCollection>,
  runs: readonly DevRunSummary[],
): void {
  const incomingIds = new Set(runs.map((r) => r.id));
  for (const existing of collection.values()) {
    if (!incomingIds.has(existing.id)) {
      collection.delete(existing.id);
    }
  }
  for (const run of runs) {
    const row = run as StudioRunRow;
    if (collection.has(run.id)) {
      collection.update(run.id, (draft) => {
        Object.assign(draft, row);
      });
    } else {
      collection.insert(row);
    }
  }
}
