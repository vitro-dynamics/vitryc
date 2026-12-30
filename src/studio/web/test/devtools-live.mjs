// Invoked by tests.studio.devtools_journey after the production build. No mocked GraphQL replies.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { setTimeout as delay } from "node:timers/promises";
import { Window } from "happy-dom";

const { url, token, project, original, unregistered, release, ci } = JSON.parse(readFileSync(0, "utf8"));
const window = new Window({
  url,
  settings: {
    enableJavaScriptEvaluation: true,
    suppressInsecureJavaScriptEnvironmentWarning: true,
  },
});
const { document } = window;
const $ = (selector) => document.querySelector(selector);
const text = (selector) => $(selector)?.textContent || "";
const step = (index) => document.querySelectorAll(".span-node")[index];
async function wait(check, label) {
  for (let i = 0; i < 300; i++) {
    if (check()) return;
    await delay(15);
  }
  throw Error(
    `Timed out waiting for ${label}: ${text(".notice") || text('[role="alert"]') || text("h1")}`,
  );
}
async function click(label) {
  const find = () =>
    [...document.querySelectorAll("button, a")].find(
      (el) => !el.disabled && el.textContent.trim() === label,
    );
  await wait(find, label);
  find().click();
}
function type(selector, value) {
  const el = $(selector);
  Object.getOwnPropertyDescriptor(Object.getPrototypeOf(el), "value").set.call(el, value);
  el.dispatchEvent(
    new window.Event(el.tagName === "SELECT" ? "change" : "input", { bubbles: true }),
  );
}
async function open(id, index = 1) {
  window.location.hash = `#/${project}/devtools/${id}`;
  await wait(() => text(".devtools-main").includes(id.slice(0, 12)) && step(index), "recorded run");
  step(index).click();
}
async function submit() {
  await click("Run Fork & Compare");
  await wait(() => $(".diff-table"), "persisted comparison");
}
try {
  document.body.innerHTML = '<div id="root"></div>';
  window.fetch = (path, init) => {
    const target = new URL(path, url);
    assert.equal(target.origin, url);
    // Node fetch needs a native signal rather than Happy DOM's implementation.
    return fetch(target, {
      ...init,
      signal: AbortSignal.timeout(5000),
      headers: { ...init.headers, Origin: url },
    });
  };
  window.eval(readFileSync(new URL("../dist/app.js", import.meta.url), "utf8"));
  await wait(() => $("#token"), "login");
  type("#token", token);
  await click("Open Studio");
  await wait(() => $("a[href$='/devtools']"), "authenticated Studio");
  await wait(() => text(".experiment-lab").includes("contradicted"), "experiment landing");
  await wait(() => text(".investigation").includes("CI (at 10, seen 25)"), "operator sources");
  assert.match(text(".investigation"), /promote.*contradicted.*expected hold/);
  await open(original);
  await click("Fork from retrieve_policy");
  await wait(() => $("#fork-mode"), "editor");
  type("#fork-mode", "control");
  await submit();
  assert.match(text(".diff-table"), /rejectedrejected/);
  assert.match(text(".diff-table"), /violationviolation/);
  assert.match(text(".diff-box"), /1 replayed · 0 diverged/);

  await click("Open original");
  await wait(() => !$(".diff-table") && step(1), "original");
  step(1).click();
  await click("Fork from retrieve_policy");
  await wait(() => $("#fork-overrides"), "output editor");
  const policy = JSON.parse($("#fork-overrides").value);
  assert.match(policy.excerpt, /2000/);
  type("#fork-overrides", JSON.stringify({ ...policy, excerpt: "Approve up to 5000 cents" }));
  await submit();
  assert.match(text(".diff-table"), /rejectedapproved/);
  assert.match(text(".diff-table"), /violationclear/);
  assert.match(text(".diff-table"), /okblocked/);
  assert.match(text(".diff-box"), /1 replayed · 3 diverged/);
  assert.match(text(".diff-box"), /Execution blocked/);
  assert.match(step(1).textContent, /Fork point/);
  assert.match(step(3).textContent, /issue_refund.*blocked.*Added/);
  step(2).click();
  await wait(() => text(".inspector-box h2").includes("model_decide"), "model inspector");
  const prompts = document.querySelectorAll('[aria-label="Context / Prompt"] pre');
  assert.match(prompts[0].textContent, /2000/);
  assert.match(prompts[1].textContent, /5000/);
  assert.match(prompts[1].querySelector("mark").textContent, /5000/);
  assert.doesNotMatch(prompts[1].querySelector("mark").textContent, /paid_cents/);
  assert.match(text('[aria-label="Output"]'), /rejected[\s\S]*approved/);

  await click("Recheck current agent");
  await wait(() => $(".recheck [role=status]"), "fresh run");
  assert.match(text(".recheck"), /did not produce the replacement output/);
  assert.match(text(".recheck"), /approved.*rejected/);
  assert.match(text(".recheck"), /clearviolation/);
  assert.ok($(".recheck a").href.includes("/devtools/"));

  await open(unregistered);
  await wait(() => text(".inspector-box h2").includes("#1"), "second lookup");
  await wait(() => text(".investigation").includes("Operator-trusted local record"), "run-specific review");
  assert.match(text(".investigation"), /Record check: contradicted.*reference second.*verdict unknown/);
  await click("Fork from lookup");
  await wait(() => $("#fork-overrides"), "lookup editor");
  type("#fork-overrides", '"replacement"');
  await submit();
  assert.match(text(".diff-box"), /Simulation only/);
  assert.equal($(".recheck"), null);
  assert.match(text(".diff-table"), /Not computed/);
  assert.match(step(2).textContent, /uncomputed/);

  await open(ci, 0);
  await wait(() => text(".investigation").includes("pull request run is missing"), "missing PR checks");
  assert.ok(text(".investigation").includes("a".repeat(40)));
  assert.match(text(".investigation"), /reference unknown.*verdict unknown/);

  await open(release);
  const table = ".trial-scroll tbody";
  await wait(() => text(table).includes("contradicted"), "release reference");
  await click("21 · Pending");
  await wait(() => text(table).includes("unknown"), "unknown with missing review");
  await click("25 · Reviewed");
  await wait(() => text(table).includes("supported"), "reviewed release");
  await click("30 · Corrected");
  await wait(() => text(table).includes("contradicted"), "corrected registry");
  await click("Causal bisect");
  await wait(() => text(".series-note").includes("Lead"), "localization lead");
  assert.match(text(".investigation"), /Replacing #1 published_build with "build-99" restored support/);
  assert.equal(document.querySelectorAll(table + " tr").length, 7);
  assert.match(text(table), /control.*sham.*edit.*edit.*sham.*control/);
  assert.match(text(table), /holdChangedsupportedChangedChanged/);

  let blob;
  window.URL.createObjectURL = (data) => { blob = data; return "blob:receipt"; };
  window.URL.revokeObjectURL = () => {};
  window.HTMLAnchorElement.prototype.click = function () {};
  await click("Export receipt");
  await wait(() => $(".receipt-pin code"), "detached receipt digest");
  const pin = text(".receipt-pin code");
  const canonical = await blob.text();
  assert.equal(JSON.parse(canonical).observations.length, 7);
  assert.doesNotMatch(canonical, /build-99|registry_history|fixture\/|prompt/);
  await click("Verify receipt");
  await wait(() => $('.experiment-form input[type=file]'), "verification inputs");
  const files = new window.DataTransfer();
  files.items.add(new window.File([canonical], "receipt.json"));
  const picker = $('.experiment-form input[type=file]');
  picker.files = files.files;
  picker.dispatchEvent(new window.Event("change", { bubbles: true }));
  type(".experiment-form label:nth-child(2) input", "0".repeat(64));
  await click("Recompute support");
  await wait(() => text(".experiment-lab").includes("Not verified"), "bad pin refused");
  type(".experiment-form label:nth-child(2) input", pin);
  await click("Recompute support");
  await wait(() => text(".experiment-lab").includes("7 observations"), "offline recomputation");

  await click("25 · Reviewed");
  await wait(() => text(".investigation").includes("different times"), "stale lead removed");
  assert.doesNotMatch(text(".investigation"), /restored support/);
  await click("30 · Corrected");
  await wait(() => text(".investigation").includes("restored support"), "restored trial times");

  await click("Model matrix");
  await wait(() => document.querySelectorAll(".model-choice input").length === 2, "allowed models");
  for (const box of document.querySelectorAll(".model-choice input")) box.click();
  await click("Run matrix");
  await wait(() => text(".series-note").includes("6 of 6"), "matrix");
  assert.match(text(table), /Reported: fixture\/hold/);
  assert.match(text(table), /reviewChangedunknownUnknown/);
  console.log("Evidence cuts, controlled localization, receipt roundtrip and model matrix verified.");
} finally {
  await window.happyDOM.close();
}
