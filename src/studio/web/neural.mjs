// The page is also distributed as a single offline file. Nothing loads at runtime.
import { readFileSync, writeFileSync } from "node:fs";
import { join, resolve } from "node:path";
import { transformSync } from "esbuild";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import * as icons from "lucide-react";

const names = {
  quickTab: "Zap",
  "q-reset": "RotateCcw",
  "q-new": "Dices",
  "q-swap": "ArrowLeftRight",
  "q-lab": "Workflow",
  canvasTab: "Workflow",
  playground: "FlaskConical",
  prompts: "TextCursorInput",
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
export function buildNeural(root) {
  const lab = resolve(root, "../../../lab/neural");
  const source = (file) => readFileSync(join(lab, "web", file), "utf8");
  const read = (file) => readFileSync(join(root, file), "utf8");
  const parts = ["quick", "bench", "panel", "graph", "canvas"];
  let html = source("index.html");
  for (const part of parts.filter((p) => p !== "graph"))
    html = html.replace(part.toUpperCase() + "_BODY", () =>
      source(part + ".html"),
    );
  for (const [id, name] of Object.entries(names)) {
    const marker = new RegExp(
      `(<button\\b[^>]*\\bid="${id}"[^>]*>)([^<]*)`,
      "g",
    );
    if ([...html.matchAll(marker)].length !== 1)
      throw Error("Expected one Neural Lab button: " + id);
    html = html.replace(
      marker,
      (_, tag, text) =>
        tag + icon(name) + text.trim().replace(/^\+ | [↑↓]$/g, ""),
    );
  }
  const bank = Object.entries(nodes)
    .map(([id, name]) => `<span id="glyph-${id}">${icon(name)}</span>`)
    .join("");
  const notices = [
    "THIRD_PARTY.txt",
    ...["geist", "geist-mono", "doto"].map(
      (f) => "fonts/" + f + "-LICENSE.txt",
    ),
  ]
    .map(read)
    .join("\n")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;");
  html = html.replace(
    "<body>",
    () => `<body><div hidden>${bank}<pre>${notices}</pre></div>`,
  );
  const css = ["style", ...parts]
    .map((p) => source(p + ".css"))
    .join("\n")
    .replace(
      /url\(([\w-]+\.woff2)\)/g,
      (_, font) =>
        "url(data:font/woff2;base64," +
        readFileSync(join(root, "fonts", font)).toString("base64") +
        ")",
    );
  const ts = [...parts, "offline", "app"]
    .map((p) => source(p + ".ts"))
    .join("\n");
  const js = transformSync(ts, {
    loader: "ts",
    target: "es2022",
    format: "iife",
    minify: true,
  }).code;
  const panel = JSON.parse(readFileSync(join(lab, "payments.json"), "utf8"));
  html = html
    .replace("/*STYLE*/", () => css)
    .replace("DATA_HERE", () =>
      JSON.stringify(panel).replaceAll("<", "\\u003c"),
    )
    .replace("/*SCRIPT*/", () => js);
  writeFileSync(join(root, "dist/Neural.html"), html);
}
