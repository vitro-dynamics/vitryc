// node panel-smoke.mjs PAGE.html [happy-dom entry] [write exported panel here]
import assert from "node:assert/strict";
import { readFileSync, writeFileSync } from "node:fs";
const { Window } = await import(process.argv[3] || "happy-dom");
const window = new Window({
  settings: {
    enableJavaScriptEvaluation: true,
    suppressInsecureJavaScriptEnvironmentWarning: true,
  },
});
const { document } = window;
const el = (id) => document.getElementById("d-" + id);
const press = (id, value) =>
  el(id)
    .querySelector('[data-value="' + value + '"]')
    .click();
const type = (id, value) => {
  el(id).value = value;
  el(id).dispatchEvent(new window.Event("input"));
};
let blob;
async function exported() {
  blob = undefined;
  window.URL.createObjectURL = (b) => ((blob = b), "blob:offline");
  window.HTMLAnchorElement.prototype.click = function () {
    assert.equal(this.download, "panel.json");
  };
  el("download").click();
  return JSON.parse(await blob.text());
}
try {
  document.write(readFileSync(process.argv[2], "utf8"));
  const [quick, full, blank] = el("presets").children;
  assert.equal((await exported()).discovery.length, 2);
  full.click();
  const study = await exported();
  assert.equal(study.discovery.length + study.replication.length, 30);
  assert.equal(el("issues").children.length, 0, el("issues").textContent);

  press("predict0", "B"); // Both sides cannot be right on a target.
  assert.deepEqual((await exported()).discovery[0].pattern, ["B", "A"]);
  press("role", "control");
  assert.deepEqual((await exported()).discovery[0].pattern, ["B", "B"]);
  press("expected", "C");
  assert.deepEqual((await exported()).discovery[0].pattern, ["C", "C"]);

  quick.click();
  type("id", "bad/name");
  assert.ok(el("download").disabled);
  assert.match(el("issues").textContent, /cannot contain/);
  type("id", "<img src=x>");
  assert.equal(el("pairs").querySelector("img"), null);
  assert.ok(!el("download").disabled);
  el("copy").click();
  assert.ok(el("download").disabled);
  type("right", el("left").value.replace("on hold", "on denial"));
  assert.match(el("diff").textContent, /hold → denial/);
  el("delete").click();
  assert.match(el("issues").textContent, /needs at least one target/);
  el("undo").click();
  assert.ok(!el("download").disabled);

  blank.click();
  assert.ok(el("download").disabled);
  quick.click();
  type("path", "/models/it's here");
  assert.ok(el("commands").textContent.includes("'/models/it'\\''s here'"));
  const result = await exported();
  if (process.argv[4]) writeFileSync(process.argv[4], JSON.stringify(result));
  console.log(
    "Panel designer: presets, edits, preflight, undo and export passed",
  );
} finally {
  await window.happyDOM.close();
}
