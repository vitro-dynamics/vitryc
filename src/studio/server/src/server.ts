/**
 * GraphQL Yoga HTTP Server with Pothos Resolver-Driven Schema, native GraphQL-over-SSE
 * Subscriptions, embedded SDL documentation, and bounded Python Engine Worker dispatch.
 */
import { createServer, type IncomingMessage, type Server, type ServerResponse } from "node:http";
import { createYoga } from "graphql-yoga";
import {
  createStudioAuth,
  isLocalRequest,
  readLocalFirstConfig,
  type AuthConfig,
  type StudioAuth,
} from "./auth.ts";
import { ProjectEventBus } from "./events.ts";
import { schema, schemaSdl, type StudioContext } from "./schema.ts";
import { PythonEngineWorker } from "./worker.ts";

export interface StudioServerOptions {
  db: string;
  token?: string;
  electricOrigin?: string | null;
  worker?: PythonEngineWorker;
  events?: ProjectEventBus;
  /** Default local-first zero-friction auth on loopback (defaults to config / true unless token-only test). */
  localFirst?: boolean;
  /** Better Auth storage & cookie configuration. */
  auth?: AuthConfig;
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
  auth: StudioAuth;
} {
  const worker = opts.worker ?? new PythonEngineWorker();
  const events = opts.events ?? new ProjectEventBus();
  const fileDefaults = readLocalFirstConfig();
  const localFirst =
    opts.localFirst ?? opts.auth?.localFirst ?? (opts.token ? false : fileDefaults.localFirst);
  const auth = createStudioAuth({
    authDbPath: opts.auth?.authDbPath ?? ":memory:",
    databaseUrl: opts.auth?.databaseUrl ?? null,
    baseURL: opts.auth?.baseURL,
    secret: opts.auth?.secret,
    defaultOrgName: opts.auth?.defaultOrgName ?? fileDefaults.defaultOrgName,
    legacyToken: opts.token,
    localFirst,
  });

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
    void (async () => {
      for (const [key, value] of Object.entries(SECURITY_HEADERS)) {
        res.setHeader(key, value);
      }

      const url = new URL(req.url ?? "/", "http://127.0.0.1");

      // Zero-friction local-first session bootstrap (loopback only when localFirst is enabled).
      if (url.pathname === "/api/auth/local-session" && (req.method === "POST" || req.method === "GET")) {
        if (!auth.localFirst || !isLocalRequest(req)) {
          res.writeHead(403, { "Content-Type": "application/json" });
          res.end(JSON.stringify({ error: "Local-first auto-session is disabled" }));
          return;
        }
        const boot = await auth.getLocalBootstrap();
        if (boot.cookieHeaders.length > 0) {
          res.setHeader("Set-Cookie", boot.cookieHeaders);
        }
        res.writeHead(200, { "Content-Type": "application/json" });
        res.end(
          JSON.stringify({
            mode: "local-first",
            userId: boot.userId,
            organizationId: boot.organizationId,
            organizationSlug: boot.organizationSlug,
          }),
        );
        return;
      }

      // Mount Better Auth HTTP endpoints (/api/auth/*) for team sign-in, orgs & API keys.
      if (url.pathname === "/api/auth" || url.pathname.startsWith("/api/auth/")) {
        await auth.ready;
        await auth.handler(req, res);
        return;
      }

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
      // never allow GET ?query=... to bypass authentication.
      const isExplorer = req.method === "GET" && acceptHtml && !isSchema && !url.searchParams.has("query");
      const identity = await auth.resolveRequest(req);
      if (!identity.authenticated && !isExplorer) {
        res.writeHead(401, { "Content-Type": "application/json" });
        res.end(JSON.stringify({ error: "Unauthorized" }));
        return;
      }

      if (isSchema && req.method === "GET") {
        res.writeHead(200, { "Content-Type": "text/plain; charset=utf-8" });
        res.end(schemaSdl);
        return;
      }

      await yoga(req, res, {
        project,
        db: opts.db,
        electricOrigin: opts.electricOrigin ?? null,
        worker,
        events,
        auth,
        identity,
        req,
      });
    })().catch((err) => {
      if (!res.headersSent) {
        res.writeHead(500, { "Content-Type": "application/json" });
        res.end(JSON.stringify({ error: err instanceof Error ? err.message : "Internal error" }));
      }
    });
  });

  server.on("close", () => {
    void auth.close();
  });

  return { server, events, worker, auth };
}
