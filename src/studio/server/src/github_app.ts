/**
 * Branded Vitryc GitHub App (`vitryc[bot]`) integration for PR Check Runs & plain-English PR comments.
 *
 * Zero third-party dependencies: signs RS256 GitHub App JWTs using `node:crypto`, exchanges
 * an installation access token, creates a native GitHub Check Run (`Vitryc / Policy & Replay`)
 * with a direct Cloud Studio `details_url`, and updates the branded PR comment idempotently.
 *
 * Environment variables (optional until you register the GitHub App):
 *   - GITHUB_APP_ID          : Numeric GitHub App ID
 *   - GITHUB_APP_PRIVATE_KEY : PEM private key (newlines or `\n`-escaped)
 *   - VITRYC_STUDIO_URL      : Public Cloud Studio base URL (e.g. https://studio.vitryc.dev)
 */
import { createHmac, createSign, timingSafeEqual } from "node:crypto";

export interface GitHubAppConfig {
  appId?: string | null;
  privateKey?: string | null;
  webhookSecret?: string | null;
  studioUrl?: string | null;
}

export function verifyGitHubWebhookSignature(
  rawBody: string,
  sigHeader: string | undefined,
  secret: string,
): boolean {
  if (!sigHeader || !secret || !sigHeader.startsWith("sha256=")) return false;
  const providedHex = sigHeader.slice(7).trim();
  const expectedHex = createHmac("sha256", secret).update(rawBody, "utf8").digest("hex");
  if (!/^[0-9a-f]+$/i.test(providedHex) || providedHex.length !== expectedHex.length) {
    return false;
  }
  const actual = Buffer.from(providedHex, "hex");
  const expected = Buffer.from(expectedHex, "hex");
  return actual.length === expected.length && timingSafeEqual(actual, expected);
}

export interface CiRecordReport {
  schema?: string;
  repository: string;
  commit: string;
  pr?: number | null;
  all_passed: boolean;
  policies?: Array<{
    id: string;
    description: string;
    bad_run_cause?: string;
    fix_applied?: string;
    passed: boolean;
    live_writes?: number;
    candidate?: string;
    latency_ms?: number;
    input_tokens?: number;
    output_tokens?: number;
  }>;
}

export interface GitHubAppStatus {
  configured: boolean;
  appId: string | null;
  studioUrl: string;
  installUrl: string;
}

