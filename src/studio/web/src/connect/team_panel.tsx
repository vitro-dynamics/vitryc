import { Check, Copy, MailPlus, Trash2, UserCheck, Users } from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { UiBadge } from "@/components/ui/badge";
import { Notice } from "../shared/ui";
import { useWorkspace } from "../workspace/context";
import { useRoute, useStudioNavigate } from "../workspace/hooks";

type OrgMember = {
  id: string;
  userId: string;
  name: string;
  email: string;
  role: string;
  createdAt: string;
};

type OrgInvitation = {
  id: string;
  email: string;
  role: string;
  status: string;
  expiresAt: string;
  inviteUrl: string;
};

type OrgTeam = {
  organizationId: string;
  organizationName: string;
  members: OrgMember[];
  invitations: OrgInvitation[];
};

async function teamGql<T>(
  query: string,
  variables?: Record<string, unknown>,
  method: "GET" | "POST" = "POST",
): Promise<T | null> {
  if (method === "GET") {
    const res = await fetch(
      `/api/auth/graphql?query=${encodeURIComponent(query)}`,
      { headers: { Accept: "application/json" }, credentials: "same-origin" },
    );
    if (!res.ok) return null;
    const json = (await res.json()) as { data?: T; errors?: Array<{ message: string }> };
    if (json.errors?.length) throw new Error(json.errors[0]?.message ?? "GraphQL error");
    return json.data ?? null;
  }
  const res = await fetch("/api/auth/graphql", {
    method: "POST",
    headers: { "Content-Type": "application/json", Accept: "application/json" },
    credentials: "same-origin",
    body: JSON.stringify({ query, variables }),
  });
  if (!res.ok) return null;
  const json = (await res.json()) as { data?: T; errors?: Array<{ message: string }> };
  if (json.errors?.length) throw new Error(json.errors[0]?.message ?? "GraphQL error");
  return json.data ?? null;
}

const TEAM_QUERY = `{
  organizationTeam {
    organizationId
    organizationName
    members { id userId name email role createdAt }
    invitations { id email role status expiresAt inviteUrl }
  }
}`;

