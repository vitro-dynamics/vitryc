type Split = "discovery" | "replication";
const letters = ["A", "B", "C"];
const studyPanels: { transfer: unknown; reference: unknown } = JSON.parse(
  document.getElementById("panel-data")!.textContent!,
);
const defaultPanel = studyPanels.transfer;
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
    "Select a node to edit it. Run the graph to test both discovery and replication.",
  ],
  playground: [
    "bench",
    "Playground",
    "Simulation · Adjust the network and test whether a single channel moves the answers without affecting controls.",
  ],
  prompts: [
    "designer",
    "Prompt designer",
    "Write matched prompts, then send the pairs to Canvas or export them for a local checkpoint.",
  ],
  resultsTab: [
    "resultsPage",
    "Validation results",
    "Compare both panels for each intervention. Results apply only to the tested pairs and model.",
  ],
} as const;
const menuOpener = document.querySelector<HTMLButtonElement>(".opener")!;
const closer = document.querySelector<HTMLButtonElement>(".closer")!;
const shade = document.querySelector<HTMLButtonElement>(".shade")!;
const themeToggle = document.getElementById("themeToggle") as HTMLButtonElement | null;
function applyTheme(theme: "light" | "dark") {
  document.documentElement.dataset.theme = theme;
  if (!themeToggle) return;
  const next = theme === "dark" ? "light" : "dark";
  themeToggle.setAttribute("aria-label", `Use ${next} theme`);
  themeToggle.setAttribute("title", `Use ${next} theme`);
}
{
  let saved: "light" | "dark" = "light";
  try {
    if (localStorage.getItem("vitryc-theme") === "dark") saved = "dark";
  } catch {
    // Offline or sandboxed storage.
  }
  applyTheme(saved);
}
if (themeToggle) {
  themeToggle.onclick = () => {
    const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
    applyTheme(next);
    try {
      localStorage.setItem("vitryc-theme", next);
    } catch {
      // Offline or sandboxed storage.
    }
  };
}
function menu(open: boolean) {
  el("lab-shell").classList.toggle("open", open);
  menuOpener.setAttribute("aria-expanded", String(open));
  el("lab-stage").inert = open;
  if (open) closer.focus();
  else menuOpener.focus();
}
menuOpener.onclick = () => menu(true);
closer.onclick = shade.onclick = () => menu(false);
window.addEventListener("keydown", (event) => {
  if (event.key === "Escape" && el("lab-shell").classList.contains("open")) menu(false);
});
window.addEventListener("resize", () => {
  if (window.innerWidth > 900 && el("lab-shell").classList.contains("open")) menu(false);
});
function locationChanged(tab: string) {
  set("lab-location", tab);
  document.title = tab + " · Vitryc Neural Lab";
  if (el("lab-shell").classList.contains("open")) {
    menu(false);
    el("main").focus({ preventScroll: true });
  }
  window.scrollTo(0, 0);
}
function openTab(tab: keyof typeof tabs) {
  for (const [id, [page]] of Object.entries(tabs)) {
    el(page).hidden = tab !== id;
    button(id).setAttribute("aria-pressed", String(tab === id));
  }
  showQuick(false);
  button("runGraph").hidden = tab !== "canvasTab";
  set("mode", tabs[tab][1]);
  locationChanged(tabs[tab][1]);
  set("intro", tabs[tab][2]);
  set("feedback", "");
  if (tab === "canvasTab") canvasLab.refresh();
}
for (const tab of Object.keys(tabs) as (keyof typeof tabs)[])
  button(tab).onclick = () => {
    if (tab === "canvasTab") {
      if (freshDemo && !el("quick").hidden)
        canvasLab.loadRefund(quickSettings());
      freshDemo = false;
      set("q-lab-label", "Return to Canvas");
    }
    openTab(tab);
  };

function showQuick(on: boolean) {
  el("quick").hidden = !on;
  if (on) locationChanged("Quick test");
  button("quickTab").setAttribute("aria-pressed", String(on));
  el("workbench").hidden = on;
  if (on)
    for (const id of Object.keys(tabs))
      button(id).setAttribute("aria-pressed", "false");
}
let freshDemo = location.hostname !== "127.0.0.1" || location.pathname !== "/";
if (!freshDemo) set("q-lab-label", "Return to Canvas");
button("quickTab").onclick = () => showQuick(true);
button("goCanvas").onclick = button("q-lab").onclick = () => {
  button("canvasTab").click();
  el("main").focus({ preventScroll: true });
};

// When embedded inside Vitryc Studio (?embed=1), hide duplicate sidebar and expose Signal Orange tabs.
const embedParams = new URLSearchParams(location.search);
if (embedParams.get("embed") === "1") {
  document.documentElement.dataset.embed = "1";
  const stage = el("lab-stage");
  const nav = document.createElement("nav");
  nav.className = "embed-tabs";
  nav.setAttribute("aria-label", "Neural Lab views");
  const items: Array<[string, string]> = [
    ["resultsTab", "Results"],
    ["prompts", "Prompts"],
    ["canvasTab", "Canvas"],
    ["quickTab", "Quick test"],
    ["playground", "Playground"],
  ];
  const syncEmbed = () => {
    for (const [id] of items) {
      const proxy = nav.querySelector<HTMLButtonElement>(`[data-for="${id}"]`);
      if (proxy) {
        proxy.setAttribute(
          "aria-pressed",
          button(id).getAttribute("aria-pressed") ?? "false",
        );
      }
    }
  };
  for (const [id, label] of items) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.dataset.for = id;
    btn.textContent = label;
    btn.onclick = () => {
      button(id).click();
      syncEmbed();
    };
    nav.append(btn);
  }
  stage.prepend(nav);
  const origOpenTab = openTab;
  for (const tab of Object.keys(tabs) as (keyof typeof tabs)[]) {
    const prev = button(tab).onclick;
    button(tab).onclick = (ev) => {
      prev?.call(button(tab), ev);
      syncEmbed();
    };
  }
  const prevQuick = button("quickTab").onclick;
  button("quickTab").onclick = (ev) => {
    prevQuick?.call(button("quickTab"), ev);
    syncEmbed();
  };
  void origOpenTab;
  openTab(freshDemo ? "resultsTab" : "canvasTab");
  syncEmbed();
} else {
  openTab(freshDemo ? "resultsTab" : "canvasTab");
}
