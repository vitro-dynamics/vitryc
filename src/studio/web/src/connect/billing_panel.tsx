import { useEffect, useState } from "react";
import { Notice } from "../shared/ui";

type BillingPlan = {
  id: string;
  name: string;
  priceMonthlyUsd: number;
  trialDays: number;
  monthlyRunLimit: number;
  retentionDays: number;
  features: string[];
};

type BillingStatus = {
  organizationId: string;
  planId: string;
  status: string;
  stripeConfigured: boolean;
};

type GitHubAppStatus = {
  configured: boolean;
  appId: string | null;
  studioUrl: string;
  installUrl: string;
};

async function billingGql<T>(
  query: string,
  variables?: Record<string, unknown>,
): Promise<T | null> {
  try {
    const res = await fetch("/api/auth/graphql", {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "application/json" },
      credentials: "same-origin",
      cache: "no-store",
      body: JSON.stringify(variables ? { query, variables } : { query }),
    });
    if (!res.ok) return null;
    const json = (await res.json()) as { data?: T; errors?: Array<{ message: string }> };
    if (json.errors?.length) throw new Error(json.errors[0]?.message || "Billing request failed");
    return json.data ?? null;
  } catch (err) {
    if (err instanceof Error && err.message !== "Failed to fetch") throw err;
    return null;
  }
}

async function billingGqlQuery<T>(query: string): Promise<T | null> {
  try {
    const url = `/api/auth/graphql?query=${encodeURIComponent(query)}`;
    const res = await fetch(url, {
      method: "GET",
      headers: { Accept: "application/json" },
      credentials: "same-origin",
      cache: "no-store",
    });
    if (!res.ok) return null;
    const json = (await res.json()) as { data?: T; errors?: Array<{ message: string }> };
    if (json.errors?.length) return null;
    return json.data ?? null;
  } catch {
    return null;
  }
}

async function startCheckout(planId: string, projectId = "default"): Promise<string | null> {
  const origin = window.location.origin;
  const returnUrl = `${origin}/#/${encodeURIComponent(projectId)}/connect`;
  const data = await billingGql<{ createCheckoutSession: { url: string } }>(
    `mutation Upgrade($planId: String!, $successUrl: String!, $cancelUrl: String!) {
      createCheckoutSession(planId: $planId, successUrl: $successUrl, cancelUrl: $cancelUrl) { url }
    }`,
    { planId, successUrl: returnUrl, cancelUrl: returnUrl },
  );
  return data?.createCheckoutSession?.url ?? null;
}

/**
 * Persistent sidebar upgrade callout shown whenever the active workspace is on the Free plan.
 * Offers a 1-click 14-day free trial checkout (or opens Connect -> Plan & Billing if Stripe is not configured yet).
 */