function base64url(input: string | Buffer): string {
  return Buffer.from(input)
    .toString("base64")
    .replace(/=/g, "")
    .replace(/\+/g, "-")
    .replace(/\//g, "_");
}

export function createGitHubAppJwt(appId: string, privateKeyPem: string): string {
  const now = Math.floor(Date.now() / 1000);
  const header = base64url(JSON.stringify({ alg: "RS256", typ: "JWT" }));
  const payload = base64url(JSON.stringify({ iat: now - 60, exp: now + 540, iss: appId }));
  const signer = createSign("RSA-SHA256");
  signer.update(`${header}.${payload}`);
  const sig = base64url(signer.sign(privateKeyPem));
  return `${header}.${payload}.${sig}`;
}

export function renderBrandedCheckSummary(record: CiRecordReport, studioUrl: string): {
  title: string;
  summary: string;
  detailsUrl: string;
} {
  const policies = record.policies ?? [];
  const passedCount = policies.filter((p) => p.passed).length;
  const total = policies.length || 1;
  const liveWrites = policies.reduce((acc, p) => acc + (p.live_writes ?? 0), 0);
  const base = studioUrl.replace(/\/+$/, "");
  const detailsUrl = `${base}/#/default/devtools`;
  const title = record.all_passed
    ? `${passedCount}/${total} policies passed · ${liveWrites} live writes`
    : `${total - passedCount}/${total} policies failed — action required`;

  const rows = policies
    .map((p) => {
      const step = p.candidate ?? "step";
      const link = `${base}/#/default/devtools?q=${encodeURIComponent(step)}`;
      const cause = p.bad_run_cause ?? p.description;
      const fix = p.passed
        ? p.fix_applied
          ? `**Passed:** ${p.fix_applied}`
          : "Caught bad run → **Passed with fix**"
        : "**Blocked — fix needed**";
      return `| \`${p.id}\` | ${cause} | ${fix} | \`${p.live_writes ?? 0}\` | [Inspect \`${step}\` ↗](${link}) |`;
    })
    .join("\n");

  const summary = [
    record.all_passed
      ? `**Vitryc verified this PR** with **${liveWrites} live writes** executed.`
      : `**Vitryc caught a policy violation** before merge (**${liveWrites} live writes**).`,
    "",
    `[Open in Vitryc Cloud Studio ↗](${detailsUrl}) · [Database & Sync ↗](${base}/#/default/database)`,
    "",
    "| Policy | What Caused the Bad Run | Verified Fix | Live Writes | Drill Down |",
    "| :--- | :--- | :--- | :---: | :--- |",
    rows,
  ].join("\n");

  return { title, summary, detailsUrl };
}

export function createGitHubAppClient(cfg: GitHubAppConfig = {}) {
  const appId = (cfg.appId ?? process.env.GITHUB_APP_ID ?? "").trim() || null;
  const rawKey = (cfg.privateKey ?? process.env.GITHUB_APP_PRIVATE_KEY ?? "").trim();
  const privateKey = rawKey ? rawKey.replace(/\\n/g, "\n") : null;
  const webhookSecret = (cfg.webhookSecret ?? process.env.GITHUB_WEBHOOK_SECRET ?? "").trim() || null;
  const studioUrl = (cfg.studioUrl ?? process.env.VITRYC_STUDIO_URL ?? "http://127.0.0.1:8129")
    .trim()
    .replace(/\/+$/, "");

  const configured = Boolean(appId && privateKey);

  function status(): GitHubAppStatus {
    return {
      configured,
      appId,
      studioUrl,
      installUrl: "https://github.com/apps/vitryc/installations/new",
    };
  }

  function handleWebhook(
    rawBody: string,
    sigHeader: string | undefined,
    eventName: string | undefined,
  ): { ok: true; event: string; action: string | null; repository: string | null } {
    if (!webhookSecret) {
      throw new Error("GITHUB_WEBHOOK_SECRET is not configured");
    }
    if (!verifyGitHubWebhookSignature(rawBody, sigHeader, webhookSecret)) {
      throw new Error("Invalid GitHub webhook signature");
    }
    const parsed = JSON.parse(rawBody) as {
      action?: string;
      repository?: { full_name?: string };
    };
    return {
      ok: true,
      event: (eventName ?? "unknown").trim() || "unknown",
      action: typeof parsed.action === "string" ? parsed.action : null,
      repository: typeof parsed.repository?.full_name === "string" ? parsed.repository.full_name : null,
    };
  }

  async function reportCheck(record: CiRecordReport): Promise<{
    delivered: boolean;
    mode: "github-app" | "dry-run";
    checkRunId?: number;
    detailsUrl: string;
    title: string;
  }> {
    const rendered = renderBrandedCheckSummary(record, studioUrl);
    if (!configured || !appId || !privateKey) {
      return {
        delivered: false,
        mode: "dry-run",
        detailsUrl: rendered.detailsUrl,
        title: rendered.title,
      };
    }

    const [owner, repo] = record.repository.split("/");
    if (!owner || !repo) throw new Error(`Invalid repository "${record.repository}"`);

    const jwt = createGitHubAppJwt(appId, privateKey);
    const ghHeaders = (token: string) => ({
      Accept: "application/vnd.github+json",
      Authorization: `Bearer ${token}`,
      "X-GitHub-Api-Version": "2022-11-28",
      "Content-Type": "application/json",
    });

    // 1. Resolve installation ID for this repository
    const instRes = await fetch(`https://api.github.com/repos/${owner}/${repo}/installation`, {
      headers: ghHeaders(jwt),
    });
    if (!instRes.ok) {
      throw new Error(`Vitryc GitHub App is not installed on ${record.repository} (${instRes.status})`);
    }
    const inst = (await instRes.json()) as { id: number };

    // 2. Exchange for short-lived installation token
    const tokRes = await fetch(`https://api.github.com/app/installations/${inst.id}/access_tokens`, {
      method: "POST",
      headers: ghHeaders(jwt),
    });
    if (!tokRes.ok) throw new Error(`Failed to mint GitHub App installation token (${tokRes.status})`);
    const { token } = (await tokRes.json()) as { token: string };

    // 3. Create native Check Run owned by vitryc[bot]
    const checkRes = await fetch(`https://api.github.com/repos/${owner}/${repo}/check-runs`, {
      method: "POST",
      headers: ghHeaders(token),
      body: JSON.stringify({
        name: "Vitryc · Policy & Safe Replay",
        head_sha: record.commit,
        status: "completed",
        conclusion: record.all_passed ? "success" : "failure",
        details_url: rendered.detailsUrl,
        output: {
          title: rendered.title,
          summary: rendered.summary,
        },
      }),
    });
    if (!checkRes.ok) throw new Error(`Failed to create GitHub Check Run (${checkRes.status})`);
    const checkRun = (await checkRes.json()) as { id: number };

    // 4. Upsert branded vitryc[bot] PR comment if PR number present
    if (record.pr) {
      const marker = "<!-- vitryc-app-record:v1 -->";
      const body = `${marker}\n## Vitryc Check — ${record.all_passed ? "Passed" : "Action Required"}\n\n${rendered.summary}\n`;
      const listRes = await fetch(
        `https://api.github.com/repos/${owner}/${repo}/issues/${record.pr}/comments?per_page=100`,
        { headers: ghHeaders(token) },
      );
      const existing = listRes.ok ? ((await listRes.json()) as Array<{ id: number; body?: string }>) : [];
      const match = existing.find((c) => typeof c.body === "string" && c.body.includes(marker));
      const commentUrl = match
        ? `https://api.github.com/repos/${owner}/${repo}/issues/comments/${match.id}`
        : `https://api.github.com/repos/${owner}/${repo}/issues/${record.pr}/comments`;
      await fetch(commentUrl, {
        method: match ? "PATCH" : "POST",
        headers: ghHeaders(token),
        body: JSON.stringify({ body }),
      });
    }

    return {
      delivered: true,
      mode: "github-app",
      checkRunId: checkRun.id,
      detailsUrl: rendered.detailsUrl,
      title: rendered.title,
    };
  }

  return { status, handleWebhook, reportCheck };
}

export type GitHubAppClient = ReturnType<typeof createGitHubAppClient>;
