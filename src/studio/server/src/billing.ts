/**
 * Zero-dependency Stripe Billing & Plan Enforcement for Vitryc Studio organizations.
 *
 * Uses Node's built-in `fetch` + `node:crypto` (`timingSafeEqual` for webhook HMAC verification)
 * so there are zero extra third-party runtime dependencies or supply-chain CVEs.
 *
 * Environment variables (all optional — local-first mode runs cleanly without Stripe):
 *   - STRIPE_SECRET_KEY        : sk_live_... or sk_test_...
 *   - STRIPE_WEBHOOK_SECRET    : whsec_...
 *   - STRIPE_PRICE_TEAM        : price_... ($299/mo Team Cloud)
 *   - STRIPE_PRICE_ENTERPRISE  : price_... ($1,999/mo Enterprise VPC)
 */
import { createHmac, timingSafeEqual } from "node:crypto";
import { DatabaseSync } from "node:sqlite";
import { Pool } from "pg";

export type PlanId = "free" | "team" | "enterprise";

export interface BillingPlan {
  id: PlanId;
  name: string;
  priceMonthlyUsd: number;
  trialDays: number;
  monthlyRunLimit: number;
  retentionDays: number;
  features: string[];
  stripePriceId: string | null;
}

export interface OrgBillingState {
  organizationId: string;
  planId: PlanId;
  status: string;
  stripeCustomerId: string | null;
  stripeSubscriptionId: string | null;
  stripeConfigured: boolean;
  updatedAt: string;
}

export const DEFAULT_TRIAL_DAYS = 14;

export const PLANS: readonly Omit<BillingPlan, "stripePriceId">[] = [
  {
    id: "free",
    name: "Local & OSS",
    priceMonthlyUsd: 0,
    trialDays: 0,
    monthlyRunLimit: 500,
    retentionDays: 14,
    features: [
      "Unlimited local Docker Postgres 17 + Electric Studio",
      "Python & TypeScript SDKs (type-safe policies & 0-write replay)",
      "Datadog, OpenTelemetry & Langfuse log sinks",
    ],
  },
  {
    id: "team",
    name: "Team Cloud",
    priceMonthlyUsd: 299,
    trialDays: DEFAULT_TRIAL_DAYS,
    monthlyRunLimit: 50_000,
    retentionDays: 90,
    features: [
      "14-day free trial (cancel anytime in 1 click)",
      "Hosted Postgres 17 + Electric live sync on Northflank",
      "Branded vitryc[bot] GitHub App Check Runs + PR drill-down links",
      "Better Auth organizations, RBAC & scoped vitryc_ API keys",
      "50,000 recorded runs & guarded forks / month",
    ],
  },
  {
    id: "enterprise",
    name: "Enterprise VPC",
    priceMonthlyUsd: 1_999,
    trialDays: DEFAULT_TRIAL_DAYS,
    monthlyRunLimit: 1_000_000,
    retentionDays: 365,
    features: [
      "BYOC single-tenant VPC on AWS, GCP, or Azure via Northflank & OpenTofu",
      "Private VPC peering, IP allowlists, automated Postgres 17 PITR backups & SAML/OIDC SSO",
      "Staged release pipelines, pinned GHCR tags & isolated counterfactual replay runners",
    ],
  },
];

export function verifyStripeWebhookSignature(
  rawBody: string,
  sigHeader: string | undefined,
  secret: string,
  toleranceSeconds = 300,
): boolean {
  if (!sigHeader || !secret) return false;
  const parts = sigHeader.split(",").map((p) => p.trim());
  const timestamp = parts.find((p) => p.startsWith("t="))?.slice(2);
  const signatures = parts.filter((p) => p.startsWith("v1=")).map((p) => p.slice(3));
  if (!timestamp || signatures.length === 0) return false;
  const ts = Number(timestamp);
  if (!Number.isFinite(ts) || Math.abs(Math.floor(Date.now() / 1000) - ts) > toleranceSeconds) {
    return false;
  }
  const expected = createHmac("sha256", secret).update(`${timestamp}.${rawBody}`, "utf8").digest("hex");
  const expectedBuf = Buffer.from(expected, "hex");
  return signatures.some((sig) => {
    if (!/^[0-9a-f]+$/i.test(sig) || sig.length !== expected.length) return false;
    const actualBuf = Buffer.from(sig, "hex");
    return actualBuf.length === expectedBuf.length && timingSafeEqual(actualBuf, expectedBuf);
  });
}

