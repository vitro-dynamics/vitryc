import assert from "node:assert/strict";
import test from "node:test";
import { createCollection, localOnlyCollectionOptions } from "@tanstack/db";

test("TanStack DB reactive collection supports normalized run upserts and deletes", () => {
  const runs = createCollection(
    localOnlyCollectionOptions({
      id: "test-vitryc-runs",
      getKey: (row) => row.id,
    }),
  );

  runs.insert({ id: "run-1", name: "refund-dispute", mode: "recorded", status: "ok" });
  runs.insert({ id: "run-2", name: "refund-dispute:fork", mode: "fork", status: "ok" });
  assert.equal(runs.size, 2);
  assert.equal(runs.get("run-1")?.mode, "recorded");

  runs.update("run-2", (draft) => {
    draft.status = "blocked";
  });
  assert.equal(runs.get("run-2")?.status, "blocked");

  runs.delete("run-1");
  assert.equal(runs.size, 1);
  assert.equal(runs.has("run-1"), false);
});
