import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { mkdirSync, mkdtempSync, rmSync, symlinkSync, writeFileSync } from "node:fs";
import type { AddressInfo } from "node:net";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import test from "node:test";
import { createStudioServer } from "./server.ts";
import { PythonEngineWorker } from "./worker.ts";

const REPO = resolve(import.meta.dirname, "../../../..");

test("Pothos + GraphQL Yoga serves SDL, executes Python forkRun, and pushes GraphQL-SSE subscriptions", async () => {
  const work = mkdtempSync(join(tmpdir(), "vitryc-ts-gql-"));
  const linkDir = join(work, "py");
  symlinkSync(join(REPO, "src/engine"), join(work, "vitryc"));
  const db = join(work, "traces.sqlite3");
  const pythonPath = `${work}:${REPO}`;

  // Seed one recorded run using the real zero-dep Python SDK
  const seedScript = `
import vitryc
store = vitryc.ExecutionStore(${JSON.stringify(db)})
@vitryc.tool(kind="retrieval", effect="read")
def read_policy(): return {"ceiling": 20}
@vitryc.tool(kind="tool", effect="write")
def issue_refund(amt): return {"refunded": amt}
with vitryc.trace("demo-ts", store=store) as s:
    read_policy()
    s.set_decision("rejected")
print(s.run.id)
`;
  const origId = execFileSync("python3", ["-B", "-c", seedScript], {
    env: { ...process.env, PYTHONPATH: pythonPath },
    encoding: "utf8",
  }).trim();

  const token = "test-owner-token";
  const worker = new PythonEngineWorker({ pythonPath, cwd: REPO });
  const { server } = createStudioServer({ db, token, worker, electricOrigin: "http://127.0.0.1:3000" });

  await new Promise<void>((res) => server.listen(0, "127.0.0.1", () => res()));
  const { port } = server.address() as AddressInfo;
  const base = `http://127.0.0.1:${port}/api/projects/demo-proj/graphql`;
  const headers = { Authorization: `Bearer ${token}`, "Content-Type": "application/json" };

  try {
    // 1. Auth guard rejects missing token, GET ?query bypass, and invalid project slugs
    const unauth = await fetch(base, { method: "POST", body: JSON.stringify({ query: "{ runs { id } }" }) });
    assert.equal(unauth.status, 401);
    assert.equal(unauth.headers.get("x-content-type-options"), "nosniff");
    assert.equal(unauth.headers.get("x-frame-options"), "DENY");

    const getBypass = await fetch(`${base}?query=%7Bruns%7Bid%7D%7D`, {
      headers: { Accept: "text/html" },
    });
    assert.equal(getBypass.status, 401);

    const badSlug = await fetch(`http://127.0.0.1:${port}/api/projects/..%2Fsecret/graphql`, {
      headers,
    });
    assert.equal(badSlug.status, 400);

    // 1b. Modern GraphiQL Explorer loads cleanly on GET with Accept: text/html
    const explorerRes = await fetch(base, { headers: { Accept: "text/html" } });
    assert.equal(explorerRes.status, 200);
    const explorerHtml = await explorerRes.text();
    assert.match(explorerHtml, /Vitryc GraphQL Explorer/);

    // 2. Embedded SDL docs served cleanly from Pothos schema
    const sdlRes = await fetch(`${base}/schema`, { headers: { Authorization: `Bearer ${token}` } });
    assert.equal(sdlRes.status, 200);
    const sdl = await sdlRes.text();
    assert.match(sdl, /type Subscription/);
    assert.match(sdl, /projectEvents: ProjectEvent!/);
    assert.match(sdl, /forkRun\(/);

    // 3. Query runs + electricStatus + contracts + 10 domains via GraphQL
    const qRes = await fetch(base, {
      method: "POST",
      headers,
      body: JSON.stringify({
        query: "{ electricStatus { enabled tables } contracts { id target } domains { id industry } runs { id name mode span_count } }",
      }),
    });
    const qJson = (await qRes.json()) as {
      data: {
        electricStatus: { enabled: boolean };
        contracts: { id: string }[];
        domains: { id: string; industry: string }[];
        runs: { id: string }[];
      };
    };
    assert.equal(qJson.data.electricStatus.enabled, true);
    assert.ok(qJson.data.contracts.length >= 3);
    assert.equal(qJson.data.domains.length, 10);
    assert.equal(qJson.data.runs.length, 1);
    assert.equal(qJson.data.runs[0]?.id, origId);

    // 4. Open real GraphQL-over-SSE Subscription BEFORE triggering forkRun
    const subCtrl = new AbortController();
    const subRes = await fetch(base, {
      method: "POST",
      headers: { ...headers, Accept: "text/event-stream" },
      body: JSON.stringify({ query: "subscription { projectEvents { revision type project } }" }),
      signal: subCtrl.signal,
    });
    assert.equal(subRes.status, 200);
    assert.match(subRes.headers.get("content-type") ?? "", /text\/event-stream/);
    assert.ok(subRes.body);

    const reader = subRes.body.getReader();
    const decoder = new TextDecoder();
    const events: { revision: number; type: string; project: string }[] = [];

    const readUntil = async (count: number) => {
      let buf = "";
      while (events.length < count) {
        const { value, done } = await reader.read();
        if (done) break;
        buf += decoder.decode(value, { stream: true });
        let sep = buf.indexOf("\n\n");
        while (sep !== -1) {
          const block = buf.slice(0, sep);
          buf = buf.slice(sep + 2);
          for (const line of block.split("\n")) {
            if (line.startsWith("data:")) {
              const parsed = JSON.parse(line.slice(5).trim()) as {
                data?: { projectEvents?: { revision: number; type: string; project: string } };
              };
              if (parsed.data?.projectEvents) events.push(parsed.data.projectEvents);
            }
          }
          sep = buf.indexOf("\n\n");
        }
      }
    };

    await readUntil(1);
    assert.equal(events[0]?.type, "connected");
    assert.equal(events[0]?.project, "demo-proj");

    // 5. Execute Mutation.forkRun -> executes Python worker & pushes SSE event immediately!
    const nextEventPromise = readUntil(2);
    const mRes = await fetch(base, {
      method: "POST",
      headers,
      body: JSON.stringify({
        query: `mutation Fork($id: ID!, $in: ForkRunInput!) {
          forkRun(runId: $id, input: $in) {
            run { id parent_run_id mode }
            comparison { replayed_steps diverged_steps }
          }
        }`,
        variables: {
          id: origId,
          in: { fromSpan: "read_policy", overridesJson: JSON.stringify({ read_policy: { output: { ceiling: 50 } } }) },
        },
      }),
    });
    const mJson = (await mRes.json()) as {
      data: { forkRun: { run: { id: string; parent_run_id: string; mode: string } } };
    };
    assert.equal(mJson.data.forkRun.run.parent_run_id, origId);

    await nextEventPromise;
    assert.equal(events[1]?.type, "run.forked");
    assert.equal(events[1]?.revision, 1);

    subCtrl.abort();
    reader.releaseLock();
  } finally {
    server.close();
    rmSync(work, { recursive: true, force: true });
    void linkDir;
  }
});

test("Better Auth local-first mode, organization plugin, vitryc_ API keys, and 20-step autoLocalize", async () => {
  const work = mkdtempSync(join(tmpdir(), "vitryc-ts-auth-"));
  symlinkSync(join(REPO, "src/engine"), join(work, "vitryc"));
  const db = join(work, "traces.sqlite3");
  const pythonPath = `${work}:${REPO}`;

  // Seed a realistic 20-step production chain (buried stale read at step #8)
  const seed20 = `
from pathlib import Path
from examples import stress_chain
from vitryc.execution import ExecutionStore
store = ExecutionStore(Path(${JSON.stringify(db)}))
print(stress_chain.record(store))
store.close()
`;
  const run20Id = execFileSync("python3", ["-B", "-c", seed20], {
    env: { ...process.env, PYTHONPATH: pythonPath },
    encoding: "utf8",
  }).trim();

  const worker = new PythonEngineWorker({ pythonPath, cwd: REPO });
  const { server } = createStudioServer({
    db,
    worker,
    localFirst: true,
    auth: { defaultOrgName: "Vitro Local" },
  });

  await new Promise<void>((res) => server.listen(0, "127.0.0.1", () => res()));
  const { port } = server.address() as AddressInfo;
  const origin = `http://127.0.0.1:${port}`;
  const gqlUrl = `${origin}/api/projects/demo-proj/graphql`;

  try {
    // 1. Local-first session bootstrap issues a real Better Auth HttpOnly cookie
    const bootRes = await fetch(`${origin}/api/auth/local-session`, { method: "POST" });
    assert.equal(bootRes.status, 200);
    const bootBody = (await bootRes.json()) as {
      mode: string;
      userId: string;
      organizationId: string;
      organizationSlug: string;
    };
    assert.equal(bootBody.mode, "local-first");
    assert.ok(bootBody.userId);
    assert.ok(bootBody.organizationId);
    const setCookies = bootRes.headers.getSetCookie();
    assert.ok(setCookies.length > 0, "Expected Better Auth Set-Cookie header");
    const cookieHeader = setCookies.map((c) => c.split(";")[0]).join("; ");

    // 2. Cookie session authenticates GraphQL viewer & lists default organization
    const viewerRes = await fetch(gqlUrl, {
      method: "POST",
      headers: { "Content-Type": "application/json", Cookie: cookieHeader },
      body: JSON.stringify({
        query:
          "{ viewer { authenticated mode localFirst activeOrganizationId organizations { id name slug } } }",
      }),
    });
    assert.equal(viewerRes.status, 200);
    const viewerJson = (await viewerRes.json()) as {
      data: {
        viewer: {
          authenticated: boolean;
          mode: string;
          localFirst: boolean;
          activeOrganizationId: string;
          organizations: Array<{ id: string; name: string; slug: string }>;
        };
      };
    };
    assert.equal(viewerJson.data.viewer.authenticated, true);
    assert.equal(viewerJson.data.viewer.mode, "session");
    assert.equal(viewerJson.data.viewer.localFirst, true);
    assert.ok(viewerJson.data.viewer.organizations.length >= 1);

    // 3. Create & switch Better Auth organization
    const orgRes = await fetch(gqlUrl, {
      method: "POST",
      headers: { "Content-Type": "application/json", Cookie: cookieHeader },
      body: JSON.stringify({
        query: `mutation { createOrganization(name: "Vitro Core", slug: "vitro-core") { id name slug role } }`,
      }),
    });
    const orgJson = (await orgRes.json()) as {
      data: { createOrganization: { id: string; name: string; slug: string } };
    };
    assert.equal(orgJson.data.createOrganization.slug, "vitro-core");

    const switchRes = await fetch(gqlUrl, {
      method: "POST",
      headers: { "Content-Type": "application/json", Cookie: cookieHeader },
      body: JSON.stringify({
        query: `mutation Switch($orgId: ID!) { setActiveOrganization(organizationId: $orgId) { id slug } }`,
        variables: { orgId: orgJson.data.createOrganization.id },
      }),
    });
    const switchJson = (await switchRes.json()) as {
      data: { setActiveOrganization: { id: string; slug: string } };
    };
    assert.equal(switchJson.data.setActiveOrganization.slug, "vitro-core");

    // 4. Generate vitryc_ API key via Better Auth apiKey plugin, authenticate with it, then revoke it
    const keyRes = await fetch(gqlUrl, {
      method: "POST",
      headers: { "Content-Type": "application/json", Cookie: cookieHeader },
      body: JSON.stringify({
        query: `mutation { createApiKey(name: "ci-runner", role: "writer", expiresInDays: 7) { key record { id name prefix enabled role } } }`,
      }),
    });
    const keyJson = (await keyRes.json()) as {
      data: {
        createApiKey: {
          key: string;
          record: { id: string; name: string; prefix: string; enabled: boolean; role: string };
        };
      };
    };
    const apiKeySecret = keyJson.data.createApiKey.key;
    const apiKeyId = keyJson.data.createApiKey.record.id;
    assert.ok(apiKeySecret.startsWith("vitryc_"), "Expected vitryc_ prefix on API key");
    assert.equal(keyJson.data.createApiKey.record.role, "writer");

    // Authenticate using x-api-key header (and Bearer vitryc_...)
    const apiKeyAuthRes = await fetch(gqlUrl, {
      method: "POST",
      headers: { "Content-Type": "application/json", "x-api-key": apiKeySecret },
      body: JSON.stringify({ query: "{ viewer { authenticated mode name role } }" }),
    });
    const apiKeyAuthJson = (await apiKeyAuthRes.json()) as {
      data: { viewer: { authenticated: boolean; mode: string; name: string; role: string } };
    };
    assert.equal(apiKeyAuthJson.data.viewer.authenticated, true);
    assert.equal(apiKeyAuthJson.data.viewer.mode, "api-key");
    assert.equal(apiKeyAuthJson.data.viewer.role, "writer");

    // Revoke API key and confirm immediate rejection
    const revokeRes = await fetch(gqlUrl, {
      method: "POST",
      headers: { "Content-Type": "application/json", Cookie: cookieHeader },
      body: JSON.stringify({
        query: `mutation Revoke($id: ID!) { revokeApiKey(keyId: $id) }`,
        variables: { id: apiKeyId },
      }),
    });
    const revokeJson = (await revokeRes.json()) as { data: { revokeApiKey: boolean } };
    assert.equal(revokeJson.data.revokeApiKey, true);

    const revokedAttempt = await fetch(gqlUrl, {
      method: "POST",
      headers: { "Content-Type": "application/json", "x-api-key": apiKeySecret },
      body: JSON.stringify({ query: "{ viewer { authenticated } }" }),
    });
    assert.equal(revokedAttempt.status, 401);

    // 5. Automated suspect-step ranking & guarded autoLocalize on a 20-step production trace (0 live writes)
    const suggestRes = await fetch(gqlUrl, {
      method: "POST",
      headers: { "Content-Type": "application/json", Cookie: cookieHeader },
      body: JSON.stringify({
        query: `query Suggest($id: ID!) { suggestFixes(runId: $id, limit: 3) { seq name score suggestedOverrideJson reasons } }`,
        variables: { id: run20Id },
      }),
    });
    const suggestJson = (await suggestRes.json()) as {
      data: {
        suggestFixes: Array<{
          seq: number;
          name: string;
          score: number;
          suggestedOverrideJson: string | null;
        }>;
      };
    };
    assert.equal(suggestJson.data.suggestFixes[0]?.seq, 8);
    assert.equal(suggestJson.data.suggestFixes[0]?.name, "fetch_canary_error_budget");
    assert.ok(suggestJson.data.suggestFixes[0]?.suggestedOverrideJson);

    const locRes = await fetch(gqlUrl, {
      method: "POST",
      headers: { "Content-Type": "application/json", Cookie: cookieHeader },
      body: JSON.stringify({
        query: `mutation AutoLoc($id: ID!) {
          autoLocalize(runId: $id, maxCandidates: 3) {
            run_id
            span_count
            confirmed { seq name fork_decision fork_evidence replayed_steps blocked_writes resolved }
          }
        }`,
        variables: { id: run20Id },
      }),
    });
    const locJson = (await locRes.json()) as {
      data: {
        autoLocalize: {
          span_count: number;
          confirmed: {
            seq: number;
            name: string;
            fork_decision: string;
            fork_evidence: string;
            replayed_steps: number;
            blocked_writes: number;
            resolved: boolean;
          } | null;
        };
      };
    };
    assert.equal(locJson.data.autoLocalize.span_count, 20);
    assert.ok(locJson.data.autoLocalize.confirmed);
    assert.equal(locJson.data.autoLocalize.confirmed.seq, 8);
    assert.equal(locJson.data.autoLocalize.confirmed.name, "fetch_canary_error_budget");
    assert.equal(locJson.data.autoLocalize.confirmed.fork_decision, "rollback");
    assert.equal(locJson.data.autoLocalize.confirmed.fork_evidence, "clear");
    assert.equal(locJson.data.autoLocalize.confirmed.replayed_steps, 8);
    assert.equal(locJson.data.autoLocalize.confirmed.blocked_writes, 0);
    assert.equal(locJson.data.autoLocalize.confirmed.resolved, true);

    // 6. Two-stage Why & Audit report works end-to-end over GraphQL (phase breakdown + Stage 1->2 atoms + presets)
    const auditRes = await fetch(gqlUrl, {
      method: "POST",
      headers: { "Content-Type": "application/json", Cookie: cookieHeader },
      body: JSON.stringify({
        query: `query Audit($id: ID!) { auditRun(runId: $id) }`,
        variables: { id: run20Id },
      }),
    });
    const auditJson = (await auditRes.json()) as { data: { auditRun: string } };
    const auditReport = JSON.parse(auditJson.data.auditRun) as {
      phases: Array<{ phase: string; count: number }>;
      attribution: { components: Array<{ name: string; atoms: unknown[] }> };
      presets: Array<{ id: string }>;
    };
    assert.equal(auditReport.phases.length, 4);
    assert.ok(auditReport.attribution.components.length >= 1);
    assert.ok(auditReport.presets.length >= 1);
  } finally {
    server.close();
    rmSync(work, { recursive: true, force: true });
  }
});

test("GraphQL billingPlans, billingStatus, Stripe webhook HMAC, githubAppStatus, and reportCiCheck", async () => {
  const { createHmac } = await import("node:crypto");
  const work = mkdtempSync(join(tmpdir(), "vitryc-billing-test-"));
  const db = join(work, "traces.sqlite3");
  const webhookSecret = "whsec_test_vitryc_123";
  const { server } = createStudioServer({
    db,
    localFirst: true,
    billing: { stripeWebhookSecret: webhookSecret },
    githubApp: { studioUrl: "https://studio.vitryc.dev", webhookSecret: "ghwh_test_vitryc_123" },
  });

  await new Promise<void>((resolve) => server.listen(0, "127.0.0.1", resolve));
  const address = server.address();
  assert.ok(address && typeof address === "object");
  const baseUrl = `http://127.0.0.1:${address.port}`;

  try {
    const qRes = await fetch(`${baseUrl}/api/auth/graphql`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        query: `{
          viewer { activeOrganizationId }
          billingPlans { id name priceMonthlyUsd trialDays }
          billingStatus { organizationId planId status }
          githubAppStatus { configured studioUrl installUrl }
        }`,
      }),
    });
    assert.equal(qRes.status, 200);
    const qJson = (await qRes.json()) as {
      data: {
        viewer: { activeOrganizationId: string };
        billingPlans: Array<{ id: string; priceMonthlyUsd: number; trialDays: number }>;
        billingStatus: { planId: string };
        githubAppStatus: { configured: boolean; studioUrl: string };
      };
    };
    assert.equal(qJson.data.billingPlans.length, 3);
    assert.equal(qJson.data.billingPlans.find((p) => p.id === "team")?.trialDays, 14);
    assert.equal(qJson.data.billingPlans.find((p) => p.id === "free")?.trialDays, 0);
    assert.equal(qJson.data.billingStatus.planId, "free");
    assert.equal(qJson.data.githubAppStatus.studioUrl, "https://studio.vitryc.dev");

    const orgId = qJson.data.viewer.activeOrganizationId;
    const payload = JSON.stringify({
      type: "checkout.session.completed",
      data: {
        object: {
          customer: "cus_test_1",
          subscription: "sub_test_1",
          payment_status: "no_payment_required",
          metadata: { organizationId: orgId, planId: "team" },
        },
      },
    });
    const badWh = await fetch(`${baseUrl}/api/billing/webhook`, {
      method: "POST",
      headers: { "Content-Type": "application/json", "stripe-signature": "t=1,v1=deadbeef" },
      body: payload,
    });
    assert.equal(badWh.status, 400);

    const ts = Math.floor(Date.now() / 1000);
    const sig = createHmac("sha256", webhookSecret).update(`${ts}.${payload}`, "utf8").digest("hex");
    const okWh = await fetch(`${baseUrl}/api/billing/webhook`, {
      method: "POST",
      headers: { "Content-Type": "application/json", "stripe-signature": `t=${ts},v1=${sig}` },
      body: payload,
    });
    assert.equal(okWh.status, 200);

    const afterPlan = await fetch(`${baseUrl}/api/auth/graphql`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ query: "{ billingStatus { planId status } }" }),
    });
    const afterJson = (await afterPlan.json()) as { data: { billingStatus: { planId: string; status: string } } };
    assert.equal(afterJson.data.billingStatus.planId, "team");
    assert.equal(afterJson.data.billingStatus.status, "trialing");

    // Verify subscription conversion from trialing -> active via subscription.updated webhook
    const subActivePayload = JSON.stringify({
      type: "customer.subscription.updated",
      data: {
        object: {
          id: "sub_test_1",
          customer: "cus_test_1",
          status: "active",
        },
      },
    });
    const subSig = createHmac("sha256", webhookSecret).update(`${ts}.${subActivePayload}`, "utf8").digest("hex");
    const subRes = await fetch(`${baseUrl}/api/billing/webhook`, {
      method: "POST",
      headers: { "Content-Type": "application/json", "stripe-signature": `t=${ts},v1=${subSig}` },
      body: subActivePayload,
    });
    assert.equal(subRes.status, 200);
    const afterActive = await fetch(`${baseUrl}/api/auth/graphql`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ query: "{ billingStatus { planId status } }" }),
    });
    const afterActiveJson = (await afterActive.json()) as { data: { billingStatus: { planId: string; status: string } } };
    assert.equal(afterActiveJson.data.billingStatus.planId, "team");
    assert.equal(afterActiveJson.data.billingStatus.status, "active");

    const repRes = await fetch(`${baseUrl}/api/auth/graphql`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        query: `mutation Rep($r: String!) { reportCiCheck(recordJson: $r) { delivered mode title detailsUrl } }`,
        variables: {
          r: JSON.stringify({
            repository: "vitro-dynamics/vitryc",
            commit: "abc1234",
            pr: 16,
            all_passed: true,
            policies: [{ id: "deploy-guard-v1", description: "Private Postgres", passed: true, live_writes: 0 }],
          }),
        },
      }),
    });
    assert.equal(repRes.status, 200);
    const repJson = (await repRes.json()) as {
      data: { reportCiCheck: { mode: string; detailsUrl: string; title: string } };
    };
    assert.equal(repJson.data.reportCiCheck.mode, "dry-run");
    assert.equal(repJson.data.reportCiCheck.detailsUrl, "https://studio.vitryc.dev/#/default/devtools");
    assert.ok(repJson.data.reportCiCheck.title.includes("1/1 policies passed"));

    // Verify GitHub App webhook HMAC-SHA256 (reject bad sig, accept signed ping)
    const ghBody = JSON.stringify({ zen: "Keep it simple.", repository: { full_name: "vitro-dynamics/vitryc" } });
    const badGh = await fetch(`${baseUrl}/api/github/webhook`, {
      method: "POST",
      headers: { "Content-Type": "application/json", "x-github-event": "ping", "x-hub-signature-256": "sha256=deadbeef" },
      body: ghBody,
    });
    assert.equal(badGh.status, 401);

    const ghSig = `sha256=${createHmac("sha256", "ghwh_test_vitryc_123").update(ghBody, "utf8").digest("hex")}`;
    const okGh = await fetch(`${baseUrl}/api/github/webhook`, {
      method: "POST",
      headers: { "Content-Type": "application/json", "x-github-event": "ping", "x-hub-signature-256": ghSig },
      body: ghBody,
    });
    assert.equal(okGh.status, 200);
    const okGhJson = (await okGh.json()) as { ok: boolean; event: string };
    assert.equal(okGhJson.ok, true);
    assert.equal(okGhJson.event, "ping");
  } finally {
    server.close();
    rmSync(work, { recursive: true, force: true });
  }
});

