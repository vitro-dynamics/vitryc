type Split = "discovery" | "replication";
const letters = ["A", "B", "C"];
const defaultPanel: unknown = JSON.parse(
  document.getElementById("panel-data")!.textContent!,
);
const el = (id: string) => document.getElementById(id)!;
const select = (id: string) => el(id) as HTMLSelectElement;
const button = (id: string) => el(id) as HTMLButtonElement;
const set = (id: string, text: string) => {
  el(id).textContent = text;
};
function add(parent: HTMLElement, tag: string, text: string, cls = "") {
  const node = document.createElement(tag);
  node.textContent = text;
  node.className = cls;
  parent.append(node);
  return node;
}
function choice(
  parent: HTMLElement,
  label: string,
  active: boolean,
  onClick: () => void,
  cls = "",
) {
  const node = add(parent, "button", label, cls);
  node.setAttribute("aria-pressed", String(active));
  node.onclick = onClick;
  return node;
}
function option(id: string, value: string, text: string, disabled = false) {
  const item = document.createElement("option");
  item.value = value;
  item.textContent = text;
  item.disabled = disabled;
  select(id).append(item);
}
function saveJson(data: object, filename: string) {
  const url = URL.createObjectURL(
    new Blob([JSON.stringify(data, null, 2) + "\n"], {
      type: "application/json",
    }),
  );
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.append(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 10000);
  set("feedback", `Download requested · ${filename}`);
}

const playgroundConfig = initBench();
const designer = initDesigner();
const quickSettings = initQuick();
const canvasLab = initCanvas();

const tabs = {
  canvasTab: [
    "canvasPage",
    "Experiment canvas",
    "Read from the bottom up. Select a node to inspect it. Connect ports, compare block ranges and run both panels.",
  ],
  playground: [
    "bench",
    "Synthetic network",
    "Adjust a channel and rerun the experiment. A control failure rules out a selective result.",
  ],
  prompts: [
    "designer",
    "Matched pairs",
    "Design target and control pairs. Send a snapshot to Canvas or export the panel for a local checkpoint.",
  ],
} as const;
function openTab(tab: keyof typeof tabs) {
  for (const [id, [page]] of Object.entries(tabs)) {
    el(page).hidden = tab !== id;
    button(id).setAttribute("aria-pressed", String(tab === id));
  }
  set("mode", tabs[tab][1]);
  set("intro", tabs[tab][2]);
  set("feedback", "");
  if (tab === "canvasTab") canvasLab.refresh();
}
for (const tab of Object.keys(tabs) as (keyof typeof tabs)[])
  button(tab).onclick = () => openTab(tab);

function showQuick(on: boolean) {
  el("quick").hidden = !on;
  el("quickTab").hidden = on;
  el("workbench").hidden = on;
}
let returning = false;
button("quickTab").onclick = () => {
  returning = true;
  showQuick(true);
  button("q-lab").lastChild!.textContent = "Return to lab";
  button("q-swap").focus();
};
button("q-lab").onclick = () => {
  showQuick(false);
  openTab("canvasTab");
  if (!returning) canvasLab.loadRefund(quickSettings());
  button("canvasTab").focus();
};
showQuick(location.hostname !== "127.0.0.1" || location.pathname !== "/");
openTab("canvasTab");
