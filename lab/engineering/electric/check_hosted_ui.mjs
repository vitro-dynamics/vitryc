// Run with node --test lab/engineering/electric/check_hosted_ui.mjs after npm ci in src/studio/web.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import test from "node:test";

const { Window } = createRequire(
  new URL("../../../src/studio/web/package.json", import.meta.url),
)("happy-dom");
const read = (name) => readFileSync(new URL(name, import.meta.url), "utf8");

test("advisory outage, sign-out during poll and actual revocation", async (t) => {
  const window = new Window();
  t.after(() => window.happyDOM.close());
  const { document } = window;
  document.write(
    read("hosted.html").replace('<script src="/hosted.js"></script>', ""),
  );
  const el = (id) => document.getElementById(id);
  const entries = [];
  let versions = () => new Response(null, { status: 503 });
  const fetch = async (path) => {
    if (path.endsWith("/versions")) return versions();
    if (path.endsWith("/reviews"))
      entries.push({ reviewer: "alice", review: { note: "Recorded note" } });
    return Response.json({ reviewer: "alice", pin: "demo", entries });
  };
  const poll = new Function(
    "window",
    "document",
    "fetch",
    "setTimeout",
    read("hosted.js") + "\nreturn poll;",
  )(window, document, fetch, () => {});
  async function login() {
    el("token").value = "example";
    el("login").onsubmit({ preventDefault() {} });
    await new Promise(setImmediate);
  }
  await login();
  assert.equal(el("status").textContent, "");
  assert.equal(el("notification").textContent, "Notifications unavailable.");
  Object.defineProperty(el("file"), "files", {
    value: [new window.File(["{}"], "note.json")],
  });
  el("file").onchange();
  await el("submit").onclick();
  assert.match(el("entries").textContent, /Recorded note/);
  assert.equal(el("status").textContent, "Review recorded.");
  const pending = poll();
  el("exit").click();
  await pending;
  assert.equal(el("status").textContent, "");
  assert.equal(el("notification").textContent, "");
  await login();
  versions = () => new Response(null, { status: 403 });
  await poll();
  assert.equal(el("login").hidden, false);
  assert.match(el("status").textContent, /Access denied/);
});
