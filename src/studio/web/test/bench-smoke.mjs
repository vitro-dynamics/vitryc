// Run only against trusted local builds; Happy DOM executes the inline script.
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
} finally {
  await window.happyDOM.close();
}
