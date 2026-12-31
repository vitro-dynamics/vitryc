import { mkdirSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { readLocalFirstConfig } from "./auth.ts";
import { createStudioServer } from "./server.ts";

const port = Number(process.env.VITRYC_STUDIO_PORT ?? 8129);
const bindHost = process.env.VITRYC_STUDIO_BIND ?? "127.0.0.1";
const databaseUrl =
  process.env.VITRYC_DATABASE_URL?.trim() ||
  process.env.VITRYC_STUDIO_DSN?.trim() ||
  process.env.DATABASE_URL?.trim() ||
  null;
const db =
  process.env.VITRYC_TRACES_DB?.trim() ||
  databaseUrl ||
  resolve(".vitryc/dev-traces.sqlite3");
const rawAuthDb = process.env.VITRYC_AUTH_DB?.trim();
const authDbPath = rawAuthDb === ":memory:" ? ":memory:" : resolve(rawAuthDb || ".vitryc/auth.sqlite3");
const token = process.env.VITRYC_TOKEN;
const electricOrigin = process.env.VITRYC_ELECTRIC_URL ?? null;
const upstreamOrigin = process.env.VITRYC_UPSTREAM_URL?.trim() || null;
const { localFirst, defaultOrgName } = readLocalFirstConfig();

if (!databaseUrl && authDbPath !== ":memory:") {
  mkdirSync(dirname(authDbPath), { recursive: true });
}

const { server } = createStudioServer({
  db,
  token,
  electricOrigin,
  upstreamOrigin,
  localFirst,
  auth: {
    authDbPath,
    databaseUrl,
    baseURL:
      process.env.BETTER_AUTH_URL?.trim() ||
      process.env.VITRYC_STUDIO_URL?.trim() ||
      `http://127.0.0.1:${port}`,
    defaultOrgName,
    localFirst,
  },
});

server.listen(port, bindHost, () => {
  const mode = localFirst ? "local-first (zero-friction loopback)" : "strict Better Auth / team mode";
  const upstreamNote = upstreamOrigin ? ` · gateway -> ${upstreamOrigin}` : "";
  console.log(
    `Vitryc Studio Gateway (Pothos + Yoga + Better Auth) listening on http://${bindHost}:${port} · ${mode}${upstreamNote}`,
  );
});
