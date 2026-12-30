// Verifies TanStack Router URL-as-state deep links (including across sign-in)
// and Vitro shadcn Recharts rendering across Overview, Case, and DevTools.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { afterEach, beforeEach, test } from "node:test";
import { Window } from "happy-dom";
import { Server, refund } from "./server.mjs";

const file = (name) =>
  readFileSync(new URL(`../${name}`, import.meta.url), "utf8");
const script = file("dist/app.js");
const css = file("dist/app.css");
const TOKEN = "tok_owner";
let window, document, server, main, refundCase;

const $ = (selector) => document.querySelector(selector);
const page = () => document.body.textContent.replace(/\s+/g, " ");
async function until(check, what = String(check)) {
  for (let i = 0; i < 200; i++) {
    const value = check();
    if (value) return value;
    await new Promise((done) => setTimeout(done, 10));
  }
  throw Error(`Timed out: ${what}\n${page().slice(0, 1200)}`);
}
const see = (text) => until(() => page().includes(text), text);
const button = (name) =>
  [...document.querySelectorAll("button, a")].find(
    (el) => (el.getAttribute("aria-label") ?? el.textContent).trim() === name,
  );
async function click(name) {
  (
    await until(
      () => button(name) && !button(name).disabled && button(name),
      `button ${name}`,
    )
  ).click();
}
function type(selector, value) {
  const el = $(selector);
  const proto =
    window[el.constructor.name]?.prototype ?? Object.getPrototypeOf(el);
  Object.getOwnPropertyDescriptor(proto, "value").set.call(el, value);
  el.dispatchEvent(
    new window.Event(el.tagName === "SELECT" ? "change" : "input", {
      bubbles: true,
    }),
  );
}

beforeEach(() => {
  server = new Server();
  main = server.project("Payments");
  server.token(TOKEN, "sal", { [main]: "owner" });
  refundCase = server.add(
    main,
    "sal",
    "Refund dispute",
    "import",
    refund.playback,
  ).id;
});

afterEach(() => window?.happyDOM?.close());

function boot(initialHash = "") {
  window = new Window({
    url: `http://127.0.0.1:8129/${initialHash}`,
    settings: {
      enableJavaScriptEvaluation: true,
      suppressInsecureJavaScriptEnvironmentWarning: true,
    },
  });
  document = window.document;
  document.body.innerHTML = '<div id="root"></div>';
  window.fetch = server.fetch;
  window.eval(script);
}

test("shared deep link survives sign-in and opens exact DevTools step, fork mode, and Recharts chart", async () => {
  const incidentHash = `#/${main}/devtools/run-orig?step=1&fork=1&mode=model&metric=tokens`;
  boot(incidentHash);

  // Pre-login gate explicitly confirms the incident link is preserved.
  await see("Shared link preserved");
  assert.match(page(), /step=1&fork=1&mode=model&metric=tokens/);

  await until(() => $("#token"));
  type("#token", TOKEN);
  await click("Open Studio");

  // Opens straight into the shared step, fork mode, and token chart.
  await see("Fork from step #1: retrieve_policy");
  assert.equal($("#fork-mode").value, "model");
  await until(() => $('[aria-label="Step telemetry chart"] svg'));
  assert.match(page(), /Step token profile \(tok\)/);
  assert.equal(window.location.hash, incidentHash);
});

test("Cases filters and Case two-clock cutoffs persist in URL search params and render shadcn Recharts SVGs", async () => {
  boot(`#/${main}/cases?kind=playback&status=violation&q=Refund`);
  await until(() => $("#token"));
  type("#token", TOKEN);
  await click("Open Studio");

  await see("1 of 1 case");
  assert.equal($('#main input[type="search"]').value, "Refund");
  assert.match(window.location.hash, /kind=playback/);
  assert.match(window.location.hash, /status=violation/);

  // Overview renders the stacked verdict Recharts SVG cleanly.
  window.location.hash = `#/${main}/overview`;
  await until(() => $('[aria-label="Verdict breakdown chart"] svg'));

  // Case view honors URL cutoffs & changed-only toggle and renders DiscreteClockChart SVG.
  window.location.hash = `#/${main}/case/${refundCase}?before=12&after=15&changed=1`;
  await see("Known by T15");
  await until(() => $('[aria-label="Discrete cutoff evidence chart"] svg'));
  assert.equal(button("Changes only").getAttribute("aria-pressed"), "true");
});

test("Studio CSS uses strictly Vitro chart tokens with zero neon green", () => {
  assert.match(css, /--chart-1:\s*#ff4f00/i);
  assert.doesNotMatch(css, /3ee094/i);
});
