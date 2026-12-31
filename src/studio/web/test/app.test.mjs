// Runs the compiled bundle against a mocked API. Build first: npm run build && npm test
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { afterEach, beforeEach, test } from "node:test";
import { Window } from "happy-dom";
import { Server, refund } from "./server.mjs";

const file = (name) =>
  readFileSync(new URL(`../${name}`, import.meta.url), "utf8");
const html = file("dist/index.html");
const script = file("dist/app.js");
const TOKEN = "tok_owner";
let window, document, server, main, other;

const $ = (selector) => document.querySelector(selector);
const page = () => document.body.textContent.replace(/\s+/g, " ");
async function until(check, what = String(check)) {
  for (let i = 0; i < 200; i++) {
    const value = check();
    if (value) return value;
    await new Promise((done) => setTimeout(done, 10));
  }
  throw Error(`Timed out: ${what}\n${page().slice(0, 1500)}`);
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
async function login(token = TOKEN) {
  await until(() => $("#token"));
  type("#token", token);
  await click("Open Studio");
}
const go = (view, id = "", project = main) => {
  window.location.hash = `#/${project}/${view}${id && `/${id}`}`;
};
const writes = () => server.calls.filter((c) => c.init.method === "POST");
const poll = () => document.dispatchEvent(new window.Event("visibilitychange"));

const capture = {
  format: "vitryc-capture-1",
  run: "order-42",
  source: "example",
  status: "error",
  duration_ms: 900,
  spans: [
    {
      name: "lookup",
      kind: "tool",
      status: "error",
      duration_ms: 300,
      input_tokens: null,
      output_tokens: null,
    },
    {
      name: "answer",
      kind: "model",
      status: "ok",
      duration_ms: 600,
      input_tokens: 10,
      output_tokens: 0,
    },
  ],
};

let refundCase, runCase;
beforeEach(async () => {
  server = new Server();
  main = server.project("Refunds");
  other = server.project("Releases", "Contoso");
  server.token(TOKEN, "sal", { [main]: "owner", [other]: "viewer" });
  refundCase = server.add(
    main,
    "sal",
    "Refund dispute",
    "import",
    refund.playback,
  ).id;
  runCase = server.add(main, "worker", "order-42", "example", capture).id;
  window = new Window({
    url: "http://127.0.0.1:8129/",
    settings: {
      enableJavaScriptEvaluation: true,
      suppressInsecureJavaScriptEnvironmentWarning: true,
    },
  });
  document = window.document;
  document.body.innerHTML = '<div id="root"></div>';
  window.fetch = server.fetch;
  window.eval(script);
});
afterEach(() => window.happyDOM.close());

test("the page has no inline code and loads only the three agreed files", () => {
  assert.doesNotMatch(html, /<style|\sstyle=|\son\w+=|<script(?![^>]*\ssrc=)/);
  assert.deepEqual(
    [...html.matchAll(/(?:src|href)="([^"]+)"/g)].map((m) => m[1]),
    ["/icon.svg", "/favicon.ico", "/apple-icon.png", "/app.css", "/app.js"],
  );
  const urls = [...file("dist/app.css").matchAll(/url\(([^)]+)\)/g)].map((m) =>
    m[1].replace(/["']/g, ""),
  );
  assert.deepEqual(urls, ["/geist.woff2", "/geist-mono.woff2", "/doto.woff2"]);
  assert.match(script, /SIL OPEN FONT LICENSE/);
});

test("a rejected token explains itself; an accepted one opens the overview and stays out of storage", async () => {
  await login("wrong");
  await see("Token not accepted");
  assert.match(page(), /owner token from the terminal/);
  await login();
  await see("Needs attention");
  await see("Refund dispute");
  assert.match(page(), /A run that finished is not cleared by policy/);
  assert.equal(
    server.calls.at(-1).init.headers.Authorization,
    `Bearer ${TOKEN}`,
  );
  assert.equal(server.calls.at(-1).init.credentials, "omit");
  assert.ok(!JSON.stringify({ ...window.localStorage }).includes(TOKEN));
  assert.ok(!window.location.href.includes(TOKEN));
  assert.equal($("#token"), null);
});

test("the overview guides to the seeded example, never to a user's own case", async () => {
  server.add(main, "sal", "Processor correction", "import", refund.playback);
  await login();
  await see("Recent activity");
  assert.equal(button("Open the example"), undefined);
  const { id } = server.add(
    main,
    "sal",
    "Processor correction",
    "demo",
    refund.playback,
  );
  poll();
  await click("Open the example");
  await see("Two clocks");
  assert.ok(window.location.hash.endsWith(id));
});

const openDropdown = async (label, doc = document) => {
  const trigger = await until(
    () =>
      [...doc.querySelectorAll("button")].find(
        (b) => (b.getAttribute("aria-label") ?? b.textContent).trim() === label,
      ),
    `dropdown ${label}`,
  );
  trigger.dispatchEvent(
    new doc.defaultView.PointerEvent("pointerdown", {
      button: 0,
      ctrlKey: false,
      bubbles: true,
    }),
  );
  trigger.click();
};

const pickMenuItem = async (text, doc = document) => {
  const item = await until(
    () =>
      [...doc.querySelectorAll('[role="menuitem"]')].find((el) =>
        el.textContent.includes(text),
      ),
    `menuitem ${text}`,
  );
  item.click();
};

test("search jumps to a case; filters and project switching scope the list", async () => {
  await login();
  await see("Recent activity");
  await click("Search Studio (Command K)");
  await until(() => $('input[aria-label="Search Studio"]'));
  type('input[aria-label="Search Studio"]', "order-42");
  await until(
    () => document.querySelectorAll('[role="listbox"] [role="option"]').length === 1,
  );
  $('[role="listbox"] [role="option"] button').click();
  await see("Capture timeline");
  assert.ok(window.location.hash.endsWith(runCase));
  go("cases");
  await see("2 cases");
  await click("Policy playbacks");
  await see("1 of 2 cases");
  await openDropdown("Switch workspace");
  await pickMenuItem("Releases");
  await see("No cases yet");
  assert.doesNotMatch(page(), /order-42/);
  assert.equal(button("Import"), undefined);
});

test("owners can issue a writer token once and remove the selected membership", async () => {
  let members = [];
  server.hook = (path, init) => {
    if (!path.endsWith("/members")) return;
    if (!init.body) return [200, { members }];
    const body = JSON.parse(init.body);
    if (body.remove) {
      assert.equal(body.remove, "member-id");
      members = [];
      return [200, { removed: "sample-app" }];
    }
    assert.deepEqual(body, { actor: "sample-app", role: "writer" });
    members = [{ id: "member-id", ...body }];
    return [200, { token: "sample-only-once" }];
  };
  await login();
  go("connect", "", main);
  window.location.hash = `#/${main}/connect?tab=access`;
  await click("Manage");
  await until(() => $(".access-list input"));
  type(".access-list input", "sample-app");
  type(".access-list select", "writer");
  await click("Issue token");
  await see("sample-only-once");
  await click("Hide token");
  await click("Remove");
  await click("Confirm removal");
  await until(() => !button("Remove"));
  assert.doesNotMatch(page(), /sample-only-once/);
});

test("playback shows both clocks and the evidence that changed", async () => {
  await login();
  go("case", refundCase);
  await see("Two clocks");
  assert.match($(".finding").textContent, /Latest finding.*T15Violation/);
  assert.match(page(), /The action is at T10/);
  assert.equal(document.querySelectorAll(".cutoffs button").length, 3);
  assert.match($("tr.changed").textContent, /cents42002400/);
  await click("Known by T12: Clear");
  await see("1 record changed between T10 and T12");
  assert.match(
    $(".finding").textContent,
    /Finding at this cutoff.*T12Clear.*Latest finding: Violation, known by T15/,
  );
  const style = document.createElement("style");
  style.textContent = file("dist/app.css");
  document.head.append(style);
  const seen = $(".event.hollow.fresh");
  const future = $(".event.hollow.later");
  assert.equal(seen.style.gridColumn, future.style.gridColumn);
  assert.ok(
    Number(window.getComputedStyle(seen).zIndex) >
      Number(window.getComputedStyle(future).zIndex),
  );
  assert.equal(
    button("Known by T12: Clear").getAttribute("aria-pressed"),
    "true",
  );
  await click("Changes only");
  assert.doesNotMatch($(".diff").textContent, /Approvals/);
  assert.match($(".composer").textContent, /Covers T10 → T12/);
});

const chain = () =>
  [...document.querySelectorAll(".chain-list button")].map((el) =>
    [...el.querySelectorAll("b, small, .mono")]
      .map((part) => part.textContent)
      .join(" "),
  );
const press = (key) =>
  document.activeElement.dispatchEvent(
    new window.KeyboardEvent("keydown", { key, bubbles: true }),
  );

test("the playback chain stacks known revisions newest first and hides later ones", async () => {
  await login();
  go("case", refundCase);
  await see("Action chain");
  assert.deepEqual(chain(), [
    "receipt Processor · known T15 Revised",
    "receipt Processor · known T12 Superseded",
    "approval Approvals · known T9",
  ]);
  assert.match($(".chain-detail").textContent, /2400was 4200/);
  assert.equal(document.querySelectorAll(".related").length, 1);
  await click("approval");
  await until(() => /Needed byreceipt/.test($(".chain-detail").textContent));
  assert.equal(document.activeElement, $(".chain-list [aria-pressed=true]"));
  await click("Known by T12: Clear");
  await until(() => chain().length === 2);
  assert.deepEqual(chain(), [
    "receipt Processor · known T12",
    "approval Approvals · known T9",
  ]);
  await click("receipt");
  await until(() => /4200/.test($(".chain-detail").textContent));
  assert.doesNotMatch($(".chain").textContent, /2400|T15|uperseded/);
});

test("the span chain reads upward in recorded order and works from the keyboard", async () => {
  await login();
  go("case", runCase);
  await see("Action chain");
  assert.deepEqual(chain(), [
    "answer model · 600 ms 02",
    "lookup tool · 300 ms 01",
  ]);
  assert.match(page(), /recorded order, not dependency/);
  $(".chain-list button").focus();
  press("ArrowDown");
  await until(() => $(".chain-detail h3").textContent === "lookup");
  assert.match($(".chain-detail").textContent, /Input tokensNot reported/);
  assert.match(document.activeElement.textContent, /lookup/);
  press("Home");
  await until(() => $(".chain-detail h3").textContent === "answer");
});

test("captures report unmeasured tokens as missing, not zero", async () => {
  await login();
  go("case", runCase);
  await see("Capture timeline");
  assert.match($(".tiles").textContent, /Input tokens10Reported spans only/);
  assert.match(page(), /not policy clearance/);
});

test("a note is attributed and sent with the pin, version and cutoffs", async () => {
  await login();
  go("case", refundCase);
  await see("Add a note");
  type("#note", "Receipt was corrected to 2400.");
  $('input[value="escalate"]').click();
  await click("Save and escalate");
  await see("Note #1 saved");
  await until(
    () =>
      $(".thread blockquote")?.textContent === "Receipt was corrected to 2400.",
  );
  assert.match($(".thread").textContent, /sal/);
  const body = JSON.parse(writes()[0].init.body);
  assert.match(
    body.submission,
    /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/,
  );
  assert.deepEqual(
    [body.expected_version, body.before, body.after, body.disposition],
    [0, 12, 15, "escalate"],
  );
  assert.equal(
    body.pin,
    "7f12812a054313f49f2cbed74be26a9b75c7ccffb0efb2d456a76e18da1c2152",
  );
  assert.equal($("#note").value, "");
});

const teammate = (submission) => {
  const { pin } = server.projects.get(main).cases.get(refundCase);
  server.review(main, refundCase, "nik", {
    submission,
    expected_version: 0,
    pin,
    before: 10,
    after: 12,
    disposition: "open",
    note: "Checking with ops.",
  });
};

test("a teammate's note arriving by poll keeps the draft and must be read first", async () => {
  await login();
  go("case", refundCase);
  await see("Add a note");
  type("#note", "My draft");
  teammate("a");
  poll();
  await see("This case changed while you were writing");
  await see("Checking with ops.");
  assert.equal($("#note").value, "My draft");
  assert.ok(button("Save note").disabled);
  await click("I’ve read the update");
  await click("Save note");
  await see("Note #2 saved");
  assert.equal(JSON.parse(writes()[0].init.body).expected_version, 1);
});

test("a stale submission gets a conflict without losing the draft", async () => {
  await login();
  go("case", refundCase);
  await see("Add a note");
  type("#note", "My draft");
  teammate("b");
  await click("Save note");
  await see("This case changed while you were writing");
  assert.equal($("#note").value, "My draft");
  assert.equal(
    server.projects.get(main).cases.get(refundCase).reviews.length,
    1,
  );
});

test("a lost response is retried with the identical request and stored once", async () => {
  await login();
  go("case", refundCase);
  await see("Add a note");
  type("#note", "Stored, but the reply was lost.");
  server.hook = (path, init) => {
    if (init.method !== "POST") return;
    server.hook = null;
    server.handle(path, init);
    throw Error("connection reset");
  };
  await click("Save note");
  await see("Not confirmed.");
  assert.ok($("#note").readOnly);
  await see("Stored, but the reply was lost.");
  await click("Retry same note");
  await see("Note #1 saved");
  assert.equal(writes().length, 2);
  assert.equal(writes()[0].init.body, writes()[1].init.body);
  assert.equal(
    server.projects.get(main).cases.get(refundCase).reviews.length,
    1,
  );
});

test("losing the active project never requests its case in another project", async () => {
  await login();
  go("case", refundCase);
  await see("Two clocks");
  delete server.tokens.get(TOKEN).roles[main];
  poll();
  await until(
    () =>
      document
        .querySelector('[aria-label="Switch workspace"]')
        ?.getAttribute("data-active-project") === other,
  );
  await see("No cases yet");
  assert.ok(
    !server.calls.some(({ path }) =>
      path.endsWith(`/${other}/cases/${refundCase}`),
    ),
  );
});

test("revoked access clears the workspace", async () => {
  await login();
  go("case", refundCase);
  await see("Two clocks");
  server.tokens.delete(TOKEN);
  poll();
  await see("Your access ended");
  assert.equal(window.location.hash, "");
  assert.doesNotMatch(page(), /Refund dispute|order-42/);
});

test("sign-out warns about unsent notes, then clears everything", async () => {
  await login();
  go("case", refundCase);
  await see("Add a note");
  type("#note", "Unsent");
  await openDropdown("Account menu");
  await pickMenuItem("Sign out");
  await see("One unsent note will be lost");
  type("#note", "");
  await until(() => !button("Discard & sign out"));
  type("#note", "New draft");
  await until(() => !button("Save note").disabled);
  assert.equal(button("Discard & sign out"), undefined);
  await openDropdown("Account menu");
  await pickMenuItem("Sign out");
  await see("One unsent note will be lost");
  await click("Discard & sign out");
  await until(() => $("#token"));
  assert.doesNotMatch(page(), /Refund dispute/);
  assert.equal(window.location.hash, "");
});

test("roles limit the workspace: viewers read, writers only upload", async () => {
  server.token("tok_viewer", "brad", { [main]: "viewer" });
  await login("tok_viewer");
  go("case", refundCase);
  await see("Your viewer role can read notes");
  assert.equal($("#note"), null);
  go("connect");
  await see("Your viewer token can’t upload");
  await openDropdown("Account menu");
  await pickMenuItem("Sign out");
  server.token("tok_writer", "worker", { [main]: "writer" });
  server.calls.length = 0;
  await login("tok_writer");
  await see("Capture JSON");
  await click("Fill in an example");
  await click("Check and import");
  await see("Stored.");
  assert.deepEqual(
    server.calls.map((c) => c.path.split("/").at(-1)),
    ["me", "captures"],
  );
});

test("an owner goes from an empty project to a working case in one click", async () => {
  server.tokens.get(TOKEN).roles = { [server.project("Fresh")]: "owner" };
  await login();
  await click("Add the example case");
  await see("Two clocks");
});

test("imports keep exact integers and explain bad input before sending", async () => {
  await login();
  go("import");
  await see("Trace JSON");
  type(".json textarea", '{"events":[');
  await click("Check and import");
  await see("isn’t valid JSON");
  type(".json textarea", '{"run":"r","events":[],"big":9007199254740993123}');
  const [at, known] = document.querySelectorAll(".fields input");
  at.id = "at";
  known.id = "known";
  type("#at", "10");
  type("#known", "9");
  await click("Check and import");
  await see("can’t be earlier");
  assert.equal(writes().length, 0);
  type("#known", "15");
  await click("Check and import");
  await see("Stored.");
  assert.match(writes()[0].init.body, /9007199254740993123/);
  await click("Captured run");
  type(".json textarea", JSON.stringify({ ...capture, prompt: "secret" }));
  await click("Check and import");
  await see("unsupported fields: prompt");
  assert.equal(writes().length, 1);
});

test("the report downloads as JSON and a failed refresh keeps the last data", async () => {
  let blob, name;
  window.URL.createObjectURL = (value) => ((blob = value), "blob:report");
  window.HTMLAnchorElement.prototype.click = function () {
    name = this.download;
  };
  await login();
  await see("Recent activity");
  await click("Export report");
  await see("Report ready");
  assert.match(name, /^vitryc-report-refunds-\d{4}-\d\d-\d\d\.json$/);
  assert.deepEqual(JSON.parse(await blob.text()), {
    kind: { playback: 1, capture: 1 },
  });
  server.hook = () => {
    throw Error("offline");
  };
  poll();
  await see("Reconnecting");
  assert.match(page(), /Refund dispute/);
});

test("connect gives a ready Python example and links the offline tools", async () => {
  await login();
  go("connect");
  await see("Send runs from Python");
  assert.match(page(), /Don’t put your owner token in an app/);
  const code = [...document.querySelectorAll(".snippet code")]
    .map((el) => el.textContent)
    .find((txt) => txt.includes("base_url="));
  assert.ok(
    code && code.includes('base_url="http://127.0.0.1:8129"') && code.includes(main),
    "Python connect snippet includes base_url and project id",
  );
  assert.ok(!code.includes(TOKEN));
  assert.match(page(), /LangChain & LangGraph/);
  assert.ok(page().includes(`/api/projects/${main}/graphql`));
  assert.match(page(), /make pilot-example/);
  assert.match(page(), /check-actions/);
  assert.match(page(), /check-json/);
  assert.match(page(), /vitryc mcp/);
  assert.deepEqual(
    [...document.querySelectorAll('[data-slot="sidebar"] .tools a')].map((a) =>
      a.getAttribute("href"),
    ),
    process.env.STUDIO_TOOLS
      ? ["Studio", "Builder", "Neural", "Pilot"].map((n) => `/tools/${n}.html`)
      : [],
  );
});

test("devtools inspects executions, opens embedded GraphQL docs, and forks with diff", async () => {
  await login();
  go("devtools");
  await see("Controlled experiments");
  await see("retrieve_policy");
  await see("Refresh");
  await see("Causal forking canvas");
  await see("refund-agent");
  await see("db_lookup");
  // Neural Lab stays hidden from the sidebar until an open-weight model is connected
  assert.equal($('[data-slot="sidebar"] a[href*="/neural"]'), null);

  // Toggle official shadcn sidebar-07 collapse-to-icon state
  assert.equal($('[data-slot="sidebar"]').getAttribute("data-state"), "expanded");
  await click("Toggle Sidebar");
  assert.equal($('[data-slot="sidebar"]').getAttribute("data-state"), "collapsed");
  await click("Toggle Sidebar");
  assert.equal($('[data-slot="sidebar"]').getAttribute("data-state"), "expanded");

  // Connect an open-weight model in Connect -> Open-Weight Models to unlock Neural Lab inside Studio
  window.location.hash = `#/${main}/connect?tab=models`;
  await see("Open-Weight Model Connection");
  await click("Connect & Enable Neural Lab");
  const lab = await until(() => $('[data-slot="sidebar"] a[href*="/neural"]'));
  assert.match(lab.textContent, /Neural Lab/);
  assert.equal(lab.getAttribute("href"), `#/${main}/neural`);
  go("neural");
  await see("Open-Weight Connected");
  await see("Counterfactual prompt pair");
  await see("Layer × Token causal tracing heatmap");
  assert.equal($("iframe"), null, "Neural Lab must be native React/shadcn, never an iframe");
  go("devtools");
  await see("Controlled experiments");
  await see("retrieve_policy");

  // GraphiQL Explorer routes directly to the project's GraphQL Yoga GraphiQL endpoint
  const graphiql = $(`a[href="/api/projects/${encodeURIComponent(main)}/graphql"]`);
  assert.ok(graphiql, "GraphiQL Explorer link is present");
  assert.match(graphiql.textContent, /GraphiQL Explorer/);
  assert.equal(graphiql.target, "_blank");

  // Select retrieve_policy step and fork from it
  document.querySelectorAll(".span-node")[1].click();
  await click("Fork from retrieve_policy");
  await see("Fork from step #1: retrieve_policy");
  type("#fork-overrides", "{");
  await click("Run Fork & Compare");
  await see("Invalid JSON");
  const forks = () => writes().map(c => JSON.parse(c.init.body)).filter(b => b.query?.includes("forkRun"));
  assert.equal(forks().length, 0);
  type("#fork-mode", "advanced");
  await until(() => $(".fork-opt-in input"));
  $(".fork-opt-in input").click();
  document.querySelectorAll(".span-node")[0].click();
  await until(() => !$("#fork-mode"));
  document.querySelectorAll(".span-node")[1].click();
  await click("Fork from retrieve_policy");
  await until(() => $("#fork-overrides"));
  assert.equal($("#fork-mode").value, "output");
  type("#fork-overrides", '{"limit":5000}');
  await click("Run Fork & Compare");
  await see("Original vs. Fork Comparison");
  assert.match(page(), /1 replayed · 1 diverged/);
  assert.match(page(), /3810 \(-470\)/);
  assert.equal(forks().length, 1);
  const { fromSpan, allowSideEffects, overridesJson } = forks()[0].variables.input;
  assert.equal(fromSpan, "sp-1");
  assert.equal(allowSideEffects, false);
  assert.deepEqual(JSON.parse(overridesJson), { "sp-1": { output: { limit: 5000 } } });
  assert.equal(window.location.hash, `#/${main}/devtools/run-fork-1`);
});

test("local-first loopback session opens Studio without pasting a token, and sign-out stays signed out", async () => {
  const localWin = new Window({
    url: "http://127.0.0.1:8129/",
    settings: {
      enableJavaScriptEvaluation: true,
      suppressInsecureJavaScriptEnvironmentWarning: true,
    },
  });
  try {
    const localDoc = localWin.document;
    localDoc.body.innerHTML = '<div id="root"></div>';
    server.hook = (path) => {
      if (path === "/api/local-session") return [200, { mode: "local-first", token: TOKEN }];
    };
    localWin.fetch = server.fetch;
    localWin.eval(script);
    await until(() => localDoc.body.textContent.includes("Refund dispute"), "auto-opened overview");
    assert.equal(localDoc.querySelector("#token"), null);
    await openDropdown("Account menu", localDoc);
    await pickMenuItem("Sign out", localDoc);
    await until(() => localDoc.querySelector("#token"), "login gate after explicit sign-out");
  } finally {
    server.hook = null;
    localWin.happyDOM.close();
  }
});