export function TeamManagementPanel() {
  const { notify } = useWorkspace();
  const route = useRoute();
  const navigate = useStudioNavigate();
  const pendingInviteId = route.search.invite;

  const [team, setTeam] = useState<OrgTeam | null>(null);
  const [inviteEmail, setInviteEmail] = useState("");
  const [inviteRole, setInviteRole] = useState<"member" | "admin" | "owner">("member");
  const [lastInviteUrl, setLastInviteUrl] = useState("");
  const [copiedId, setCopiedId] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function refresh() {
    try {
      const data = await teamGql<{ organizationTeam: OrgTeam | null }>(
        TEAM_QUERY,
        undefined,
        "GET",
      );
      setTeam(data?.organizationTeam ?? null);
    } catch {
      // Standalone non-gateway Studio does not expose Better Auth team management.
    }
  }

  useEffect(() => {
    void refresh();
  }, []);

  if (!team && !pendingInviteId) return null;

  async function copyText(id: string, text: string) {
    try {
      await navigator.clipboard.writeText(text);
      setCopiedId(id);
      window.setTimeout(() => setCopiedId(null), 1800);
    } catch {
      // Ignore clipboard failures
    }
  }

  async function handleInvite(event: FormEvent) {
    event.preventDefault();
    if (!inviteEmail.trim() || busy) return;
    setBusy(true);
    setError("");
    try {
      const data = await teamGql<{ inviteOrganizationMember: OrgInvitation }>(
        `mutation Invite($email: String!, $role: String) {
          inviteOrganizationMember(email: $email, role: $role) {
            id email role status expiresAt inviteUrl
          }
        }`,
        { email: inviteEmail.trim(), role: inviteRole },
      );
      const inv = data?.inviteOrganizationMember;
      if (inv) {
        setLastInviteUrl(inv.inviteUrl);
        setInviteEmail("");
        notify(`Invitation created for ${inv.email}. Share the invite link below.`);
        await refresh();
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not invite teammate.");
    } finally {
      setBusy(false);
    }
  }

  async function handleRoleChange(memberId: string, nextRole: string) {
    if (busy) return;
    setBusy(true);
    setError("");
    try {
      await teamGql(
        `mutation UpdateRole($memberId: ID!, $role: String!) {
          updateOrganizationMemberRole(memberId: $memberId, role: $role)
        }`,
        { memberId, role: nextRole },
      );
      notify("Updated member role.");
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not update role.");
    } finally {
      setBusy(false);
    }
  }

  async function handleRemoveMember(memberId: string, email: string) {
    if (busy) return;
    setBusy(true);
    setError("");
    try {
      await teamGql(
        `mutation RemoveMember($target: String!) {
          removeOrganizationMember(memberIdOrEmail: $target)
        }`,
        { target: memberId },
      );
      notify(`Removed ${email} from workspace.`);
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not remove member.");
    } finally {
      setBusy(false);
    }
  }

  async function handleCancelInvite(invitationId: string) {
    if (busy) return;
    setBusy(true);
    setError("");
    try {
      await teamGql(
        `mutation CancelInvite($id: ID!) {
          cancelOrganizationInvitation(invitationId: $id)
        }`,
        { id: invitationId },
      );
      notify("Invitation revoked.");
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not revoke invitation.");
    } finally {
      setBusy(false);
    }
  }

  async function handleAcceptInvite() {
    if (!pendingInviteId || busy) return;
    setBusy(true);
    setError("");
    try {
      await teamGql(
        `mutation AcceptInvite($id: ID!) {
          acceptOrganizationInvitation(invitationId: $id)
        }`,
        { id: pendingInviteId },
      );
      notify("Joined organization workspace!");
      navigate.patchSearch((prev) => ({ ...prev, invite: undefined }), {
        replace: true,
      });
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not accept invitation.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="panel" aria-label="Organization team management">
      <header>
        <div>
          <h2>
            <Users size={15} aria-hidden="true" /> Organization Team
            {team ? ` · ${team.organizationName}` : ""}
          </h2>
          <p className="minor">
            Invite teammates via Better Auth organizations, manage workspace roles,
            and revoke pending invitations.
          </p>
        </div>
        {team && (
          <UiBadge variant="default">
            {team.members.length} member{team.members.length === 1 ? "" : "s"}
          </UiBadge>
        )}
      </header>

      <div className="space-y-5 p-5">
      {pendingInviteId && (
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3 border border-border border-l-4 border-l-primary bg-background p-4">
          <div>
            <p className="font-mono text-[10px] font-semibold tracking-wider text-primary uppercase">
              PENDING INVITATION
            </p>
            <p className="text-sm font-medium">
              You have been invited to join an organization workspace.
            </p>
          </div>
          <Button
            variant="default"
            size="sm"
            disabled={busy}
            onClick={() => void handleAcceptInvite()}
          >
            <UserCheck size={14} aria-hidden="true" /> Accept invitation
          </Button>
        </div>
      )}

      {error && <Notice tone="bad">{error}</Notice>}

      {team && (
        <div className="space-y-5">
          <form
            onSubmit={(e) => void handleInvite(e)}
            className="flex flex-wrap items-end gap-2.5 border-b border-border pb-5"
          >
            <label className="min-w-[220px] flex-1 space-y-1.5 text-xs font-medium">
              <span>Invite teammate by email</span>
              <Input
                type="email"
                value={inviteEmail}
                onChange={(e) => setInviteEmail(e.target.value)}
                placeholder="teammate@company.com"
              />
            </label>
            <label className="w-32 space-y-1.5 text-xs font-medium">
              <span>Role</span>
              <select
                value={inviteRole}
                onChange={(e) =>
                  setInviteRole(e.target.value as "member" | "admin" | "owner")
                }
                className="h-9 w-full border border-input bg-card px-2.5 text-sm"
              >
                <option value="member">Member</option>
                <option value="admin">Admin</option>
                <option value="owner">Owner</option>
              </select>
            </label>
            <Button type="submit" variant="default" disabled={busy}>
              <MailPlus size={14} aria-hidden="true" /> Create invite
            </Button>
          </form>

          {lastInviteUrl && (
            <div className="flex flex-wrap items-center justify-between gap-2 border border-border bg-background px-3 py-2.5 text-xs">
              <span className="truncate font-mono">{lastInviteUrl}</span>
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() => void copyText("latest", lastInviteUrl)}
              >
                {copiedId === "latest" ? (
                  <>
                    <Check size={12} aria-hidden="true" /> Copied
                  </>
                ) : (
                  <>
                    <Copy size={12} aria-hidden="true" /> Copy invite link
                  </>
                )}
              </Button>
            </div>
          )}

          <div className="space-y-2">
            <p className="mono-label">ACTIVE MEMBERS</p>
            <div className="overflow-x-auto border border-border">
              <table className="w-full border-collapse text-left text-xs">
                <thead>
                  <tr className="border-b border-border bg-muted">
                    <th className="px-3 py-2 font-mono font-semibold">Member</th>
                    <th className="px-3 py-2 font-mono font-semibold">Role</th>
                    <th className="px-3 py-2 text-right font-mono font-semibold">
                      Actions
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border bg-card">
                  {team.members.map((m) => (
                    <tr key={m.id}>
                      <td className="px-3 py-2.5">
                        <p className="font-medium text-foreground">{m.name}</p>
                        <p className="font-mono text-[11px] text-muted-foreground">
                          {m.email}
                        </p>
                      </td>
                      <td className="px-3 py-2.5">
                        <select
                          aria-label={`Role for ${m.email}`}
                          value={m.role}
                          disabled={busy}
                          onChange={(e) =>
                            void handleRoleChange(m.id, e.target.value)
                          }
                          className="h-8 border border-input bg-background px-2 font-mono text-xs"
                        >
                          <option value="owner">owner</option>
                          <option value="admin">admin</option>
                          <option value="member">member</option>
                        </select>
                      </td>
                      <td className="px-3 py-2.5 text-right">
                        <Button
                          type="button"
                          variant="ghost"
                          size="sm"
                          disabled={busy || team.members.length <= 1}
                          onClick={() => void handleRemoveMember(m.id, m.email)}
                        >
                          <Trash2 size={13} aria-hidden="true" /> Remove
                        </Button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          {team.invitations.length > 0 && (
            <div className="space-y-2">
              <p className="mono-label">PENDING INVITATIONS</p>
              <div className="overflow-x-auto border border-border">
                <table className="w-full border-collapse text-left text-xs">
                  <thead>
                    <tr className="border-b border-border bg-muted">
                      <th className="px-3 py-2 font-mono font-semibold">Email</th>
                      <th className="px-3 py-2 font-mono font-semibold">Role</th>
                      <th className="px-3 py-2 text-right font-mono font-semibold">
                        Actions
                      </th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border bg-card">
                    {team.invitations.map((inv) => (
                      <tr key={inv.id}>
                        <td className="px-3 py-2.5 font-mono">{inv.email}</td>
                        <td className="px-3 py-2.5 font-mono">{inv.role}</td>
                        <td className="px-3 py-2.5 text-right">
                          <div className="inline-flex items-center gap-1.5">
                            <Button
                              type="button"
                              variant="outline"
                              size="sm"
                              onClick={() => void copyText(inv.id, inv.inviteUrl)}
                            >
                              {copiedId === inv.id ? "Copied" : "Copy link"}
                            </Button>
                            <Button
                              type="button"
                              variant="ghost"
                              size="sm"
                              disabled={busy}
                              onClick={() => void handleCancelInvite(inv.id)}
                            >
                              Revoke
                            </Button>
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </div>
      )}
      </div>
    </section>
  );
}
