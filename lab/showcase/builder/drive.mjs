// Test helper: run steps from stdin against a built page and print what a user would get.
// node drive.mjs PAGE.html NODE_MODULES < steps.json
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { pathToFileURL } from "node:url";

const [page, modules] = process.argv.slice(2);
const { Window } = await import(
  pathToFileURL(join(modules, "happy-dom/lib/index.js"))
);
const window = new Window({
  settings: {
    enableJavaScriptEvaluation: true,
    suppressInsecureJavaScriptEnvironmentWarning: true,
  },
});
const errors = [];
window.addEventListener("error", (event) => errors.push(event.message));
const { document } = window;
const blobs = [];
window.URL.createObjectURL = (blob) => `blob:${blobs.push(blob)}`;
window.URL.revokeObjectURL = () => {};
document.write(readFileSync(page, "utf8"));
if (errors.length) throw Error(errors.join("\n"));

const find = (selector) => {
  const el = document.querySelector(selector);
  if (!el) throw Error(`Missing ${selector}`);
  return el;
};
async function settled() {
  for (let i = 0; i < 200 && find("#pin").textContent === "Calculating"; i++)
    await new Promise((done) => setTimeout(done, 5));
}
const results = [];
for (const [action, selector, value] of JSON.parse(readFileSync(0, "utf8"))) {
  if (action === "type") {
    const el = find(selector);
    el.value = value;
    el.dispatchEvent(new window.Event("input"));
  } else if (action === "check") {
    const el = find(selector);
    el.checked = value;
    el.dispatchEvent(new window.Event("change"));
  } else if (action === "click") {
    await settled();
    find(selector).click();
  } else if (action === "text") {
    await settled();
    results.push(find(selector).textContent);
  } else if (action === "disabled") {
    await settled();
    results.push(find(selector).disabled);
  } else if (action === "download") {
    await settled();
    const count = blobs.length;
    find(selector).click();
    results.push(blobs.length > count ? await blobs.at(-1).text() : null);
  } else throw Error(`Unknown step ${action}`);
}
if (errors.length) throw Error(errors.join("\n"));
console.log(JSON.stringify(results));
await window.happyDOM.close();
