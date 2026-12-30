/**
 * GraphQL Yoga HTTP Server with Pothos Resolver-Driven Schema, native GraphQL-over-SSE
 * Subscriptions, embedded SDL documentation, and bounded Python Engine Worker dispatch.
 */
import { createHash, timingSafeEqual } from "node:crypto";
import { createServer, type IncomingMessage, type Server, type ServerResponse } from "node:http";
import { createYoga } from "graphql-yoga";
import { ProjectEventBus } from "./events.ts";
import { schema, schemaSdl, type StudioContext } from "./schema.ts";
import { PythonEngineWorker } from "./worker.ts";

export interface StudioServerOptions {
  db: string;
  token?: string;
  electricOrigin?: string | null;
  worker?: PythonEngineWorker;
  events?: ProjectEventBus;
}

const PROJECT_GQL = /^\/api\/projects\/([^/]+)\/graphql(\/schema)?$/;
const PROJECT_SLUG = /^[a-zA-Z0-9][a-zA-Z0-9._-]{0,63}$/;

const SECURITY_HEADERS: Record<string, string> = {
  "X-Content-Type-Options": "nosniff",
  "X-Frame-Options": "DENY",
  "Referrer-Policy": "no-referrer",
  "Cross-Origin-Resource-Policy": "same-origin",
  "Cache-Control": "no-store",
};

function safeHeaderEquals(actual: string | undefined, expected: string): boolean {
  if (!actual) return false;
  const a = createHash("sha256").update(actual, "utf8").digest();
  const b = createHash("sha256").update(expected, "utf8").digest();
  return timingSafeEqual(a, b);
}

const DEFAULT_GRAPHIQL_QUERY = `# Vitryc GraphQL Explorer (Pothos + GraphQL Yoga · Query, Mutation & SSE Subscriptions)

query InspectRuns {
  electricStatus { enabled origin tables }
  runs { id name mode status decisionJson evidence_status span_count }
}

# Run a live event-driven subscription (GraphQL over SSE · zero polling):
# subscription LiveProjectEvents {
#   projectEvents { revision type project }
# }
`;

export function createStudioServer(opts: StudioServerOptions): {
  server: Server;
  events: ProjectEventBus;
  worker: PythonEngineWorker;
} {
  const worker = opts.worker ?? new PythonEngineWorker();
  const events = opts.events ?? new ProjectEventBus();
  const expectedAuth = opts.token ? `Bearer ${opts.token}` : null;

  const yoga = createYoga<StudioContext>({
    schema,
    graphqlEndpoint: "*",
    graphiql: {
      title: "Vitryc GraphQL Explorer",
      defaultQuery: DEFAULT_GRAPHIQL_QUERY,
      subscriptionsProtocol: "SSE",
    },
    maskedErrors: true,
  });

  const server = createServer((req: IncomingMessage, res: ServerResponse) => {
    for (const [key, value] of Object.entries(SECURITY_HEADERS)) {
      res.setHeader(key, value);
    }

    const url = new URL(req.url ?? "/", "http://127.0.0.1");
    const match = PROJECT_GQL.exec(url.pathname);
    if (!match) {
      res.writeHead(404, { "Content-Type": "application/json" });
      res.end(JSON.stringify({ error: "Not found" }));
      return;
    }

    let project: string;
    try {
      project = decodeURIComponent(match[1] ?? "");
    } catch {
      res.writeHead(400, { "Content-Type": "application/json" });
      res.end(JSON.stringify({ error: "Invalid project identifier" }));
      return;
    }
    if (!PROJECT_SLUG.test(project)) {
      res.writeHead(400, { "Content-Type": "application/json" });
      res.end(JSON.stringify({ error: "Invalid project identifier" }));
      return;
    }

    const isSchema = Boolean(match[2]);
    const acceptHtml = (req.headers.accept ?? "").includes("text/html");
    // Only allow unauthenticated browser loads of the empty GraphiQL shell;
    // never allow GET ?query=... to bypass Bearer authentication.
    const isExplorer = req.method === "GET" && acceptHtml && !isSchema && !url.searchParams.has("query");
    if (expectedAuth && !isExplorer && !safeHeaderEquals(req.headers.authorization, expectedAuth)) {
      res.writeHead(401, { "Content-Type": "application/json" });
      res.end(JSON.stringify({ error: "Unauthorized" }));
      return;
    }

    if (isSchema && req.method === "GET") {
      res.writeHead(200, { "Content-Type": "text/plain; charset=utf-8" });
      res.end(schemaSdl);
      return;
    }

    void yoga(req, res, {
      project,
      db: opts.db,
      electricOrigin: opts.electricOrigin ?? null,
      worker,
      events,
    });
  });

  return { server, events, worker };
}