export interface StudioBilling {
  readonly stripeConfigured: boolean;
  listPlans(): BillingPlan[];
  getOrgBilling(organizationId: string): Promise<OrgBillingState>;
  setOrgPlan(
    organizationId: string,
    planId: PlanId,
    opts?: { status?: string; stripeCustomerId?: string | null; stripeSubscriptionId?: string | null },
  ): Promise<OrgBillingState>;
  createCheckoutSession(opts: {
    organizationId: string;
    organizationSlug?: string | null;
    email?: string | null;
    planId: PlanId;
    successUrl: string;
    cancelUrl: string;
  }): Promise<{ url: string; sessionId: string }>;
  createBillingPortalSession(opts: {
    organizationId: string;
    returnUrl: string;
  }): Promise<{ url: string }>;
  handleWebhook(rawBody: string, sigHeader: string | undefined): Promise<{ handled: boolean; eventType?: string }>;
  close(): Promise<void>;
}

export interface BillingConfig {
  databaseUrl?: string | null;
  authDbPath?: string;
  stripeSecretKey?: string | null;
  stripeWebhookSecret?: string | null;
  teamPriceId?: string | null;
  enterprisePriceId?: string | null;
  trialDays?: number;
}

const SQLITE_SCHEMA = `
CREATE TABLE IF NOT EXISTS vitryc_billing (
  organization_id TEXT PRIMARY KEY,
  plan_id TEXT NOT NULL DEFAULT 'free',
  status TEXT NOT NULL DEFAULT 'active',
  stripe_customer_id TEXT,
  stripe_subscription_id TEXT,
  updated_at TEXT NOT NULL
);`;

const PG_SCHEMA = `
CREATE TABLE IF NOT EXISTS public.vitryc_billing (
  organization_id TEXT PRIMARY KEY,
  plan_id TEXT NOT NULL DEFAULT 'free',
  status TEXT NOT NULL DEFAULT 'active',
  stripe_customer_id TEXT,
  stripe_subscription_id TEXT,
  updated_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()
);`;

