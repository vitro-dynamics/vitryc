import { KeyRound, Plus, Trash2 } from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";
import { UiBadge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { authGraphql } from "../client/api";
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

const authGql = <T,>(query: string, variables?: Record<string, unknown>) =>
  authGraphql<T>(query, variables, { fallbackError: "Auth operation failed" });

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
    <Card className="gap-0 py-0" aria-label="Organizations and API keys">
      <CardHeader className="flex flex-row flex-wrap items-center justify-between gap-3 border-b border-border px-5 py-4">
        <div className="space-y-1">
          <CardTitle className="flex items-center gap-2">
            <KeyRound size={15} className="text-primary" aria-hidden="true" />
            Organizations &amp; API keys
          </CardTitle>
          <CardDescription>
            Signed in as <b className="text-foreground">{viewer.name}</b>
            {viewer.activeOrganizationSlug ? (
              <>
                {" "}
                in <code>{viewer.activeOrganizationSlug}</code>
              </>
            ) : null}
            . Generate scoped <code>vitryc_</code> API keys for CI, SDKs, or MCP
            clients.
          </CardDescription>
        </div>
        <UiBadge variant="default">
          {viewer.localFirst ? "local-first" : viewer.mode}
        </UiBadge>
      </CardHeader>

      <CardContent className="space-y-5 p-5">
        {error && <Notice tone="bad">{error}</Notice>}
        {issuedSecret && (
          <Notice>
            Copy this API key now — it is shown once:{" "}
            <code>{issuedSecret}</code>{" "}
            <Copy value={issuedSecret} label="API key" />{" "}
            <Button
              type="button"
              variant="outline"
              onClick={() => setIssuedSecret(null)}
            >
              Hide key
            </Button>
          </Notice>
        )}

        <div className="grid gap-4 border-b border-border pb-5 md:grid-cols-2 md:items-end">
          <div className="flex flex-col gap-1.5">
            <Label htmlFor="ba-org-select">Active organization</Label>
            <Select
              value={viewer.activeOrganizationId ?? ""}
              disabled={busy}
              onValueChange={(value) => void switchOrg(value)}
            >
              <SelectTrigger id="ba-org-select" className="w-full">
                <SelectValue placeholder="Choose organization" />
              </SelectTrigger>
              <SelectContent>
                {viewer.organizations.map((o) => (
                  <SelectItem key={o.id} value={o.id}>
                    {o.name} ({o.slug})
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>

          <form
            onSubmit={(e) => void createOrg(e)}
            className="flex items-end gap-2"
          >
            <div className="flex flex-1 flex-col gap-1.5">
              <Label htmlFor="ba-new-org">New organization</Label>
              <Input
                id="ba-new-org"
                aria-label="New organization name"
                placeholder="Acme AI"
                value={orgName}
                disabled={busy}
                onChange={(e) => setOrgName(e.target.value)}
              />
            </div>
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
          <div className="flex min-w-[200px] flex-1 flex-col gap-1.5">
            <Label htmlFor="ba-key-label">API key label</Label>
            <Input
              id="ba-key-label"
              aria-label="API key label"
              placeholder="ci-runner"
              value={keyName}
              disabled={busy}
              onChange={(e) => setKeyName(e.target.value)}
            />
          </div>
          <div className="flex w-36 flex-col gap-1.5">
            <Label htmlFor="ba-key-role">Role</Label>
            <Select
              value={keyRole}
              disabled={busy}
              onValueChange={(value) => setKeyRole(value)}
            >
              <SelectTrigger id="ba-key-role" aria-label="API key role" className="w-full">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="writer">writer</SelectItem>
                <SelectItem value="reviewer">reviewer</SelectItem>
                <SelectItem value="viewer">viewer</SelectItem>
                <SelectItem value="owner">owner</SelectItem>
              </SelectContent>
            </Select>
          </div>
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
            <div className="border border-border">
              <Table>
                <TableHeader>
                  <TableRow className="bg-muted hover:bg-muted">
                    <TableHead className="font-mono text-xs font-semibold">Name</TableHead>
                    <TableHead className="font-mono text-xs font-semibold">Prefix</TableHead>
                    <TableHead className="font-mono text-xs font-semibold">Role</TableHead>
                    <TableHead className="text-right font-mono text-xs font-semibold">
                      Action
                    </TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody className="bg-card">
                  {keys.map((k) => (
                    <TableRow key={k.id}>
                      <TableCell className="text-xs font-medium text-foreground">
                        {k.name ?? "Unnamed key"}
                      </TableCell>
                      <TableCell className="font-mono text-xs text-muted-foreground">
                        {k.start ?? k.prefix ?? "vitryc_"}…
                      </TableCell>
                      <TableCell className="font-mono text-xs">{k.role}</TableCell>
                      <TableCell className="text-right">
                        <Button
                          type="button"
                          variant="ghost"
                          disabled={busy}
                          onClick={() => void revokeKey(k.id)}
                        >
                          <Trash2 size={13} aria-hidden="true" /> Revoke
                        </Button>
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </div>
          </div>
        )}
      </CardContent>
    </Card>
  );
}
