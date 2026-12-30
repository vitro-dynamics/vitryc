import { KeyRound, Plus, Trash2 } from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";
import { UiBadge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Copy, Notice } from "../shared/ui";

type Org = { id: string; name: string; slug: string; role: string };
type ApiKeyItem = {
  id: string;
  name: string | null;
  prefix: string | null;
  start: string | null;
  enabled: boolean;
  createdAt: string;
  role: string;
};
type ViewerState = {
  authenticated: boolean;
  mode: string;
  localFirst: boolean;
  name: string;
  email: string | null;
  activeOrganizationId: string | null;
  activeOrganizationSlug: string | null;
  organizations: Org[];
};

async function authGql<T>(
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
    const json = (await res.json()) as {
      data?: T;
      errors?: Array<{ message: string }>;
    };
    if (json.errors?.length)
      throw new Error(json.errors[0]?.message || "Auth operation failed");
    return json.data ?? null;
  } catch (err) {
    if (err instanceof Error && err.message !== "Failed to fetch") throw err;
    return null;
  }
}

export function BetterAuthPanel() {
  const [viewer, setViewer] = useState<ViewerState | null>(null);
  const [keys, setKeys] = useState<ApiKeyItem[]>([]);
  const [orgName, setOrgName] = useState("");
  const [keyName, setKeyName] = useState("");
  const [keyRole, setKeyRole] = useState("writer");
  const [issuedSecret, setIssuedSecret] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function refresh() {
    try {
      const data = await authGql<{ viewer: ViewerState; apiKeys: ApiKeyItem[] }>(
        `{ viewer { authenticated mode localFirst name email activeOrganizationId activeOrganizationSlug organizations { id name slug role } } apiKeys { id name prefix start enabled createdAt role } }`,
      );
      if (!data?.viewer) return;
      setViewer(data.viewer);
      setKeys(data.apiKeys ?? []);
    } catch {
      // Gateway auth endpoint unavailable (e.g. standalone SQLite/mocked test mode).
    }
  }

  useEffect(() => {
    void refresh();
  }, []);

  if (!viewer) return null;

  async function createOrg(e: FormEvent) {
    e.preventDefault();
    if (!orgName.trim() || busy) return;
    setBusy(true);
    setError("");
    try {
      await authGql(
        `mutation CreateOrg($name: String!) { createOrganization(name: $name) { id name slug } }`,
        { name: orgName.trim() },
      );
      setOrgName("");
      await refresh();
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Could not create organization",
      );
    } finally {
      setBusy(false);
    }
  }

  async function switchOrg(organizationId: string) {
    if (!organizationId || busy) return;
    setBusy(true);
    setError("");
    try {
      await authGql(
        `mutation SwitchOrg($id: ID!) { setActiveOrganization(organizationId: $id) { id slug } }`,
        { id: organizationId },
      );
      await refresh();
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Could not switch organization",
      );
    } finally {
      setBusy(false);
    }
  }

  async function createKey(e: FormEvent) {
    e.preventDefault();
    if (!keyName.trim() || busy) return;
    setBusy(true);
    setError("");
    try {
      const data = await authGql<{ createApiKey: { key: string } }>(
        `mutation CreateKey($name: String!, $role: String) { createApiKey(name: $name, role: $role) { key record { id } } }`,
        { name: keyName.trim(), role: keyRole },
      );
      if (data?.createApiKey?.key) {
        setIssuedSecret(data.createApiKey.key);
      }
      setKeyName("");
      await refresh();
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Could not generate API key",
      );
    } finally {
      setBusy(false);
    }
  }

  async function revokeKey(keyId: string) {
    if (busy) return;
    setBusy(true);
    setError("");
    try {
      await authGql(`mutation Revoke($id: ID!) { revokeApiKey(keyId: $id) }`, {
        id: keyId,
      });
      await refresh();
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Could not revoke API key",
      );
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="panel" aria-label="Organizations and API keys">
      <header>
        <div>
          <h2>
            <KeyRound size={15} aria-hidden="true" /> Organizations &amp; API
            keys
          </h2>
          <p className="minor">
            Signed in as <b>{viewer.name}</b>
            {viewer.activeOrganizationSlug ? (
              <>
                {" "}
                in <code>{viewer.activeOrganizationSlug}</code>
              </>
            ) : null}
            . Generate scoped <code>vitryc_</code> API keys for CI, SDKs, or MCP
            clients.
          </p>
        </div>
        <UiBadge variant="default">
          {viewer.localFirst ? "local-first" : viewer.mode}
        </UiBadge>
      </header>

      <div className="space-y-5 p-5">
        {error && <Notice tone="bad">{error}</Notice>}
        {issuedSecret && (
          <Notice>
            Copy this API key now — it is shown once:{" "}
            <code>{issuedSecret}</code>{" "}
            <Copy value={issuedSecret} label="API key" />{" "}
            <Button
              type="button"
              variant="outline"
              size="xs"
              onClick={() => setIssuedSecret(null)}
            >
              Hide key
            </Button>
          </Notice>
        )}

        <div className="grid gap-4 border-b border-border pb-5 md:grid-cols-2">
          <label className="space-y-1.5 text-xs font-medium text-foreground">
            <span>Active organization</span>
            <select
              id="ba-org-select"
              value={viewer.activeOrganizationId ?? ""}
              disabled={busy}
              onChange={(e) => void switchOrg(e.target.value)}
              className="h-9 w-full border border-input bg-background px-2.5 text-sm"
            >
              {viewer.organizations.map((o) => (
                <option key={o.id} value={o.id}>
                  {o.name} ({o.slug})
                </option>
              ))}
            </select>
          </label>

          <form
            onSubmit={(e) => void createOrg(e)}
            className="flex items-end gap-2"
          >
            <label className="flex-1 space-y-1.5 text-xs font-medium text-foreground">
              <span>New organization</span>
              <Input
                aria-label="New organization name"
                placeholder="Acme AI"
                value={orgName}
                disabled={busy}
                onChange={(e) => setOrgName(e.target.value)}
              />
            </label>
            <Button
              type="submit"
              variant="outline"
              disabled={busy || !orgName.trim()}
            >
              <Plus size={14} aria-hidden="true" /> Create org
            </Button>
          </form>
        </div>

        <form
          onSubmit={(e) => void createKey(e)}
          className="flex flex-wrap items-end gap-2.5 border-b border-border pb-5"
        >
          <label className="min-w-[200px] flex-1 space-y-1.5 text-xs font-medium text-foreground">
            <span>API key label</span>
            <Input
              aria-label="API key label"
              placeholder="ci-runner"
              value={keyName}
              disabled={busy}
              onChange={(e) => setKeyName(e.target.value)}
            />
          </label>
          <label className="w-32 space-y-1.5 text-xs font-medium text-foreground">
            <span>Role</span>
            <select
              aria-label="API key role"
              value={keyRole}
              disabled={busy}
              onChange={(e) => setKeyRole(e.target.value)}
              className="h-9 w-full border border-input bg-background px-2.5 text-sm"
            >
              <option value="writer">writer</option>
              <option value="reviewer">reviewer</option>
              <option value="viewer">viewer</option>
              <option value="owner">owner</option>
            </select>
          </label>
          <Button
            type="submit"
            variant="default"
            disabled={busy || !keyName.trim()}
          >
            <KeyRound size={14} aria-hidden="true" /> Create key
          </Button>
        </form>

        {keys.length > 0 && (
          <div className="space-y-2">
            <p className="mono-label">ACTIVE API KEYS</p>
            <div className="overflow-x-auto border border-border">
              <table className="w-full border-collapse text-left text-xs">
                <thead>
                  <tr className="border-b border-border bg-muted">
                    <th className="px-3 py-2 font-mono font-semibold">Name</th>
                    <th className="px-3 py-2 font-mono font-semibold">Prefix</th>
                    <th className="px-3 py-2 font-mono font-semibold">Role</th>
                    <th className="px-3 py-2 text-right font-mono font-semibold">
                      Action
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border bg-card">
                  {keys.map((k) => (
                    <tr key={k.id}>
                      <td className="px-3 py-2.5 font-medium text-foreground">
                        {k.name ?? "Unnamed key"}
                      </td>
                      <td className="px-3 py-2.5 font-mono text-muted-foreground">
                        {k.start ?? k.prefix ?? "vitryc_"}…
                      </td>
                      <td className="px-3 py-2.5 font-mono">{k.role}</td>
                      <td className="px-3 py-2.5 text-right">
                        <Button
                          type="button"
                          variant="ghost"
                          size="sm"
                          disabled={busy}
                          onClick={() => void revokeKey(k.id)}
                        >
                          <Trash2 size={13} aria-hidden="true" /> Revoke
                        </Button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </div>
    </section>
  );
}