export function createStudioBilling(cfg: BillingConfig = {}): StudioBilling {
  const stripeKey = (cfg.stripeSecretKey ?? process.env.STRIPE_SECRET_KEY ?? "").trim() || null;
  const webhookSecret = (cfg.stripeWebhookSecret ?? process.env.STRIPE_WEBHOOK_SECRET ?? "").trim() || null;
  const teamPrice = (cfg.teamPriceId ?? process.env.STRIPE_PRICE_TEAM ?? "").trim() || null;
  const entPrice = (cfg.enterprisePriceId ?? process.env.STRIPE_PRICE_ENTERPRISE ?? "").trim() || null;
  const rawTrial = cfg.trialDays ?? Number(process.env.STRIPE_TRIAL_DAYS ?? DEFAULT_TRIAL_DAYS);
  const trialDays = Number.isFinite(rawTrial) && rawTrial >= 0 ? Math.floor(rawTrial) : DEFAULT_TRIAL_DAYS;

  let pgPool: Pool | null = null;
  let sqlite: DatabaseSync | null = null;

  if (cfg.databaseUrl) {
    pgPool = new Pool({ connectionString: cfg.databaseUrl });
  } else {
    sqlite = new DatabaseSync(cfg.authDbPath ?? ":memory:");
    sqlite.exec(SQLITE_SCHEMA);
  }

  const ready = (async () => {
    if (pgPool) {
      await pgPool.query(PG_SCHEMA);
    }
  })();

  function priceFor(planId: PlanId): string | null {
    if (planId === "team") return teamPrice;
    if (planId === "enterprise") return entPrice;
    return null;
  }

  function listPlans(): BillingPlan[] {
    return PLANS.map((p) => ({
      ...p,
      trialDays: p.id === "free" ? 0 : trialDays,
      stripePriceId: priceFor(p.id),
    }));
  }

  async function findOrgBySubscription(subscriptionId: string): Promise<{ organizationId: string; planId: PlanId } | null> {
    await ready;
    if (pgPool) {
      const res = await pgPool.query(
        "SELECT organization_id, plan_id FROM public.vitryc_billing WHERE stripe_subscription_id = $1 LIMIT 1",
        [subscriptionId],
      );
      const row = res.rows[0] as Record<string, unknown> | undefined;
      if (row) {
        return {
          organizationId: String(row.organization_id),
          planId: (row.plan_id as PlanId) || "team",
        };
      }
    } else if (sqlite) {
      const row = sqlite
        .prepare("SELECT organization_id, plan_id FROM vitryc_billing WHERE stripe_subscription_id = ? LIMIT 1")
        .get(subscriptionId) as Record<string, unknown> | undefined;
      if (row) {
        return {
          organizationId: String(row.organization_id),
          planId: (row.plan_id as PlanId) || "team",
        };
      }
    }
    return null;
  }

  async function getOrgBilling(organizationId: string): Promise<OrgBillingState> {
    await ready;
    const now = new Date().toISOString();
    if (pgPool) {
      const res = await pgPool.query(
        "SELECT organization_id, plan_id, status, stripe_customer_id, stripe_subscription_id, updated_at FROM public.vitryc_billing WHERE organization_id = $1",
        [organizationId],
      );
      const row = res.rows[0] as Record<string, unknown> | undefined;
      if (row) {
        return {
          organizationId,
          planId: (row.plan_id as PlanId) || "free",
          status: String(row.status ?? "active"),
          stripeCustomerId: (row.stripe_customer_id as string | null) ?? null,
          stripeSubscriptionId: (row.stripe_subscription_id as string | null) ?? null,
          stripeConfigured: Boolean(stripeKey),
          updatedAt:
            row.updated_at instanceof Date ? row.updated_at.toISOString() : String(row.updated_at ?? now),
        };
      }
    } else if (sqlite) {
      const row = sqlite
        .prepare("SELECT * FROM vitryc_billing WHERE organization_id = ?")
        .get(organizationId) as Record<string, unknown> | undefined;
      if (row) {
        return {
          organizationId,
          planId: (row.plan_id as PlanId) || "free",
          status: String(row.status ?? "active"),
          stripeCustomerId: (row.stripe_customer_id as string | null) ?? null,
          stripeSubscriptionId: (row.stripe_subscription_id as string | null) ?? null,
          stripeConfigured: Boolean(stripeKey),
          updatedAt: String(row.updated_at ?? now),
        };
      }
    }
    return {
      organizationId,
      planId: "free",
      status: "active",
      stripeCustomerId: null,
      stripeSubscriptionId: null,
      stripeConfigured: Boolean(stripeKey),
      updatedAt: now,
    };
  }

  async function setOrgPlan(
    organizationId: string,
    planId: PlanId,
    opts?: { status?: string; stripeCustomerId?: string | null; stripeSubscriptionId?: string | null },
  ): Promise<OrgBillingState> {
    await ready;
    const now = new Date().toISOString();
    const status = opts?.status ?? "active";
    if (pgPool) {
      await pgPool.query(
        `INSERT INTO public.vitryc_billing (organization_id, plan_id, status, stripe_customer_id, stripe_subscription_id, updated_at)
         VALUES ($1, $2, $3, $4, $5, $6::timestamptz)
         ON CONFLICT (organization_id) DO UPDATE SET
           plan_id = EXCLUDED.plan_id,
           status = EXCLUDED.status,
           stripe_customer_id = COALESCE(EXCLUDED.stripe_customer_id, public.vitryc_billing.stripe_customer_id),
           stripe_subscription_id = COALESCE(EXCLUDED.stripe_subscription_id, public.vitryc_billing.stripe_subscription_id),
           updated_at = EXCLUDED.updated_at`,
        [organizationId, planId, status, opts?.stripeCustomerId ?? null, opts?.stripeSubscriptionId ?? null, now],
      );
    } else if (sqlite) {
      sqlite
        .prepare(
          `INSERT INTO vitryc_billing (organization_id, plan_id, status, stripe_customer_id, stripe_subscription_id, updated_at)
           VALUES (?, ?, ?, ?, ?, ?)
           ON CONFLICT (organization_id) DO UPDATE SET
             plan_id = excluded.plan_id,
             status = excluded.status,
             stripe_customer_id = COALESCE(excluded.stripe_customer_id, vitryc_billing.stripe_customer_id),
             stripe_subscription_id = COALESCE(excluded.stripe_subscription_id, vitryc_billing.stripe_subscription_id),
             updated_at = excluded.updated_at`,
        )
        .run(organizationId, planId, status, opts?.stripeCustomerId ?? null, opts?.stripeSubscriptionId ?? null, now);
    }
    return getOrgBilling(organizationId);
  }

  async function stripePost(path: string, params: Record<string, string>): Promise<Record<string, unknown>> {
    if (!stripeKey) {
      throw new Error("Stripe billing is not configured yet (set STRIPE_SECRET_KEY and STRIPE_PRICE_TEAM).");
    }
    const body = new URLSearchParams(params);
    const res = await fetch(`https://api.stripe.com/v1${path}`, {
      method: "POST",
      headers: {
        Authorization: `Bearer ${stripeKey}`,
        "Content-Type": "application/x-www-form-urlencoded",
      },
      body: body.toString(),
    });
    const json = (await res.json()) as Record<string, unknown> & { error?: { message?: string } };
    if (!res.ok) {
      throw new Error(json.error?.message || `Stripe API error (${res.status})`);
    }
    return json;
  }

  return {
    stripeConfigured: Boolean(stripeKey),
    listPlans,
    getOrgBilling,
    setOrgPlan,
    async createCheckoutSession({ organizationId, organizationSlug, email, planId, successUrl, cancelUrl }) {
      const priceId = priceFor(planId);
      if (!priceId) {
        throw new Error(`No Stripe price ID configured for plan "${planId}" (set STRIPE_PRICE_${planId.toUpperCase()}).`);
      }
      const params: Record<string, string> = {
        mode: "subscription",
        "line_items[0][price]": priceId,
        "line_items[0][quantity]": "1",
        success_url: successUrl,
        cancel_url: cancelUrl,
        client_reference_id: organizationId,
        allow_promotion_codes: "true",
        payment_method_collection: "always",
        "metadata[organizationId]": organizationId,
        "metadata[planId]": planId,
        "subscription_data[metadata][organizationId]": organizationId,
        "subscription_data[metadata][planId]": planId,
      };
      if (trialDays > 0) {
        params["subscription_data[trial_period_days]"] = String(trialDays);
      }
      if (organizationSlug) {
        params["metadata[organizationSlug]"] = organizationSlug;
        params["subscription_data[metadata][organizationSlug]"] = organizationSlug;
      }
      if (email) params.customer_email = email;
      const session = await stripePost("/checkout/sessions", params);
      return { url: String(session.url ?? ""), sessionId: String(session.id ?? "") };
    },
    async createBillingPortalSession({ organizationId, returnUrl }) {
      const state = await getOrgBilling(organizationId);
      if (!state.stripeCustomerId) {
        throw new Error("No active Stripe customer found for this organization yet.");
      }
      const session = await stripePost("/billing_portal/sessions", {
        customer: state.stripeCustomerId,
        return_url: returnUrl,
      });
      return { url: String(session.url ?? "") };
    },
    async handleWebhook(rawBody, sigHeader) {
      if (!webhookSecret) {
        throw new Error("STRIPE_WEBHOOK_SECRET is not configured.");
      }
      if (!verifyStripeWebhookSignature(rawBody, sigHeader, webhookSecret)) {
        throw new Error("Invalid Stripe webhook signature");
      }
      const event = JSON.parse(rawBody) as {
        type?: string;
        data?: { object?: Record<string, unknown> };
      };
      const obj = event.data?.object ?? {};
      const meta = (obj.metadata && typeof obj.metadata === "object"
        ? obj.metadata
        : {}) as Record<string, unknown>;
      let orgId = String(meta.organizationId ?? obj.client_reference_id ?? "");
      let fallbackPlan: PlanId | null = null;

      if (!orgId && typeof obj.id === "string" && event.type?.startsWith("customer.subscription.")) {
        const found = await findOrgBySubscription(obj.id);
        if (found) {
          orgId = found.organizationId;
          fallbackPlan = found.planId;
        }
      }

      if (event.type === "checkout.session.completed" && orgId) {
        const plan = (meta.planId === "enterprise" ? "enterprise" : "team") as PlanId;
        const status = obj.payment_status === "no_payment_required" ? "trialing" : "active";
        await setOrgPlan(orgId, plan, {
          status,
          stripeCustomerId: typeof obj.customer === "string" ? obj.customer : null,
          stripeSubscriptionId: typeof obj.subscription === "string" ? obj.subscription : null,
        });
        return { handled: true, eventType: event.type };
      }
      if (event.type === "customer.subscription.updated" && orgId) {
        const subStatus = typeof obj.status === "string" ? obj.status : "active";
        const ended = subStatus === "canceled" || subStatus === "unpaid" || subStatus === "incomplete_expired";
        const plan = ended
          ? "free"
          : ((meta.planId === "enterprise" ? "enterprise" : meta.planId === "team" ? "team" : fallbackPlan ?? "team") as PlanId);
        await setOrgPlan(orgId, plan, {
          status: subStatus,
          stripeCustomerId: typeof obj.customer === "string" ? obj.customer : null,
          stripeSubscriptionId: typeof obj.id === "string" ? obj.id : null,
        });
        return { handled: true, eventType: event.type };
      }
      if (event.type === "customer.subscription.deleted" && orgId) {
        await setOrgPlan(orgId, "free", { status: "canceled" });
        return { handled: true, eventType: event.type };
      }
      return { handled: false, eventType: event.type };
    },
    async close() {
      if (sqlite) sqlite.close();
      if (pgPool) await pgPool.end();
    },
  };
}
