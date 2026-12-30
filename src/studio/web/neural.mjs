// The page is also distributed as a single offline file. Nothing loads at runtime.
import { readFileSync, unlinkSync, writeFileSync } from "node:fs";
import { createRequire } from "node:module";
import { join, resolve } from "node:path";
import { buildSync, transformSync } from "esbuild";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import * as icons from "lucide-react";

// Compile Studio's shadcn shell for static rendering only. No React runtime
// or external script is shipped in the standalone HTML.
function renderShell(root, records) {
  const outfile = join(root, "dist/neural-shell.cjs");
  buildSync({
    entryPoints: [join(root, "src/neural/shell.tsx")],
    outfile,
    bundle: true,
    packages: "external",
    platform: "node",
    jsx: "automatic",
    target: "es2022",
  });
  try {
    const { Shell } = createRequire(import.meta.url)(outfile);
    return renderToStaticMarkup(createElement(Shell, { records }));
  } finally {
    unlinkSync(outfile);
  }
}

const names = {
  addNode: "Plus",
  arrange: "LayoutGrid",
  undoGraph: "Undo2",
  openGraph: "FolderOpen",
  saveGraph: "Save",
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
  const lab = resolve(root, "../../neural");
  const source = (file) => readFileSync(join(lab, "web", file), "utf8");
  const read = (file) => readFileSync(join(root, file), "utf8");
  const parts = ["quick", "bench", "panel", "graph", "canvas"];
  const json = (...path) => JSON.parse(readFileSync(join(lab, ...path), "utf8"));
  // These summaries are replayed from the checked-in logits in CI, not live inference.
  const records = ["reference", "transfer"].map((key) => {
    const report = json("records", key, "summary.json");
    const site = report.localization.sites["blocks-16-23"];
    return { key, outcome: report.outcome, site, log: report.log_sha256 };
  });
  let html = source("index.html").replace("LAB_SHELL", () => renderShell(root, records));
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
  const css = [
    ...["base", "shell", "responsive"].map((p) => read("src/styles/" + p + ".css")),
    ...["style", ...parts].map((p) => source(p + ".css")),
  ]
    .join("\n")
    .replace(
      /url\(\/?([\w-]+\.woff2)\)/g,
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
  const panel = { transfer: json("payments.json"), reference: json("reference-95.json") };
  html = html
    .replace("/*STYLE*/", () => css)
    .replace("DATA_HERE", () =>
      JSON.stringify(panel).replaceAll("<", "\\u003c"),
    )
    .replace("/*SCRIPT*/", () => js);
  writeFileSync(join(root, "dist/Neural.html"), html);
}