test("Cloud Studio mode serves /health, email sign-up, auto-workspace /api/me, and static SPA", async () => {
  const work = mkdtempSync(join(tmpdir(), "vitryc-cloud-test-"));
  symlinkSync(join(REPO, "src/engine"), join(work, "vitryc"));
  const pythonPath = `${work}:${REPO}`;
  const dbPath = join(work, "traces.sqlite3");
  const authDbPath = join(work, "auth.sqlite3");
  const staticDir = join(work, "dist");
  mkdirSync(staticDir, { recursive: true });
  writeFileSync(join(staticDir, "index.html"), "<!doctype html><title>Vitryc Cloud</title>");

  const { server } = createStudioServer({
    db: dbPath,
    localFirst: false,
    staticDir,
    worker: new PythonEngineWorker({ pythonPath }),
    auth: { authDbPath, localFirst: false, secret: "vitryc-test-cloud-secret-1234567890" },
    billing: { authDbPath },
  });
  await new Promise<void>((resolve) => server.listen(0, "127.0.0.1", resolve));
  const address = server.address();
  assert.ok(address && typeof address === "object");
  const baseUrl = `http://127.0.0.1:${address.port}`;

  try {
    const health = await fetch(`${baseUrl}/health`);
    assert.equal(health.status, 200);
    const indexRes = await fetch(`${baseUrl}/`);
    assert.equal(indexRes.status, 200);
    assert.ok((await indexRes.text()).includes("Vitryc Cloud"));

    const anonMe = await fetch(`${baseUrl}/api/me`);
    assert.equal(anonMe.status, 401);

    const signUp = await fetch(`${baseUrl}/api/auth/sign-up/email`, {
      method: "POST",
      headers: { "Content-Type": "application/json", Origin: baseUrl },
      body: JSON.stringify({
        name: "Maya Founder",
        email: "maya@acme.ai",
        password: "StrongPassword123!",
      }),
    });
    assert.equal(signUp.status, 200);
    const setCookies = signUp.headers.getSetCookie?.() ?? [];
    const cookieHeader = setCookies.map((c) => c.split(";")[0]).join("; ");
    assert.ok(cookieHeader.length > 0);

    const meRes = await fetch(`${baseUrl}/api/me`, {
      headers: { Cookie: cookieHeader },
    });
    assert.equal(meRes.status, 200);
    const meJson = (await meRes.json()) as {
      actor: string;
      projects: Array<{ id: string; organization: string; role: string }>;
    };
    assert.equal(meJson.actor, "maya@acme.ai");
    assert.equal(meJson.projects.length, 1);
    assert.equal(meJson.projects[0]?.role, "owner");

    const ovRes = await fetch(`${baseUrl}/api/projects/${meJson.projects[0]!.id}/overview`, {
      headers: { Cookie: cookieHeader },
    });
    assert.equal(ovRes.status, 200);

    // Verify SSO provider discovery endpoint (Google, GitHub, Microsoft/Azure)
    const providersRes = await fetch(`${baseUrl}/api/auth/providers`);
    assert.equal(providersRes.status, 200);
    const providersJson = (await providersRes.json()) as {
      google: boolean;
      github: boolean;
      microsoft: boolean;
    };
    assert.equal(typeof providersJson.google, "boolean");
    assert.equal(typeof providersJson.github, "boolean");
    assert.equal(typeof providersJson.microsoft, "boolean");

    // Verify Better Auth Organization Team Management (owner RBAC, invite, resend, last-owner guard, revoke)
    const teamBefore = (await (
      await fetch(`${baseUrl}/api/auth/graphql`, {
        method: "POST",
        headers: { "Content-Type": "application/json", Cookie: cookieHeader },
        body: JSON.stringify({
          query:
            "{ organizationTeam { organizationId organizationSlug currentUserRole canManageTeam members { id email role } invitations { id } } }",
        }),
      })
    ).json()) as {
      data: {
        organizationTeam: {
          organizationId: string;
          organizationSlug: string;
          currentUserRole: string;
          canManageTeam: boolean;
          members: Array<{ id: string; email: string; role: string }>;
          invitations: Array<{ id: string }>;
        };
      };
    };
    assert.equal(teamBefore.data.organizationTeam.currentUserRole, "owner");
    assert.equal(teamBefore.data.organizationTeam.canManageTeam, true);
    assert.equal(teamBefore.data.organizationTeam.members.length, 1);
    assert.equal(teamBefore.data.organizationTeam.members[0]?.email, "maya@acme.ai");

    // Demoting the sole remaining Owner must be blocked cleanly
    const soleOwnerDemote = (await (
      await fetch(`${baseUrl}/api/auth/graphql`, {
        method: "POST",
        headers: { "Content-Type": "application/json", Cookie: cookieHeader },
        body: JSON.stringify({
          query:
            "mutation($id: ID!) { updateOrganizationMemberRole(memberId: $id, role: \"member\") }",
          variables: { id: teamBefore.data.organizationTeam.members[0]!.id },
        }),
      })
    ).json()) as { errors?: Array<{ message: string }> };
    assert.ok((soleOwnerDemote.errors?.length ?? 0) > 0, "Must block demoting the last Owner");

    const invited = (await (
      await fetch(`${baseUrl}/api/auth/graphql`, {
        method: "POST",
        headers: { "Content-Type": "application/json", Cookie: cookieHeader },
        body: JSON.stringify({
          query:
            'mutation { inviteOrganizationMember(email: "teammate@acme.ai", role: "admin") { id email role inviteUrl } }',
        }),
      })
    ).json()) as {
      data: {
        inviteOrganizationMember: { id: string; email: string; role: string; inviteUrl: string };
      };
    };
    assert.equal(invited.data.inviteOrganizationMember.email, "teammate@acme.ai");
    assert.equal(invited.data.inviteOrganizationMember.role, "admin");
    assert.ok(invited.data.inviteOrganizationMember.inviteUrl.includes("invite="));

    const resent = (await (
      await fetch(`${baseUrl}/api/auth/graphql`, {
        method: "POST",
        headers: { "Content-Type": "application/json", Cookie: cookieHeader },
        body: JSON.stringify({
          query:
            "mutation($id: ID!) { resendOrganizationInvitation(invitationId: $id) { id email role inviteUrl } }",
          variables: { id: invited.data.inviteOrganizationMember.id },
        }),
      })
    ).json()) as {
      data: {
        resendOrganizationInvitation: { id: string; email: string; role: string; inviteUrl: string };
      };
    };
    assert.equal(resent.data.resendOrganizationInvitation.email, "teammate@acme.ai");
    assert.notEqual(
      resent.data.resendOrganizationInvitation.id,
      invited.data.inviteOrganizationMember.id,
    );

    const revoked = (await (
      await fetch(`${baseUrl}/api/auth/graphql`, {
        method: "POST",
        headers: { "Content-Type": "application/json", Cookie: cookieHeader },
        body: JSON.stringify({
          query: "mutation($id: ID!) { cancelOrganizationInvitation(invitationId: $id) }",
          variables: { id: resent.data.resendOrganizationInvitation.id },
        }),
      })
    ).json()) as { data: { cancelOrganizationInvitation: boolean } };
    assert.equal(revoked.data.cancelOrganizationInvitation, true);

    // Hosted Cloud Studio must refuse synthetic demo seeding
    const seedRes = await fetch(`${baseUrl}/api/projects/${meJson.projects[0]!.id}/graphql`, {
      method: "POST",
      headers: { "Content-Type": "application/json", Cookie: cookieHeader },
      body: JSON.stringify({ query: "mutation { seedSampleRun { id name status } }" }),
    });
    assert.equal(seedRes.status, 200);
    const seedJson = (await seedRes.json()) as { errors?: Array<{ message: string }> };
    assert.ok(
      seedJson.errors?.some((e) => e.message.includes("disabled in hosted Cloud Studio")),
      "Cloud Studio must refuse synthetic demo runs",
    );

    // Record a real CI execution in Org A via reportCiCheck and verify it populates DevTools runs
    const ciRecord = JSON.stringify({
      repository: "acme/agent-service",
      commit: "abcdef1234567890",
      pr: 99,
      all_passed: false,
      policies: [
        { id: "refund-cap", passed: false, summary: "Refund exceeded $50 threshold" },
        { id: "write-guard", passed: true, summary: "0 live writes" },
      ],
    });
    const ciRes = await fetch(`${baseUrl}/api/projects/${meJson.projects[0]!.id}/graphql`, {
      method: "POST",
      headers: { "Content-Type": "application/json", Cookie: cookieHeader },
      body: JSON.stringify({
        query: "mutation($r: String!) { reportCiCheck(recordJson: $r) { delivered mode title } }",
        variables: { r: ciRecord },
      }),
    });
    assert.equal(ciRes.status, 200);

    const orgARunsRes = (await (
      await fetch(`${baseUrl}/api/projects/${meJson.projects[0]!.id}/graphql`, {
        method: "POST",
        headers: { "Content-Type": "application/json", Cookie: cookieHeader },
        body: JSON.stringify({ query: "{ runs { id name mode status evidence_status started_at } }" }),
      })
    ).json()) as { data: { runs: Array<{ id: string; name: string; evidence_status: string; started_at: string }> } };
    assert.equal(orgARunsRes.data.runs.length, 1);
    const orgARunId = orgARunsRes.data.runs[0]!.id;
    assert.ok(orgARunId);
    assert.match(orgARunsRes.data.runs[0]!.name, /acme\/agent-service PR #99/);
    assert.equal(orgARunsRes.data.runs[0]!.evidence_status, "violation");
    assert.ok(orgARunsRes.data.runs[0]!.started_at);

    const signUpB = await fetch(`${baseUrl}/api/auth/sign-up/email`, {
      method: "POST",
      headers: { "Content-Type": "application/json", Origin: baseUrl },
      body: JSON.stringify({
        name: "Liam Rival",
        email: "liam@othercorp.ai",
        password: "StrongPassword123!",
      }),
    });
    assert.equal(signUpB.status, 200);
    const cookieB = (signUpB.headers.getSetCookie?.() ?? []).map((c) => c.split(";")[0]).join("; ");
    const meB = (await (await fetch(`${baseUrl}/api/me`, { headers: { Cookie: cookieB } })).json()) as {
      projects: Array<{ id: string }>;
    };
    const orgBRuns = (await (
      await fetch(`${baseUrl}/api/projects/${meB.projects[0]!.id}/graphql`, {
        method: "POST",
        headers: { "Content-Type": "application/json", Cookie: cookieB },
        body: JSON.stringify({ query: "{ runs { id } }" }),
      })
    ).json()) as { data: { runs: Array<{ id: string }> } };
    assert.equal(orgBRuns.data.runs.length, 0);

    const orgBLeak = (await (
      await fetch(`${baseUrl}/api/projects/${meB.projects[0]!.id}/graphql`, {
        method: "POST",
        headers: { "Content-Type": "application/json", Cookie: cookieB },
        body: JSON.stringify({ query: `query($id: ID!) { run(id: $id) { id } }`, variables: { id: orgARunId } }),
      })
    ).json()) as { errors?: Array<{ message: string }> };
    assert.ok((orgBLeak.errors?.length ?? 0) > 0, "Org B must never read Org A runs");

    // Verify self-contained Cloud Studio "Add the example case" (template -> playback -> overview -> detail -> review)
    const projA = meJson.projects[0]!.id;
    const tplRes = await fetch(`${baseUrl}/api/projects/${projA}/template`, {
      headers: { Cookie: cookieHeader },
    });
    assert.equal(tplRes.status, 200);
    const tpl = (await tplRes.json()) as Record<string, unknown>;
    assert.equal(tpl.starter, "refund-dispute");

    const playRes = await fetch(`${baseUrl}/api/projects/${projA}/playbacks`, {
      method: "POST",
      headers: { "Content-Type": "application/json", Cookie: cookieHeader },
      body: JSON.stringify(tpl),
    });
    assert.equal(playRes.status, 200);
    const receipt = (await playRes.json()) as { id: string; pin: string };
    assert.ok(receipt.id && receipt.pin);

    const caseOvRes = await fetch(`${baseUrl}/api/projects/${projA}/overview`, {
      headers: { Cookie: cookieHeader },
    });
    assert.equal(caseOvRes.status, 200);
    const ov = (await caseOvRes.json()) as { revision: number; items: Array<{ id: string; title: string; status: string }> };
    const foundPlayback = ov.items.find((i) => i.id === receipt.id);
    assert.ok(foundPlayback, "Playback case must appear in overview");
    assert.equal(foundPlayback.status, "violation");

    const revRes = await fetch(`${baseUrl}/api/projects/${projA}/cases/${receipt.id}/reviews`, {
      method: "POST",
      headers: { "Content-Type": "application/json", Cookie: cookieHeader },
      body: JSON.stringify({
        submission: "sub-1",
        expected_version: 0,
        pin: receipt.pin,
        before: 10,
        after: 15,
        disposition: "escalate",
        note: "Chargeback arrived at T15 after approval.",
      }),
    });
    assert.equal(revRes.status, 200);
    const revJson = (await revRes.json()) as { version: number };
    assert.equal(revJson.version, 1);

    // Org B must never see Org A cases
    const orgBDetail = await fetch(`${baseUrl}/api/projects/${meB.projects[0]!.id}/cases/${receipt.id}`, {
      headers: { Cookie: cookieB },
    });
    assert.equal(orgBDetail.status, 404);

    // Regression: Exact Studio Web DevTools queries (ExecutionRun.recordReview + Query.differential)
    const runDetailRes = await fetch(`${baseUrl}/api/projects/${projA}/graphql`, {
      method: "POST",
      headers: { "Content-Type": "application/json", Cookie: cookieHeader },
      body: JSON.stringify({
        query: `query Run($id: ID!) { run(id: $id) { recordReview { state origin source revision coverage witness corroboration prevention { status case arm change cases trials } field op claim fact reason reference verdict at known canonical } id name mode status parent_run_id forked_from_span_id evidence_status started_at latency_ms input_tokens output_tokens span_count decisionJson evidenceJson overridesJson spans { id seq parent_id name kind effect status model error input_tokens output_tokens latency_ms replayed_from_span_id overridden inputJson outputJson contextJson } } }`,
        variables: { id: orgARunId },
      }),
    });
    assert.equal(runDetailRes.status, 200);
    const runDetailJson = (await runDetailRes.json()) as {
      errors?: Array<{ message: string }>;
      data?: { run?: { id: string; recordReview: unknown; spans: Array<{ name: string }> } };
    };
    assert.equal(runDetailJson.errors, undefined, `Unexpected GraphQL errors: ${JSON.stringify(runDetailJson.errors)}`);
    assert.equal(runDetailJson.data?.run?.id, orgARunId);
    assert.equal(runDetailJson.data?.run?.recordReview, null);
    assert.ok((runDetailJson.data?.run?.spans.length ?? 0) > 0);

    const diffRes = await fetch(`${baseUrl}/api/projects/${projA}/graphql`, {
      method: "POST",
      headers: { "Content-Type": "application/json", Cookie: cookieHeader },
      body: JSON.stringify({
        query: `query CompareSupport($id: ID!, $branches: [ID!]!, $at: Int, $known: Int) {
          differential(runId: $id, branches: $branches, at: $at, known: $known) {
            runnable models sources { name at seen } question { subject contract positive negative at known }
            reference { status target failed missing } runs { run decision support measured changed { decision support path } }
          }
        }`,
        variables: { id: orgARunId, branches: [] },
      }),
    });
    assert.equal(diffRes.status, 200);
    const diffJson = (await diffRes.json()) as {
      errors?: Array<{ message: string }>;
      data?: { differential: unknown };
    };
    assert.equal(diffJson.errors, undefined, `Unexpected differential errors: ${JSON.stringify(diffJson.errors)}`);
    assert.equal(diffJson.data?.differential, null);

    // Fork cleanup & execution delete lifecycle
    const forkForClean = (await (
      await fetch(`${baseUrl}/api/projects/${projA}/graphql`, {
        method: "POST",
        headers: { "Content-Type": "application/json", Cookie: cookieHeader },
        body: JSON.stringify({
          query: `mutation($id: ID!, $input: ForkRunInput!) { forkRun(runId: $id, input: $input) { run { id parent_run_id } } }`,
          variables: {
            id: orgARunId,
            input: { fromSpan: "0", overridesJson: JSON.stringify({ "0": { output: { passed: true } } }), allowSideEffects: false },
          },
        }),
      })
    ).json()) as { data: { forkRun: { run: { id: string; parent_run_id: string } } } };
    assert.equal(forkForClean.data.forkRun.run.parent_run_id, orgARunId);

    const cleanedForks = (await (
      await fetch(`${baseUrl}/api/projects/${projA}/graphql`, {
        method: "POST",
        headers: { "Content-Type": "application/json", Cookie: cookieHeader },
        body: JSON.stringify({
          query: "mutation($id: ID!) { deleteForks(parentRunId: $id) }",
          variables: { id: orgARunId },
        }),
      })
    ).json()) as { data: { deleteForks: number } };
    assert.equal(cleanedForks.data.deleteForks, 1);

    const deletedRun = (await (
      await fetch(`${baseUrl}/api/projects/${projA}/graphql`, {
        method: "POST",
        headers: { "Content-Type": "application/json", Cookie: cookieHeader },
        body: JSON.stringify({
          query: "mutation($id: ID!) { deleteRun(runId: $id, includeForks: true) }",
          variables: { id: orgARunId },
        }),
      })
    ).json()) as { data: { deleteRun: number } };
    assert.equal(deletedRun.data.deleteRun, 1);

    const afterDelete = (await (
      await fetch(`${baseUrl}/api/projects/${projA}/graphql`, {
        method: "POST",
        headers: { "Content-Type": "application/json", Cookie: cookieHeader },
        body: JSON.stringify({ query: "{ runs { id } }" }),
      })
    ).json()) as { data: { runs: Array<{ id: string }> } };
    assert.equal(afterDelete.data.runs.length, 0);

    // Wave 2: Open-Weight Hugging Face proxy (status, deterministic sweep, SSRF block)
    const owRes = await fetch(`${baseUrl}/api/projects/${projA}/graphql`, {
      method: "POST",
      headers: { "Content-Type": "application/json", Cookie: cookieHeader },
      body: JSON.stringify({
        query: `mutation {
          runOpenWeightProbe(
            modelId: "allenai/OLMo-2-1124-13B-Instruct"
            cleanPrompt: "Registry shows build-99 signed."
            corruptedPrompt: "Cache shows stale build-41."
            layer: 18
            hook: "resid_post"
            intervention: "patch"
          ) {
            live providerLabel modelId endpointUrl layer baselineProb patchedProb delta
            sweep { layer recovery baseline }
          }
        }`,
      }),
    });
    assert.equal(owRes.status, 200);
    const owJson = (await owRes.json()) as {
      errors?: Array<{ message: string }>;
      data?: { runOpenWeightProbe: { layer: number; endpointUrl: string; sweep: Array<{ layer: number }> } };
    };
    assert.equal(owJson.errors, undefined);
    assert.equal(owJson.data?.runOpenWeightProbe.layer, 18);
    assert.equal(owJson.data?.runOpenWeightProbe.endpointUrl, "https://router.huggingface.co/v1");
    assert.ok((owJson.data?.runOpenWeightProbe.sweep.length ?? 0) >= 10);

    // Wave 2: Multi-project org control plane + reportCiCheck auto-routing repo project "vitryc"
    const createProjRes = await fetch(`${baseUrl}/api/projects/${projA}/graphql`, {
      method: "POST",
      headers: { "Content-Type": "application/json", Cookie: cookieHeader },
      body: JSON.stringify({
        query: `mutation { createProject(name: "Sede", description: "Sede agent workflows") { id slug name organizationName } }`,
      }),
    });
    const createProjJson = (await createProjRes.json()) as {
      data?: { createProject: { slug: string; name: string } };
    };
    assert.equal(createProjJson.data?.createProject.slug, "sede");

    // Verify API-key authenticated reportCiCheck (how GitHub Actions actually calls Studio!)
    // auto-registers the repo project ("vitryc") under the org and populates its Overview!
    const ciKeyRes = await fetch(`${baseUrl}/api/projects/${projA}/graphql`, {
      method: "POST",
      headers: { "Content-Type": "application/json", Cookie: cookieHeader },
      body: JSON.stringify({
        query: `mutation { createApiKey(name: "gha-ci", role: "writer") { key } }`,
      }),
    });
    const ciKeyJson = (await ciKeyRes.json()) as {
      data?: { createApiKey: { key: string } };
    };
    const ghaKey = ciKeyJson.data!.createApiKey.key;

    const ciReportRes = await fetch(`${baseUrl}/api/projects/default/graphql`, {
      method: "POST",
      headers: { "Content-Type": "application/json", "x-api-key": ghaKey },
      body: JSON.stringify({
        query: `mutation R($r: String!) { reportCiCheck(recordJson: $r) { delivered mode } }`,
        variables: {
          r: JSON.stringify({
            repository: "vitro-dynamics/vitryc",
            commit: "abcdef1234567",
            pr: 26,
            all_passed: true,
            policies: [{ id: "release-gate", passed: true }],
          }),
        },
      }),
    });
    assert.equal(ciReportRes.status, 200);

    const meAfter = (await (await fetch(`${baseUrl}/api/me`, { headers: { Cookie: cookieHeader } })).json()) as {
      projects: Array<{ id: string; name: string; organization: string }>;
    };
    const slugs = meAfter.projects.map((p) => p.id);
    assert.ok(slugs.includes("sede"), `Expected custom project 'sede' in ${JSON.stringify(slugs)}`);
    assert.ok(slugs.includes("vitryc"), `Expected auto-connected CI project 'vitryc' in ${JSON.stringify(slugs)}`);

    const vitrycOv = (await (
      await fetch(`${baseUrl}/api/projects/vitryc/overview`, { headers: { Cookie: cookieHeader } })
    ).json()) as { items: Array<{ source: string; title: string }> };
    assert.ok(
      vitrycOv.items.some((i) => i.source === "github-actions"),
      "Expected vitryc project overview to contain synced GitHub Actions telemetry",
    );

    // Wave 2: Violation Alerts + Teammate Verification Assignments
    const alertSaveRes = await fetch(`${baseUrl}/api/projects/${projA}/graphql`, {
      method: "POST",
      headers: { "Content-Type": "application/json", Cookie: cookieHeader },
      body: JSON.stringify({
        query: `mutation {
          updateAlertSettings(
            emailEnabled: true
            recipients: ["oncall@vitrodynamics.io"]
            onViolation: true
            onCiFail: true
          ) { projectId recipients emailEnabled onViolation onCiFail }
        }`,
      }),
    });
    const alertSaveJson = (await alertSaveRes.json()) as {
      data?: { updateAlertSettings: { recipients: string[]; emailEnabled: boolean } };
    };
    assert.deepEqual(alertSaveJson.data?.updateAlertSettings.recipients, ["oncall@vitrodynamics.io"]);

    const assignRes = await fetch(`${baseUrl}/api/projects/${projA}/graphql`, {
      method: "POST",
      headers: { "Content-Type": "application/json", Cookie: cookieHeader },
      body: JSON.stringify({
        query: `mutation {
          assignVerification(
            targetType: "run"
            targetId: "${orgARunId}"
            targetTitle: "release-check"
            assigneeEmail: "reviewer@vitrodynamics.io"
            assigneeName: "Reviewer"
            note: "Please verify fork output"
          ) { id status assigneeEmail note }
        }`,
      }),
    });
    const assignJson = (await assignRes.json()) as {
      data?: { assignVerification: { id: string; status: string; assigneeEmail: string } };
    };
    assert.equal(assignJson.data?.assignVerification.status, "pending");
    const assignId = assignJson.data!.assignVerification.id;

    const verifyRes = await fetch(`${baseUrl}/api/projects/${projA}/graphql`, {
      method: "POST",
      headers: { "Content-Type": "application/json", Cookie: cookieHeader },
      body: JSON.stringify({
        query: `mutation { updateVerificationStatus(assignmentId: "${assignId}", status: "verified") { id status } }`,
      }),
    });
    const verifyJson = (await verifyRes.json()) as {
      data?: { updateVerificationStatus: { status: string } };
    };
    assert.equal(verifyJson.data?.updateVerificationStatus.status, "verified");
  } finally {
    server.close();
    rmSync(work, { recursive: true, force: true });
  }
});
