// Only use on a freshly built, trusted page. Optional fourth argument runs against loopback.
import assert from "node:assert/strict";
import { readFileSync, writeFileSync } from "node:fs";
const { Window } = await import(process.argv[3] || "happy-dom");
const url = process.argv[5];
const window = new Window({
  url: url || "file:///Neural.html",
  settings: {
    enableJavaScriptEvaluation: true,
    suppressInsecureJavaScriptEnvironmentWarning: true,
  },
});
const { document } = window;
const id = (k) => document.getElementById(k);
const node = (k, sel = ".g-body") =>
  document.querySelector(`[data-node="${k}"] ${sel}`);
let bytes;
window.URL.createObjectURL = (blob) => {
  bytes = blob;
  return "blob:offline";
};
window.HTMLAnchorElement.prototype.click = function () {};
async function saved() {
  id("saveGraph").click();
  return JSON.parse(await bytes.text());
}
async function until(fn) {
  for (let i = 0; i < 600; i++) {
    if (fn()) return;
    await new Promise((resolve) => setTimeout(resolve, 100));
  }
  throw Error(id("jobState").textContent);
}
try {
  if (url) {
    window.AbortSignal.timeout = (ms) => AbortSignal.timeout(ms);
    window.fetch = async (path, opts) =>
      fetch(new URL(path, url), {
        ...opts,
        signal: AbortSignal.timeout(15000),
        headers: { ...opts.headers, Origin: new URL(url).origin },
      });
  }
  document.write(
    url
      ? await (await fetch(url)).text()
      : readFileSync(process.argv[2], "utf8"),
  );
  if (!url) {
    assert.equal(id("resultsPage").hidden, false);
    assert.equal(id("quick").hidden, true);
    assert.equal(id("resultsTab").getAttribute("aria-pressed"), "true");
    assert.equal(id("quickTab").closest("nav").getAttribute("aria-label"), "Simulations");
    id("quickTab").click();
    assert.equal(id("quick").hidden, false);
    assert.equal(id("workbench").hidden, true);
    assert.equal(id("q-swap").dataset.slot, "button");
    assert.equal(id("quickTab").getAttribute("aria-pressed"), "true");
    assert.match(document.querySelector(".rail .brand").textContent, /VITRYC.*Neural Lab/);
    const menu = document.querySelector(".topbar .opener");
    menu.click();
    assert.equal(menu.getAttribute("aria-expanded"), "true");
    assert.equal(id("lab-stage").inert, true);
    window.dispatchEvent(new window.KeyboardEvent("keydown", { key: "Escape" }));
    assert.equal(menu.getAttribute("aria-expanded"), "false");
    assert.equal(id("lab-stage").inert, false);
    menu.click();
    id("resultsTab").click();
    assert.equal(menu.getAttribute("aria-expanded"), "false");
    assert.equal(id("lab-location").textContent, "Validation results");
    id("quickTab").click();
    assert.equal(id("q-right").textContent, "Review");
    id("q-swap").click();
    assert.equal(id("q-left").textContent, "Review");
    assert.equal(id("q-right").textContent, "Pass");
    id("q-c7").click();
    id("q-swap").click();
    assert.match(id("q-result").textContent, /stayed/);
    id("q-new").click();
    const successes = [];
    for (let i = 0; i < 8; i++) {
      id("q-c" + i).click();
      id("q-swap").click();
      if (id("q-left").textContent === "Review") successes.push(i);
    }
    assert.equal(successes.length, 1);
    assert.notEqual(successes[0], 3);
    id("q-reset").click();
    assert.equal(id("q-log").children.length, 0);
    id("q-lab").click();
    assert.equal(id("workbench").hidden, false);
    assert.equal((await saved()).nodes[0].config.cue, "gift");
    id("quickTab").click();
    id("q-lab").click();
    assert.equal((await saved()).nodes[0].config.cue, "gift");
  }
  assert.equal(id("canvasPage").hidden, false);
  assert.equal(document.documentElement.dataset.theme, "light");
  id("themeToggle").click();
  assert.equal(document.documentElement.dataset.theme, "dark");
  id("themeToggle").click();
  assert.equal(document.documentElement.dataset.theme, "light");
  assert.equal(document.querySelectorAll("#graph .g-node").length, 5);
  assert.equal(document.querySelectorAll("#graph .g-cut").length, 4);
  id("prompts").click();
  id("sendPanel").click();
  assert.equal(id("canvasPage").hidden, false);
  id("undoGraph").click();
  const first = await saved();
  // Happy DOM has no layout engine. Give the drag bounds their logical size.
  Object.defineProperties(document.querySelector(".g-canvas"), {
    offsetWidth: { value: 720 },
    offsetHeight: { value: 556 },
  });
  node("model-1").dispatchEvent(
    new window.KeyboardEvent("keydown", { key: "ArrowRight" }),
  );
  assert.equal((await saved()).nodes[0].x, first.nodes[0].x + 10);
  id("undoGraph").click();
  document.querySelector('.g-cut[data-from="model-1"]').click();
  assert.equal((await saved()).edges.length, 3);
  assert.ok(id("runGraph").disabled);
  node("model-1", '[data-port="out"]').click();
  node("intervention-4", '[data-port="in"]').click();
  assert.equal((await saved()).edges.length, 4);
  id("compareBranch").click();
  assert.equal((await saved()).edges.length, 8);
  node("evaluation-7").click();
  id("lab-rule").value = "baseline";
  id("lab-rule").dispatchEvent(new window.Event("change"));
  const graph = await saved();
  assert.equal(graph.nodes.at(-1).config.rule, "baseline");
  if (process.argv[4]) writeFileSync(process.argv[4], JSON.stringify(graph));
  {
    if (url)
      await until(
        () => id("runnerState").textContent === "Local runner connected",
      );
    assert.ok(!id("runGraph").disabled);
    const run = async (n) => {
      id("runGraph").click();
      await until(() => !id("runGraph").disabled);
      assert.equal(
        id("runHistory").children.length,
        n,
        id("jobState").textContent,
      );
      id("exportRun").click();
      return JSON.parse(await bytes.text());
    };
    const result = await run(1);
    if (!url && process.argv[4])
      writeFileSync(
        process.argv[4] + ".result",
        JSON.stringify(result.result.branches),
      );
    assert.equal(
      result.result.branches[0].evaluations["evaluation-5"],
      "replicated_exchange",
    );
    assert.equal(
      result.result.branches[1].evaluations["evaluation-7"],
      "baseline_errors",
    );
    assert.match(id("branchResults").textContent, /replicated exchange/);
    assert.equal(id("resultsPage").hidden, false);
    assert.equal(id("runCount").textContent, "1");
    assert.equal(
      document.querySelector(".branch .source").textContent,
      "Simulation",
    );
    // Recorded reference results stay separate from the current simulated job.
    assert.equal(id("branchResults").querySelectorAll(".validated").length, 0);
    assert.equal(id("branchResults").querySelectorAll(".measure").length, 4);
    assert.equal(document.querySelectorAll(".recorded-panels .validated").length, 1);
    assert.match(
      document.querySelectorAll(".verdict")[1].textContent,
      /Baseline only/,
    );
    const comparison = document.querySelector(".comparison");
    assert.match(comparison.textContent, /Shared model/);
    assert.equal(comparison.querySelectorAll("tr").length, 5);
    document.querySelector(".branch button").click();
    const study = JSON.parse(await bytes.text());
    assert.equal(study.format, "vitryc-exchange-v1");
    assert.deepEqual(study.sites, ["blocks-3-3"]);
    assert.deepEqual(study.discovery, result.result.branches[0].rows.discovery);
    if (!url && process.argv[4])
      writeFileSync(process.argv[4] + ".study", JSON.stringify(study));
    id("canvasTab").click();
    id("undoGraph").click();
    id("undoGraph").click();
    node("model-1").click();
    if (process.argv[6]) {
      id("lab-pin").value = process.argv[6];
      id("lab-pin").dispatchEvent(new window.Event("change"));
      node("intervention-4").click();
      id("fields").querySelector("button").click();
      const real = await run(2);
      assert.equal(real.result.branches[0].site, "blocks-3-3");
      assert.equal(
        document.querySelector(".branch .source").textContent,
        "Open weights",
      );
      assert.equal(
        document.querySelector(".verdict").textContent,
        real.result.branches[0].evaluations["evaluation-5"] ===
          "replicated_exchange"
          ? "Validated · replicated exchange"
          : "Inconclusive",
      );
      console.log(
        JSON.stringify({
          id: real.id,
          model: real.result.branches[0].model,
          results: real.result.branches[0].evaluations,
          baseline: real.result.branches[0].baseline,
        }),
      );
    }
  }
  console.log(
    "Quick test & Canvas: node placement, undo, disconnect, reconnect, branch comparison and graph export passed",
  );
} finally {
  await window.happyDOM.close();
}
