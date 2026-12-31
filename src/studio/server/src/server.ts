/**
 * GraphQL Yoga HTTP Server with Pothos Resolver-Driven Schema, native GraphQL-over-SSE
 * Subscriptions, embedded SDL documentation, and bounded Python Engine Worker dispatch.
 */
import { existsSync, readFileSync, statSync } from "node:fs";
import { createServer, request as httpRequest, type IncomingMessage, type Server, type ServerResponse } from "node:http";
import { extname, resolve, sep } from "node:path";
import { createYoga } from "graphql-yoga";
import {
  createStudioAuth,
  isLocalRequest,
  readLocalFirstConfig,
  type AuthConfig,
  type StudioAuth,
} from "./auth.ts";
import { getStudioOrigin } from "./config.ts";
import { createAlertStore, type AlertStore } from "./alerts.ts";
import { createStudioBilling, type BillingConfig, type StudioBilling } from "./billing.ts";
import {
  buildExampleTemplate,
  CaseStoreError,
  CLOUD_STARTERS,
  createCloudCaseStore,
  type ReviewSubmission,
} from "./cases.ts";
import { ProjectEventBus } from "./events.ts";
import {
  createGitHubAppClient,
  type GitHubAppClient,
  type GitHubAppConfig,
} from "./github_app.ts";
import { createProjectStore, type StudioProjectStore } from "./projects.ts";
import { schema, schemaSdl, type StudioContext } from "./schema.ts";
import { PythonEngineWorker } from "./worker.ts";

function readRequestBody(req: IncomingMessage, maxBytes = 1024 * 1024): Promise<string> {
  return new Promise((resolve, reject) => {
    const chunks: Buffer[] = [];
    let total = 0;
    req.on("data", (chunk: Buffer) => {
      total += chunk.length;
      if (total > maxBytes) {
        reject(new Error("Request body too large"));
        req.destroy();
        return;
      }
      chunks.push(chunk);
    });
    req.on("end", () => resolve(Buffer.concat(chunks).toString("utf8")));
    req.on("error", reject);
  });
}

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
  /** Stripe billing configuration (optional). */
  billing?: BillingConfig;
  /** Branded vitryc[bot] GitHub App configuration (optional). */
  githubApp?: GitHubAppConfig;
  /** Optional upstream Studio backend (e.g. http://studio:8129 in Docker) for unified gateway mode. */
  upstreamOrigin?: string | null;
  /** Optional static directory serving the built Studio Web SPA (defaults to ../../web/dist when present). */
  staticDir?: string | null;
}

const PROJECT_GQL = /^\/api\/projects\/([^/]+)\/graphql(\/schema)?$/;
const PROJECT_CLOUD_ROUTE =
  /^\/api\/projects\/([^/]+)\/(overview|activity|revision|template|playbacks|captures|report)$/;
const PROJECT_CASE_ROUTE =
  /^\/api\/projects\/([^/]+)\/cases\/([^/]+)(?:\/(reviews))?$/;
const AUTH_GQL = /^\/api\/auth\/graphql(\/schema)?$/;
const PROJECT_SLUG = /^[a-zA-Z0-9][a-zA-Z0-9._-]{0,63}$/;

const MIME_TYPES: Record<string, string> = {
  ".html": "text/html; charset=utf-8",
  ".js": "text/javascript; charset=utf-8",
  ".css": "text/css; charset=utf-8",
  ".woff2": "font/woff2",
  ".svg": "image/svg+xml",
  ".json": "application/json; charset=utf-8",
  ".txt": "text/plain; charset=utf-8",
  ".png": "image/png",
  ".ico": "image/x-icon",
};

