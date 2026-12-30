import { useEffect, useState } from "react";
import { UiBadge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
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
 * Clean shadcn-aligned sidebar upgrade card shown whenever the workspace is on the Free plan.
 * Zero overflow inside the 16rem sidebar rail.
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
    <aside
      aria-label="Upgrade workspace plan"
      className="w-full min-w-0 space-y-2.5 overflow-hidden border border-sidebar-border border-l-3 border-l-primary bg-card p-3"
    >
      <div className="flex flex-wrap items-center justify-between gap-1.5">
        <span className="font-mono text-[10px] font-semibold tracking-wider text-muted-foreground uppercase">
          Free Plan
        </span>
        <span className="bg-primary/15 px-1.5 py-0.5 font-mono text-[10px] font-semibold text-primary uppercase">
          14d free
        </span>
      </div>
      <div className="space-y-1">
        <p className="text-xs font-semibold text-foreground">
          Upgrade to Team Cloud
        </p>
        <p className="text-[11px] leading-relaxed text-muted-foreground">
          Hosted Postgres, <code>vitryc[bot]</code> PR checks &amp; 50k runs/mo.
        </p>
      </div>
      <div className="flex flex-col gap-1.5 pt-0.5">
        <Button
          type="button"
          variant="default"
          size="sm"
          className="w-full justify-center text-xs"
          disabled={busy}
          onClick={() => void startTrial()}
        >
          {busy ? "Opening…" : "Start 14-day trial"}
        </Button>
        <a
          href={connectHref}
          onClick={() => onNavigate?.()}
          className="text-center font-mono text-[11px] font-medium text-primary hover:underline"
        >
          Compare plans →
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
        <div>
          <h2>Plan &amp; GitHub App</h2>
          <p className="minor">
            Current workspace plan: <b>{status.planId}</b> ({status.status}).
            {status.planId === "free" && " Paid plans include a 14-day free trial."}
            {!status.stripeConfigured
              ? " Set STRIPE_SECRET_KEY & STRIPE_PRICE_TEAM to activate live Stripe Checkout."
              : " Powered by Stripe."}
          </p>
        </div>
        <UiBadge variant="default">
          {status.planId}
          {status.status === "trialing" ? " · 14d trial" : ""}
        </UiBadge>
      </header>

      <div className="space-y-4 p-5">
        {status.planId !== "free" && status.stripeConfigured && (
          <div>
            <Button
              type="button"
              variant="outline"
              size="sm"
              disabled={busy}
              onClick={() => void manageBilling()}
            >
              Manage billing &amp; invoices
            </Button>
          </div>
        )}

        {error && <Notice tone="bad">{error}</Notice>}

        <div className="space-y-3">
          {plans.map((p) => (
            <div
              key={p.id}
              className="flex flex-wrap items-center justify-between gap-3 border border-border bg-background p-4"
            >
              <div className="min-w-0 space-y-1">
                <p className="text-sm font-semibold text-foreground">
                  {p.name} —{" "}
                  <span className="font-serif text-base font-black text-primary">
                    ${p.priceMonthlyUsd}/mo
                  </span>
                  {p.trialDays > 0 ? (
                    <span className="ml-1.5 font-mono text-[11px] font-medium text-muted-foreground">
                      ({p.trialDays} days free)
                    </span>
                  ) : null}
                </p>
                <p className="text-xs text-muted-foreground">
                  Up to {p.monthlyRunLimit.toLocaleString()} runs/mo ·{" "}
                  {p.retentionDays}-day retention
                </p>
              </div>
              <div className="shrink-0">
                {p.id === status.planId ? (
                  <UiBadge variant="clear">
                    {status.status === "trialing" ? "Trialing" : "Current"}
                  </UiBadge>
                ) : p.id === "enterprise" ? (
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    disabled
                    title="Enterprise VPC & SOC 2 Type II are currently in progress"
                  >
                    Coming soon
                  </Button>
                ) : p.id !== "free" ? (
                  <Button
                    type="button"
                    variant="default"
                    size="sm"
                    disabled={busy}
                    onClick={() => void upgrade(p.id)}
                  >
                    {p.trialDays > 0
                      ? `Start ${p.trialDays}-day free trial`
                      : "Upgrade"}
                  </Button>
                ) : null}
              </div>
            </div>
          ))}

          {ghApp && (
            <div className="flex flex-wrap items-center justify-between gap-3 border border-border border-l-3 border-l-primary bg-background p-4">
              <div className="min-w-0 space-y-1">
                <p className="text-sm font-semibold text-foreground">
                  Vitryc GitHub App (<code>vitryc[bot]</code>)
                </p>
                <p className="text-xs text-muted-foreground">
                  Posts branded Check Runs + 1-click Cloud Studio links on every
                  PR via <code>uses: vitro-dynamics/vitryc@v1</code>.
                </p>
              </div>
              <UiBadge variant={ghApp.configured ? "clear" : "default"}>
                {ghApp.configured ? "Connected" : "Ready"}
              </UiBadge>
            </div>
          )}
        </div>
      </div>
    </section>
  );
}
