// Resolve the same locked React and Lucide versions as Studio, without a runtime loader.
import { createRequire } from "node:module";
import { readFileSync } from "node:fs";
const require = createRequire(
  new URL("../../../src/studio/web/package.json", import.meta.url),
);
const { createElement } = require("react");
const { renderToStaticMarkup } = require("react-dom/server");
const icons = require("lucide-react");
const names = {
  quickTab: "Zap",
  "q-reset": "RotateCcw",
  "q-new": "Dices",
  "q-swap": "ArrowLeftRight",
  "q-lab": "Workflow",
  canvasTab: "Workflow",
  playground: "FlaskConical",
  prompts: "TextCursorInput",
  sweep: "Layers",
  transfer: "GitCompareArrows",
  controls: "Microscope",
  addNode: "Plus",
  arrange: "LayoutGrid",
  undoGraph: "Undo2",
  openGraph: "FolderOpen",
  saveGraph: "Save",
  runGraph: "Play",
  deleteNode: "Trash2",
  compareBranch: "GitBranchPlus",
  restoreGraph: "History",
  exportRun: "Download",
  export: "Download",
  execute: "Play",
  reset: "RotateCcw",
  saveStudy: "Download",
  sendPanel: "Workflow",
  "d-download": "Download",
  "d-open": "FolderOpen",
  "d-add": "Plus",
  "d-duplicate": "Copy",
  "d-delete": "Trash2",
  "d-undo": "Undo2",
  prev: "ArrowLeft",
  next: "ArrowRight",
};
const nodes = {
  model: "BrainCircuit",
  prompts: "MessagesSquare",
  controls: "ShieldCheck",
  intervention: "Shuffle",
  evaluation: "ChartNoAxesCombined",
  cut: "X",
  grip: "GripVertical",
};
function icon(name) {
  if (!icons[name]) throw Error("Missing Lucide icon: " + name);
  return renderToStaticMarkup(
    createElement(icons[name], {
      size: 16,
      strokeWidth: 1.9,
      "aria-hidden": true,
      focusable: "false",
    }),
  );
}
const render = (map) =>
  Object.fromEntries(
    Object.entries(map).map(([key, name]) => [key, icon(name)]),
  );
const license = readFileSync(
  new URL(
    "../../../src/studio/web/node_modules/lucide-react/LICENSE",
    import.meta.url,
  ),
  "utf8",
);
process.stdout.write(
  JSON.stringify({ buttons: render(names), nodes: render(nodes), license }),
);