function resolveStaticFile(staticRoot: string, pathname: string): string | null {
  if (pathname === "/tools/Neural.html") {
    const neural = resolve(staticRoot, "Neural.html");
    return existsSync(neural) && statSync(neural).isFile() ? neural : null;
  }
  if (/^\/(geist|geist-mono|doto)\.woff2$/.test(pathname)) {
    const font = resolve(staticRoot, "..", "fonts", pathname.slice(1));
    if (existsSync(font) && statSync(font).isFile()) return font;
  }
  const clean = pathname === "/" ? "/index.html" : pathname;
  const target = resolve(staticRoot, clean.replace(/^\/+/, ""));
  if (target !== staticRoot && !target.startsWith(`${staticRoot}${sep}`)) {
    return null;
  }
  if (!existsSync(target) || !statSync(target).isFile()) {
    return null;
  }
  return target;
}

const SECURITY_HEADERS: Record<string, string> = {
  "X-Content-Type-Options": "nosniff",
  "X-Frame-Options": "DENY",
  "Referrer-Policy": "no-referrer",
  "Cross-Origin-Resource-Policy": "same-origin",
  "Cache-Control": "no-store",
};

function proxyToUpstream(
  req: IncomingMessage,
  res: ServerResponse,
  upstreamOrigin: string,
): Promise<void> {
  return new Promise((resolve, reject) => {
    const target = new URL(req.url ?? "/", upstreamOrigin);
    const headers: Record<string, string | string[] | undefined> = { ...req.headers };
    // Preserve local Host/Origin so upstream Studio's host-pinning check succeeds.
    if (!headers.host) headers.host = target.host;
    const proxyReq = httpRequest(
      {
        protocol: target.protocol,
        hostname: target.hostname,
        port: target.port || (target.protocol === "https:" ? 443 : 80),
        method: req.method,
        path: `${target.pathname}${target.search}`,
        headers,
      },
      (proxyRes) => {
        res.writeHead(proxyRes.statusCode ?? 502, proxyRes.headers);
        proxyRes.pipe(res);
        proxyRes.on("end", () => resolve());
        proxyRes.on("error", reject);
      },
    );
    proxyReq.on("error", reject);
    req.pipe(proxyReq);
  });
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
  auth: StudioAuth;
  billing: StudioBilling;
  githubApp: GitHubAppClient;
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
  const billing = createStudioBilling({
    databaseUrl: opts.billing?.databaseUrl ?? opts.auth?.databaseUrl ?? null,
    authDbPath: opts.billing?.authDbPath ?? opts.auth?.authDbPath ?? ":memory:",
    ...opts.billing,
  });
  const githubApp = createGitHubAppClient(opts.githubApp);
  const dbUrl = opts.auth?.databaseUrl ?? opts.billing?.databaseUrl ?? null;
  const cases = createCloudCaseStore({
    databaseUrl: dbUrl,
  });
  const projects = createProjectStore({
    databaseUrl: dbUrl,
  });
  const alerts = createAlertStore({
    databaseUrl: dbUrl,
  });
  const candidateStatic =
    opts.staticDir === undefined
      ? resolve(import.meta.dirname, "../../web/dist")
      : opts.staticDir;
  const staticRoot =
    candidateStatic && existsSync(resolve(candidateStatic, "index.html"))
      ? resolve(candidateStatic)
      : null;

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

      // Health readiness probe (Northflank / Kubernetes / Docker)
      if (url.pathname === "/health" && (req.method === "GET" || req.method === "HEAD")) {
        res.writeHead(200, { "Content-Type": "application/json" });
        if (req.method === "GET") {
          res.end(JSON.stringify({ ok: true, localFirst: auth.localFirst }));
        } else {
          res.end();
        }
        return;
      }

      // GitHub App Webhook endpoint (HMAC-SHA256 X-Hub-Signature-256 verified; raw POST required by GitHub)
      if (url.pathname === "/api/github/webhook" && req.method === "POST") {
        const rawBody = await readRequestBody(req);
        try {
          const sig =
            typeof req.headers["x-hub-signature-256"] === "string"
              ? req.headers["x-hub-signature-256"]
              : undefined;
          const eventName =
            typeof req.headers["x-github-event"] === "string" ? req.headers["x-github-event"] : undefined;
          const result = githubApp.handleWebhook(rawBody, sig, eventName);
          events.publish("default", `github.${result.event}`);
          res.writeHead(200, { "Content-Type": "application/json" });
          res.end(JSON.stringify(result));
        } catch (err) {
          res.writeHead(401, { "Content-Type": "application/json" });
          res.end(JSON.stringify({ error: err instanceof Error ? err.message : "Webhook rejected" }));
        }
        return;
      }

      // Stripe Webhook endpoint (HMAC-SHA256 verified, updates org plan in Postgres; raw POST required by Stripe)
      if (url.pathname === "/api/billing/webhook" && req.method === "POST") {
        const rawBody = await readRequestBody(req);
        try {
          const sig = typeof req.headers["stripe-signature"] === "string" ? req.headers["stripe-signature"] : undefined;
          const result = await billing.handleWebhook(rawBody, sig);
          res.writeHead(200, { "Content-Type": "application/json" });
          res.end(JSON.stringify(result));
        } catch (err) {
          res.writeHead(400, { "Content-Type": "application/json" });
          res.end(JSON.stringify({ error: err instanceof Error ? err.message : "Webhook rejected" }));
        }
        return;
      }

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

      // Dedicated Better Auth + DevTools Pothos GraphQL route (/api/auth/graphql)
      const authGqlMatch = AUTH_GQL.exec(url.pathname);
      if (authGqlMatch) {
        const isSchema = Boolean(authGqlMatch[1]);
        const acceptHtml = (req.headers.accept ?? "").includes("text/html");
        const isExplorer =
          req.method === "GET" && acceptHtml && !isSchema && !url.searchParams.has("query");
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
          project: identity.organizationSlug ?? "default",
          db: opts.db,
          electricOrigin: opts.electricOrigin ?? null,
          worker,
          events,
          auth,
          billing,
          cases,
          projects,
          alerts,
          githubApp,
          identity,
          req,
        });
        return;
      }

      // Better Auth SSO provider availability (Google / GitHub OAuth)
      if (url.pathname === "/api/auth/providers" && req.method === "GET") {
        res.writeHead(200, { "Content-Type": "application/json" });
        res.end(JSON.stringify(auth.socialProviders));
        return;
      }

      // Mount Better Auth HTTP endpoints (/api/auth/*) for team sign-in, orgs & API keys.
      if (url.pathname === "/api/auth" || url.pathname.startsWith("/api/auth/")) {
        await auth.ready;
        await auth.handler(req, res);
        return;
      }

      // Unified gateway mode: forward Studio UI, Cases, Electric shapes & upstream routes to Studio backend.
      if (opts.upstreamOrigin) {
        if (url.pathname === "/api/local-session" && !auth.localFirst) {
          res.writeHead(404, { "Content-Type": "application/json" });
          res.end(JSON.stringify({ error: "Local-first auto-session is disabled" }));
          return;
        }
        await proxyToUpstream(req, res, opts.upstreamOrigin);
        return;
      }

      const match = PROJECT_GQL.exec(url.pathname);
      if (!match) {
        // Self-contained Cloud Studio mode (single container on Northflank):
        // handle /api/me, project overview/activity/revision, and static Studio Web SPA.
        if (url.pathname === "/api/me" && req.method === "GET") {
          const identity = await auth.resolveRequest(req);
          if (!identity.authenticated) {
            res.writeHead(401, { "Content-Type": "application/json" });
            res.end(JSON.stringify({ error: "Unauthorized" }));
            return;
          }
          let orgs = await auth.listOrganizations(req, identity);
          if (orgs.length === 0 && identity.userId) {
            const wsName = `${identity.name || "Personal"}'s Workspace`;
            const uniqueSlug = `${(identity.name || "workspace").toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "") || "workspace"}-${identity.userId.slice(0, 6).toLowerCase()}`;
            const firstOrg = await auth.createOrganization(req, identity, wsName, uniqueSlug);
            await auth.setActiveOrganization(req, identity, firstOrg.id).catch(() => {});
            orgs = [firstOrg];
          } else if (orgs.length > 0 && !identity.organizationId) {
            await auth.setActiveOrganization(req, identity, orgs[0]!.id).catch(() => {});
          }
          // Put the user's active organization first so Studio opens directly into its projects.
          if (identity.organizationId && orgs.length > 1) {
            orgs = [...orgs].sort((a, b) =>
              a.id === identity.organizationId ? -1 : b.id === identity.organizationId ? 1 : 0,
            );
          }
          const orgIds = orgs.map((o) => o.id);
          const customProjects = await projects.listForOrganizations(orgIds);
          const projectList: Array<{ id: string; organization: string; name: string; role: string }> = [];
          const seenSlugs = new Set<string>();
          if (orgs.length > 0) {
            for (const org of orgs) {
              const role = org.role === "owner" || org.role === "admin" ? "owner" : "reviewer";
              const orgProjects = customProjects.filter((cp) => cp.organizationId === org.id);
              if (orgProjects.length > 0) {
                for (const cp of orgProjects) {
                  if (seenSlugs.has(cp.slug)) continue;
                  seenSlugs.add(cp.slug);
                  projectList.push({
                    id: cp.slug,
                    organization: org.name,
                    name: cp.name,
                    role,
                  });
                }
              } else {
                const orgSlug = org.slug || org.id;
                if (!seenSlugs.has(orgSlug)) {
                  seenSlugs.add(orgSlug);
                  projectList.push({
                    id: orgSlug,
                    organization: org.name,
                    name: org.name,
                    role,
                  });
                }
              }
            }
          } else {
            projectList.push({
              id: "default",
              organization: "Vitryc Cloud",
              name: "Default",
              role: "owner",
            });
          }
          res.writeHead(200, { "Content-Type": "application/json" });
          res.end(
            JSON.stringify({
              actor: identity.email || identity.name || "owner",
              experiment: { project: projectList[0]!.id, agent: "Vitryc Cloud" },
              projects: projectList,
              settings: {
                starters: [...CLOUD_STARTERS],
                pollMs: 10000,
                requestTimeoutMs: 30000,
                localFirst: auth.localFirst,
              },
            }),
          );
          return;
        }

        const projMatch = PROJECT_CLOUD_ROUTE.exec(url.pathname);
        if (projMatch) {
          const identity = await auth.resolveRequest(req);
          if (!identity.authenticated) {
            res.writeHead(401, { "Content-Type": "application/json" });
            res.end(JSON.stringify({ error: "Unauthorized" }));
            return;
          }
          const projectId = decodeURIComponent(projMatch[1] ?? "");
          const action = projMatch[2];
          if (!PROJECT_SLUG.test(projectId)) {
            res.writeHead(400, { "Content-Type": "application/json" });
            res.end(JSON.stringify({ error: "Invalid project identifier" }));
            return;
          }
          const actor = identity.email || identity.name || "owner";
          try {
            if (req.method === "GET" && action === "overview") {
              res.writeHead(200, { "Content-Type": "application/json" });
              res.end(JSON.stringify(await cases.overview(projectId)));
              return;
            }
            if (req.method === "GET" && action === "activity") {
              res.writeHead(200, { "Content-Type": "application/json" });
              res.end(JSON.stringify(await cases.activity(projectId)));
              return;
            }
            if (req.method === "GET" && action === "revision") {
              res.writeHead(200, { "Content-Type": "application/json" });
              res.end(JSON.stringify(await cases.revision(projectId)));
              return;
            }
            if (req.method === "GET" && action === "template") {
              const starter = url.searchParams.get("starter") ?? "refund-dispute";
              res.writeHead(200, { "Content-Type": "application/json" });
              res.end(JSON.stringify(buildExampleTemplate(starter)));
              return;
            }
            if (req.method === "GET" && action === "report") {
              res.writeHead(200, { "Content-Type": "application/json" });
              res.end(JSON.stringify(await cases.report(projectId)));
              return;
            }
            if (req.method === "POST" && (action === "playbacks" || action === "captures")) {
              const rawBody = await readRequestBody(req, 4 * 1024 * 1024);
              const parsed = JSON.parse(rawBody) as Record<string, unknown>;
              const receipt =
                action === "playbacks"
                  ? await cases.ingestPlayback(projectId, actor, parsed)
                  : await cases.ingestCapture(projectId, actor, parsed);
              events.publish(projectId, `case.${action}`);
              const ingested = await cases.detail(projectId, receipt.id).catch(() => null);
              if (ingested && (ingested.item.status === "violation" || ingested.item.status === "error")) {
                const origin = getStudioOrigin();
                void alerts
                  .notifyViolation({
                    projectId,
                    organizationId: identity.organizationId ?? projectId,
                    kind: "violation",
                    title: `${ingested.item.title} (${ingested.item.status})`,
                    summary: `Case ${receipt.id.slice(0, 8)} recorded status "${ingested.item.status}" in ${projectId} by ${actor}.`,
                    studioUrl: `${origin}/#/${encodeURIComponent(projectId)}/case/${encodeURIComponent(receipt.id)}`,
                  })
                  .catch(() => {});
              }
              res.writeHead(200, { "Content-Type": "application/json" });
              res.end(JSON.stringify(receipt));
              return;
            }
          } catch (err) {
            const status = err instanceof CaseStoreError ? err.status : 400;
            res.writeHead(status, { "Content-Type": "application/json" });
            res.end(
              JSON.stringify({
                error: err instanceof Error ? err.message : "Case request failed",
              }),
            );
            return;
          }
        }

        const caseMatch = PROJECT_CASE_ROUTE.exec(url.pathname);
        if (caseMatch) {
          const identity = await auth.resolveRequest(req);
          if (!identity.authenticated) {
            res.writeHead(401, { "Content-Type": "application/json" });
            res.end(JSON.stringify({ error: "Unauthorized" }));
            return;
          }
          const projectId = decodeURIComponent(caseMatch[1] ?? "");
          const caseId = decodeURIComponent(caseMatch[2] ?? "");
          const sub = caseMatch[3];
          if (!PROJECT_SLUG.test(projectId)) {
            res.writeHead(400, { "Content-Type": "application/json" });
            res.end(JSON.stringify({ error: "Invalid project identifier" }));
            return;
          }
          const actor = identity.email || identity.name || "owner";
          try {
            if (!sub && req.method === "GET") {
              const detail = await cases.detail(projectId, caseId);
              if (!detail) {
                res.writeHead(404, { "Content-Type": "application/json" });
                res.end(JSON.stringify({ error: "Case not found" }));
                return;
              }
              res.writeHead(200, { "Content-Type": "application/json" });
              res.end(JSON.stringify(detail));
              return;
            }
            if (sub === "reviews" && req.method === "POST") {
              const rawBody = await readRequestBody(req);
              const parsed = JSON.parse(rawBody) as ReviewSubmission;
              const result = await cases.addReview(projectId, caseId, actor, parsed);
              events.publish(projectId, "case.review");
              res.writeHead(200, { "Content-Type": "application/json" });
              res.end(JSON.stringify(result));
              return;
            }
          } catch (err) {
            const status = err instanceof CaseStoreError ? err.status : 400;
            res.writeHead(status, { "Content-Type": "application/json" });
            res.end(
              JSON.stringify({
                error: err instanceof Error ? err.message : "Case request failed",
              }),
            );
            return;
          }
        }

        if (staticRoot && (req.method === "GET" || req.method === "HEAD")) {
          const filePath = resolveStaticFile(staticRoot, url.pathname);
          if (filePath) {
            const mime = MIME_TYPES[extname(filePath)] ?? "application/octet-stream";
            const body = readFileSync(filePath);
            res.writeHead(200, {
              "Content-Type": mime,
              "Content-Length": String(body.length),
            });
            if (req.method === "GET") res.end(body);
            else res.end();
            return;
          }
        }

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
        billing,
        cases,
        projects,
        alerts,
        githubApp,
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
    worker.close();
    void auth.close();
    void billing.close();
    void cases.close();
    void projects.close();
    void alerts.close();
  });

  return { server, events, worker, auth, billing, githubApp };
}
