// Studio and the self-contained, offline Neural Lab companion.
import { execFileSync } from "node:child_process";
import { buildNeural } from "./neural.mjs";
import { copyFile, mkdir, readFile, readdir, rm } from "node:fs/promises";
import { build } from "esbuild";

const root = new URL("./", import.meta.url);
const at = (name) => new URL(name, root);
const notices = await readFile(at("THIRD_PARTY.txt"), "utf8");
for (const name of ["react", "react-dom", "scheduler", "lucide-react"]) {
  const licenseType = name === "lucide-react" ? "ISC / MIT" : "MIT";
  const { version } = JSON.parse(
    await readFile(at(`node_modules/${name}/package.json`), "utf8"),
  );
  const license = await readFile(at(`node_modules/${name}/LICENSE`), "utf8");
  if (
    !notices.includes(`\n${name} ${version} (${licenseType})\n`) ||
    !notices.includes(license.trim())
  )
    throw Error(`Update THIRD_PARTY.txt for ${name} ${version}`);
}
await rm(at("dist"), { recursive: true, force: true });
await mkdir(at("dist"));
await build({
  absWorkingDir: import.meta.dirname,
  entryPoints: { app: "src/main.tsx" },
  outdir: "dist",
  bundle: true,
  minify: true,
  format: "iife",
  target: "es2022",
  jsx: "automatic",
  charset: "utf8",
  legalComments: "none",
  loader: { ".txt": "text" },
  define: {
    "process.env.NODE_ENV": '"production"',
    COMPANIONS: String(process.argv.includes("--tools")),
  },
  banner: {
    js: "/* Third-party licenses: see THIRD_PARTY text in this file, shown under Connect. */",
  },
  logLevel: "warning",
});
const twBin = new URL("./node_modules/.bin/tailwindcss", root).pathname;
execFileSync(twBin, ["-i", "src/app.css", "-o", "dist/app.css", "--minify"], {
  cwd: import.meta.dirname,
  stdio: "inherit",
});
await copyFile(at("src/index.html"), at("dist/index.html"));
for (const icon of ["favicon.ico", "icon.svg", "apple-icon.png"]) {
  await copyFile(at(`src/icons/${icon}`), at(`dist/${icon}`));
}
buildNeural(import.meta.dirname);
const files = (await readdir(at("dist"))).sort().join();
if (files !== "Neural.html,app.css,app.js,apple-icon.png,favicon.ico,icon.svg,index.html")
  throw Error(`Unexpected build output: ${files}`);
