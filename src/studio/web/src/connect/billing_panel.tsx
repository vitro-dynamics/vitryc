import { useEffect, useState } from "react";
import { Notice } from "../shared/ui";

type BillingPlan = {
  id: string;
  name: string;
  priceMonthlyUsd: number;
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
            billingPlans { id name priceMonthlyUsd monthlyRunLimit retentionDays features }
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
      const origin = window.location.origin;
      const data = await billingGql<{ createCheckoutSession: { url: string } }>(
        `mutation Upgrade($planId: String!, $successUrl: String!, $cancelUrl: String!) {
          createCheckoutSession(planId: $planId, successUrl: $successUrl, cancelUrl: $cancelUrl) { url }
        }`,
        { planId, successUrl: `${origin}/#/default/connect`, cancelUrl: `${origin}/#/default/connect` },
      );
      if (data?.createCheckoutSession?.url) {
        window.location.assign(data.createCheckoutSession.url);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not start Stripe checkout");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="panel" aria-label="Plan, billing, and GitHub App">
      <header>
        <h2>Plan &amp; GitHub App</h2>
        <span className="mono">{status.planId}</span>
      </header>
      <p className="minor">
        Current workspace plan: <b>{status.planId}</b> ({status.status}).
        {!status.stripeConfigured
          ? " Set STRIPE_SECRET_KEY & STRIPE_PRICE_TEAM to activate live Stripe Checkout."
          : " Powered by Stripe."}
      </p>
      {error && <Notice tone="bad">{error}</Notice>}
      <div className="access-list">
        {plans.map((p) => (
          <div key={p.id} className="inset">
            <div className="between">
              <b>
                {p.name} — ${p.priceMonthlyUsd}/mo
              </b>
              {p.id === status.planId ? (
                <span className="mono">current</span>
              ) : p.id !== "free" ? (
                <button
                  type="button"
                  className="button primary small"
                  disabled={busy}
                  onClick={() => void upgrade(p.id)}
                >
                  Upgrade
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
