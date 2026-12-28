"use strict";
/** @typedef {{before:number,after:number,previous:string,current:string,note:string,disposition:string}} Review */
/** @typedef {{reviewer:string,pin:string,entries:{reviewer:string,review:Review}[]}} HistoryResponse */
/** @param {string} id */
function el(id) {
  const node = document.getElementById(id);
  if (!node) throw Error(`Missing element: ${id}`);
  return node;
}
const desk = /** @type {HTMLElement} */ (document.querySelector("main"));
const fileInput = /** @type {HTMLInputElement} */ (el("file"));
const tokenInput = /** @type {HTMLInputElement} */ (el("token"));
const projectInput = /** @type {HTMLSelectElement} */ (el("project"));
const submitButton = /** @type {HTMLButtonElement} */ (el("submit"));
const controls =
  /** @type {NodeListOf<HTMLInputElement | HTMLButtonElement | HTMLSelectElement>} */ (
    document.querySelectorAll("button,input,select")
  );
let token = "",
  project = "",
  version = 0,
  key = "",
  busy = false;
function signOut() {
  token = key = "";
  desk.hidden = true;
  el("entries").replaceChildren();
  for (const id of ["pin", "identity", "notification", "status"])
    el(id).textContent = "";
  fileInput.value = tokenInput.value = "";
  el("login").hidden = false;
}
window.addEventListener("pagehide", signOut);
el("exit").onclick = signOut;
class AccessDenied extends Error {}
/** @param {'packet'|'history'|'versions'|'reviews'} route @param {File} [file] */
async function api(route, file) {
  const active = token;
  const headers = { Authorization: `Bearer ${active}` };
  if (file)
    Object.assign(headers, {
      "Content-Type": "application/json",
      "X-Expected-Version": String(version),
      "X-Submission": key,
    });
  const response = await fetch(`/projects/${project}/${route}`, {
    headers,
    method: file ? "POST" : "GET",
    body: file,
    redirect: "error",
    credentials: "omit",
  });
  if (active !== token) throw Error("Session changed.");
  if ([401, 403].includes(response.status)) {
    signOut();
    throw new AccessDenied(
      "Access denied. Check the project and reviewer token.",
    );
  }
  if (response.status === 409)
    throw Error(
      "History or submission changed. Refresh and check the existing notes before resubmitting.",
    );
  if (response.status === 400 || response.status === 413)
    throw Error(
      "Invalid review. Choose a matching Studio export (up to 32 KiB).",
    );
  if (!response.ok)
    throw Error("Service unavailable. Refresh to check history.");
  return response;
}
/** @param {() => Promise<void>} action */
async function run(action) {
  if (busy) return;
  busy = true;
  el("status").textContent = "";
  controls.forEach((item) => (item.disabled = true));
  try {
    await action();
  } catch (error) {
    el("status").textContent =
      error instanceof Error ? error.message : "Request failed.";
  } finally {
    busy = false;
    controls.forEach((item) => (item.disabled = false));
    submitButton.disabled = !key;
  }
}
async function refresh() {
  /** @type {HistoryResponse} */
  const data = await (await api("history")).json();
  if (!token) return;
  version = data.entries.length;
  el("identity").textContent =
    `${project} / ${data.reviewer} · version ${version}`;
  el("pin").textContent = data.pin;
  el("entries").replaceChildren(
    ...data.entries.map(({ reviewer, review: r }) => {
      const row = document.createElement("li");
      row.textContent = `${reviewer} · ${r.disposition} · T${r.before} ${r.previous} → T${r.after} ${r.current}\n${r.note}`;
      return row;
    }),
  );
  fileInput.value = key = "";
  el("login").hidden = true;
  desk.hidden = false;
  await notify();
}
async function notify() {
  const active = token;
  try {
    const { versions } = await (await api("versions")).json();
    if (active !== token) return;
    el("notification").textContent =
      versions === null
        ? "PostgreSQL only · refresh for new reviews."
        : versions.length > version
          ? "New reviews available · refresh history."
          : `Electric reports ${versions.length} reviews · may lag.`;
  } catch (error) {
    if (error instanceof AccessDenied) throw error;
    if (active === token)
      el("notification").textContent = "Notifications unavailable.";
  }
}
el("login").onsubmit = (event) => {
  event.preventDefault();
  project = projectInput.value;
  token = tokenInput.value.trim();
  tokenInput.value = "";
  run(refresh);
};
el("refresh").onclick = () => run(refresh);
el("download").onclick = () =>
  run(async () => {
    const url = URL.createObjectURL(await (await api("packet")).blob());
    const link = document.createElement("a");
    link.href = url;
    link.download = "dispute-S17.json";
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  });
fileInput.onchange = () => {
  key = fileInput.files?.length ? crypto.randomUUID() : "";
  submitButton.disabled = !key;
};
submitButton.onclick = () =>
  run(async () => {
    const file = fileInput.files?.[0];
    if (!file || !key) throw Error("Select a Studio review.");
    await api("reviews", file);
    fileInput.value = key = "";
    await refresh();
    el("status").textContent = "Review recorded.";
  });
async function poll() {
  if (!desk.hidden && !busy && !document.hidden) {
    try {
      await notify();
    } catch {
      el("status").textContent = "Access denied.";
    }
  }
  setTimeout(poll, 5000);
}
setTimeout(poll, 5000);
