import { useEffect, useState, type FormEvent } from "react";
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
    const json = (await res.json()) as { data?: T; errors?: Array<{ message: string }> };
    if (json.errors?.length) throw new Error(json.errors[0]?.message || "Auth operation failed");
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
      setError(err instanceof Error ? err.message : "Could not create organization");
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
      setError(err instanceof Error ? err.message : "Could not switch organization");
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
      setError(err instanceof Error ? err.message : "Could not generate API key");
    } finally {
      setBusy(false);
    }
  }

  async function revokeKey(keyId: string) {
    if (busy) return;
    setBusy(true);
    setError("");
    try {
      await authGql(`mutation Revoke($id: ID!) { revokeApiKey(keyId: $id) }`, { id: keyId });
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not revoke API key");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="panel" aria-label="Organizations and API keys">
      <header>
        <h2>Organizations &amp; API keys</h2>
        <span className="mono">{viewer.localFirst ? "local-first" : viewer.mode}</span>
      </header>
      <p className="minor">
        Signed in as <b>{viewer.name}</b>
        {viewer.activeOrganizationSlug ? (
          <>
            {" "}
            in <code>{viewer.activeOrganizationSlug}</code>
          </>
        ) : null}
        . Generate scoped <code>vitryc_</code> API keys for CI, SDKs, or MCP clients.
      </p>
      {error && <Notice tone="bad">{error}</Notice>}
      {issuedSecret && (
        <Notice>
          Copy this API key now — it is shown once:{" "}
          <code>{issuedSecret}</code>{" "}
          <Copy value={issuedSecret} label="API key" />{" "}
          <button className="button small" onClick={() => setIssuedSecret(null)}>
            Hide key
          </button>
        </Notice>
      )}
      <div className="access-list">
        <label htmlFor="ba-org-select">Active organization</label>
        <select
          id="ba-org-select"
          value={viewer.activeOrganizationId ?? ""}
          disabled={busy}
          onChange={(e) => void switchOrg(e.target.value)}
        >
          {viewer.organizations.map((o) => (
            <option key={o.id} value={o.id}>
              {o.name} ({o.slug})
            </option>
          ))}
        </select>
        <form onSubmit={(e) => void createOrg(e)} className="between">
          <input
            aria-label="New organization name"
            placeholder="New organization name"
            value={orgName}
            disabled={busy}
            onChange={(e) => setOrgName(e.target.value)}
          />
          <button className="button" disabled={busy || !orgName.trim()}>
            Create org
          </button>
        </form>
        <form onSubmit={(e) => void createKey(e)} className="between">
          <input
            aria-label="API key label"
            placeholder="API key name (e.g. ci-runner)"
            value={keyName}
            disabled={busy}
            onChange={(e) => setKeyName(e.target.value)}
          />
          <select
            aria-label="API key role"
            value={keyRole}
            disabled={busy}
            onChange={(e) => setKeyRole(e.target.value)}
          >
            <option value="writer">writer</option>
            <option value="reviewer">reviewer</option>
            <option value="viewer">viewer</option>
            <option value="owner">owner</option>
          </select>
          <button className="button primary" disabled={busy || !keyName.trim()}>
            Create key
          </button>
        </form>
        {keys.length > 0 && (
          <ul>
            {keys.map((k) => (
              <li key={k.id} className="between">
                <span>
                  <b>{k.name ?? "Unnamed key"}</b>{" "}
                  <code className="mono">{k.start ?? k.prefix ?? "vitryc_"}…</code>{" "}
                  <span className="minor">({k.role})</span>
                </span>
                <button
                  className="button small"
                  disabled={busy}
                  onClick={() => void revokeKey(k.id)}
                >
                  Revoke
                </button>
              </li>
            ))}
          </ul>
        )}
      </div>
    </section>
  );
}