export function SidebarUpgradeCard({
  projectId,
  connectHref,
  onNavigate,
}: {
  projectId: string;
  connectHref: string;
  onNavigate?: () => void;
}) {
  const [status, setStatus] = useState<BillingStatus | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    let live = true;
    void (async () => {
      try {
        const data = await billingGqlQuery<{ billingStatus: BillingStatus }>(
          `{ billingStatus { organizationId planId status stripeConfigured } }`,
        );
        if (live && data?.billingStatus) {
          setStatus(data.billingStatus);
        }
      } catch {
        // Standalone Studio without gateway billing endpoint.
      }
    })();
    return () => {
      live = false;
    };
  }, [projectId]);

  if (!status || status.planId !== "free") return null;

  async function startTrial() {
    if (busy) return;
    if (!status?.stripeConfigured) {
      onNavigate?.();
      window.location.hash = connectHref.replace(/^#/, "");
      return;
    }
    setBusy(true);
    try {
      const url = await startCheckout("team", projectId);
      if (url) {
        window.location.assign(url);
        return;
      }
    } catch {
      onNavigate?.();
      window.location.hash = connectHref.replace(/^#/, "");
    } finally {
      setBusy(false);
    }
  }

  return (
    <aside className="rail-upgrade" aria-label="Upgrade workspace plan">
      <div className="rail-upgrade-head">
        <span className="rail-upgrade-kicker">FREE PLAN</span>
        <span className="rail-upgrade-badge">14 DAYS FREE</span>
      </div>
      <p className="rail-upgrade-title">Upgrade to Team Cloud</p>
      <p className="rail-upgrade-copy">
        Hosted Postgres, <code>vitryc[bot]</code> PR checks &amp; 50k runs/mo. Cancel anytime.
      </p>
      <div className="rail-upgrade-actions">
        <button
          type="button"
          className="button primary small"
          disabled={busy}
          onClick={() => void startTrial()}
        >
          {busy ? "Opening…" : "Start 14-day free trial"}
        </button>
        <a href={connectHref} className="rail-upgrade-link" onClick={() => onNavigate?.()}>
          Plans →
        </a>
      </div>
    </aside>
  );
}

export function BillingPanel() {
  const [plans, setPlans] = useState<BillingPlan[]>([]);
  const [status, setStatus] = useState<BillingStatus | null>(null);
  const [ghApp, setGhApp] = useState<GitHubAppStatus | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    let live = true;
    void (async () => {
      try {
        const data = await billingGql<{
          billingPlans: BillingPlan[];
          billingStatus: BillingStatus;
          githubAppStatus: GitHubAppStatus;
        }>(
          `{
            billingPlans { id name priceMonthlyUsd trialDays monthlyRunLimit retentionDays features }
            billingStatus { organizationId planId status stripeConfigured }
            githubAppStatus { configured appId studioUrl installUrl }
          }`,
        );
        if (!live || !data) return;
        setPlans(data.billingPlans ?? []);
        setStatus(data.billingStatus ?? null);
        setGhApp(data.githubAppStatus ?? null);
      } catch {
        // Standalone Studio without gateway billing endpoint.
      }
    })();
    return () => {
      live = false;
    };
  }, []);

  if (!status) return null;

  async function upgrade(planId: string) {
    if (busy) return;
    setBusy(true);
    setError("");
    try {
      const url = await startCheckout(planId);
      if (url) {
        window.location.assign(url);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not start Stripe checkout");
    } finally {
      setBusy(false);
    }
  }

  async function manageBilling() {
    if (busy) return;
    setBusy(true);
    setError("");
    try {
      const returnUrl = `${window.location.origin}/#/default/connect`;
      const data = await billingGql<{ createBillingPortalUrl: string }>(
        `mutation Portal($returnUrl: String!) { createBillingPortalUrl(returnUrl: $returnUrl) }`,
        { returnUrl },
      );
      if (data?.createBillingPortalUrl) {
        window.location.assign(data.createBillingPortalUrl);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not open Stripe billing portal");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="panel" aria-label="Plan, billing, and GitHub App">
      <header>
        <h2>Plan &amp; GitHub App</h2>
        <span className="mono">
          {status.planId}
          {status.status === "trialing" ? " · 14d trial" : ""}
        </span>
      </header>
      <p className="minor">
        Current workspace plan: <b>{status.planId}</b> ({status.status}).
        {status.planId === "free" && " Paid plans include a 14-day free trial."}
        {!status.stripeConfigured
          ? " Set STRIPE_SECRET_KEY & STRIPE_PRICE_TEAM to activate live Stripe Checkout."
          : " Powered by Stripe."}
      </p>
      {status.planId !== "free" && status.stripeConfigured && (
        <div className="actions">
          <button
            type="button"
            className="button small"
            disabled={busy}
            onClick={() => void manageBilling()}
          >
            Manage billing &amp; invoices
          </button>
        </div>
      )}
      {error && <Notice tone="bad">{error}</Notice>}
      <div className="access-list">
        {plans.map((p) => (
          <div key={p.id} className="inset">
            <div className="between">
              <b>
                {p.name} — ${p.priceMonthlyUsd}/mo
                {p.trialDays > 0 ? ` (${p.trialDays} days free)` : ""}
              </b>
              {p.id === status.planId ? (
                <span className="mono">
                  {status.status === "trialing" ? "trialing" : "current"}
                </span>
              ) : p.id === "enterprise" ? (
                <button
                  type="button"
                  className="button small"
                  disabled
                  title="Enterprise VPC & SOC 2 Type II are currently in progress"
                >
                  Coming soon
                </button>
              ) : p.id !== "free" ? (
                <button
                  type="button"
                  className="button primary small"
                  disabled={busy}
                  onClick={() => void upgrade(p.id)}
                >
                  {p.trialDays > 0 ? `Start ${p.trialDays}-day free trial` : "Upgrade"}
                </button>
              ) : null}
            </div>
            <p className="minor">
              Up to {p.monthlyRunLimit.toLocaleString()} runs/mo · {p.retentionDays}-day retention
            </p>
          </div>
        ))}
        {ghApp && (
          <div className="inset">
            <div className="between">
              <b>Vitryc GitHub App (vitryc[bot])</b>
              <span className="mono">{ghApp.configured ? "connected" : "ready"}</span>
            </div>
            <p className="minor">
              Posts branded Check Runs + 1-click Cloud Studio links on every PR via{" "}
              <code>uses: vitro-dynamics/vitryc@v1</code>.
            </p>
          </div>
        )}
      </div>
    </section>
  );
}
