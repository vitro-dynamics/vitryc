// Run only against trusted local builds; Happy DOM executes the inline script.
import assert from "node:assert/strict";
import { readFileSync, writeFileSync } from "node:fs";
const { Window } = await import(process.argv[3] || "happy-dom");
const window = new Window({ settings: { enableJavaScriptEvaluation: true } });
const { document } = window;
const el = (id) => document.getElementById(id);
const click = (id) => el(id).click();
function select(id, value) {
  el(id).value = value;
  el(id).dispatchEvent(new window.Event("change"));
}
async function exported(id = "export") {
  let data;
  window.URL.createObjectURL = (blob) => {
    data = blob;
    return "blob:offline";
  };
  window.HTMLAnchorElement.prototype.click = function () {
    assert.match(this.download, /\.json$/);
  };
  click(id);
  return JSON.parse(await data.text());
}
try {
  document.write(readFileSync(process.argv[2], "utf8"));
  click("playground");
  assert.equal(el("bench").hidden, false);
  assert.match(el("conclusion").textContent, /Replicated exchange: channel-3/);
  const studies = [await exported("saveStudy")];
  for (const preset of ["distributed", "collateral", "clean"]) {
    select("preset", preset);
    assert.match(el("pending").textContent, /Not run/);
    click("execute");
    assert.match(el("conclusion").textContent, /No selective/);
    studies.push(await exported("saveStudy"));
  }
  click("unit-6");
  el("weight").value = "48";
  el("weight").dispatchEvent(new window.Event("input"));
  click("execute");
  assert.match(el("conclusion").textContent, /No selective/);
  assert.match(el("benchStats").textContent, /4 \/ 4/);
  studies.push(await exported("saveStudy"));
  el("weight").value = "85";
  el("weight").dispatchEvent(new window.Event("input"));
  click("execute");
  assert.match(el("conclusion").textContent, /channel-6/);
  studies.push(await exported("saveStudy"));
  if (process.argv[4]) writeFileSync(process.argv[4], JSON.stringify(studies));
  click("experiment-1");
  assert.equal(el("weightValue").textContent, "1.00");
  assert.deepEqual(await exported("saveStudy"), studies[0]);
  click("prompts");
  assert.equal(el("designer").hidden, false);
  click("sweep");
  assert.equal(document.querySelectorAll("#matrix button").length, 36);
  const first = await exported();
  assert.equal(first.assessment.id, "discovery/b17-21/2502-target-denial");
  assert.equal(first.assessment.outcome, "Regression");
  assert.ok(
    first.assessment.nativeMargin > 0 && first.assessment.comparedMargin < 0,
  );
  const attempts = () => [...el("attempts").querySelectorAll("button")];
  const active = () => el("attempts").querySelector('[aria-pressed="true"]');
  assert.deepEqual(
    attempts().map((b) => b.dataset.key),
    ["except-b17-21", "b17-21", "full", "identity", "native"],
  );
  assert.equal(active().querySelectorAll(".swapped").length, 5);
  assert.equal(active().querySelectorAll(".beads i").length, 40);
  assert.equal(el("blockNo").textContent, "17");
  assert.match(el("blockRole").textContent, /Donor/);
  assert.match(el("node").textContent, /A · supported/);
  active().querySelector(".beads").children[16].click();
  assert.equal(el("blockNo").textContent, "16");
  assert.match(el("blockRole").textContent, /Recipient/);
  attempts().at(-1).click();
  assert.equal(active().dataset.key, "native");
  assert.match(el("node").textContent, /B · contradicted/);
  assert.equal(
    (await exported()).inspected.id,
    "discovery/native/2502-target-denial",
  );
  assert.match(el("nodePrompt").textContent, /Balance 2502 cents/);
  assert.match(
    el("attemptLog").textContent,
    /discovery\/native\/2502-target-denial/,
  );
  click("scope");
  assert.equal(
    attempts().length,
    Object.keys(first.panel.rows[first.caseId].scores).length,
  );
  const lines = attempts().map(
    (b) => first.panel.rows[first.caseId].attempts[b.dataset.key].line,
  );
  assert.ok(lines.every((line, i) => i === 0 || line < lines[i - 1]));
  click("scope");
  assert.equal(active().dataset.key, "native");
  click("reverse");
  assert.match(el("result").textContent, /Correction/);
  click("cell-b18-21");
  assert.equal(el("cell-b18-21").textContent, "7");
  assert.match(el("scores").textContent, /Not tested/);
  assert.equal(attempts().length, 4); // No complement test for this site.
  select("split", "replication");
  assert.equal(document.querySelectorAll("#matrix button").length, 3);
  assert.equal(el("cell-b18-21"), null);
  select("filter", "Regressions");
  assert.equal(el("case").options.length, 4);
  const previous = el("case").value;
  click("next");
  assert.notEqual(el("case").value, previous);
  click("jump");
  const control = await exported();
  assert.equal(control.comparison.length, 6);
  assert.equal(control.matching.length, 4);
  assert.equal(control.caseId, "1637-amount/left");
  assert.equal(control.assessment.outcome, "Regression");
  click("drift");
  const invalid = await exported();
  assert.equal(invalid.gate, "invalid_identity");
  assert.equal(active().dataset.key, "identity");
  assert.match(el("node").textContent, /Invalid run/);
  assert.equal(invalid.assessment.id, "replication/identity/5746-amount/right");
  assert.equal(invalid.assessment.outcome, "Identity drift");
  click("run-1");
  assert.equal(el("case").value, invalid.caseId);
  assert.equal((await exported()).assessment.identity, "B");
  click("controls");
  assert.ok(el("replays").hidden);
  const known = await exported();
  assert.deepEqual(known.trial.selected, known.trial.expected);
  assert.equal(known.trial.selected.length, 1);
  for (const family of ["distributed", "clean", "collateral"]) {
    click(family);
    assert.deepEqual((await exported()).trial.selected, []);
  }
  select("trial", "63");
  select("split", "replication");
  assert.equal((await exported()).trialNumber, 64);
  assert.equal(el("channels").children.length, 8);
  console.log(
    "Neural Studio: interval, regression, failed execution, calibration and JSON checks passed",
  );
} finally {
  await window.happyDOM.close();
}
