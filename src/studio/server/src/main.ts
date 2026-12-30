import { resolve } from "node:path";
import { createStudioServer } from "./server.ts";

const port = Number(process.env.VITRYC_STUDIO_PORT ?? 8129);
const db = resolve(process.env.VITRYC_TRACES_DB ?? ".vitryc/dev-traces.sqlite3");
const token = process.env.VITRYC_TOKEN;
const electricOrigin = process.env.VITRYC_ELECTRIC_URL ?? null;

const { server } = createStudioServer({ db, token, electricOrigin });
server.listen(port, "127.0.0.1", () => {
  console.log(`Vitryc GraphQL TS Server (Pothos + Yoga) listening on http://127.0.0.1:${port}`);
});
