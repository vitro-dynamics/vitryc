import {
  Check,
  Clock,
  Copy,
  Crown,
  Mail,
  MailPlus,
  Minus,
  RefreshCw,
  Search,
  Shield,
  ShieldCheck,
  Trash2,
  User,
  UserCheck,
  UserPlus,
  Users,
} from "lucide-react";
import { useCallback, useEffect, useMemo, useState, type FormEvent } from "react";
import { Avatar, AvatarFallback } from "@/components/ui/avatar";
import { UiBadge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Notice } from "../shared/ui";
import { useWorkspace } from "../workspace/context";
import { useRoute, useStudioNavigate } from "../workspace/hooks";

type OrgRole = "owner" | "admin" | "member";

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
  organizationSlug: string;
  currentUserId: string | null;
  currentUserRole: string;
  canManageTeam: boolean;
  members: OrgMember[];
  invitations: OrgInvitation[];
};

const ROLE_OPTIONS: Array<{
  id: OrgRole;
  label: string;
  summary: string;
  icon: typeof Crown;
}> = [
  {
    id: "owner",
    label: "Owner",
    summary: "Full workspace, billing, SSO, API keys & member control.",
    icon: Crown,
  },
  {
    id: "admin",
    label: "Admin",
    summary: "Invite teammates, issue API keys, configure CI & review runs.",
    icon: Shield,
  },
  {
    id: "member",
    label: "Member",
    summary: "Inspect runs, run 0-write forks & add review notes.",
    icon: User,
  },
];

const PERMISSION_MATRIX: Array<{
  capability: string;
  owner: boolean;
  admin: boolean;
  member: boolean;
  viewer: boolean;
  writer: boolean;
}> = [
  { capability: "Inspect runs, spans & cases", owner: true, admin: true, member: true, viewer: true, writer: false },
  { capability: "Add review notes & dispositions", owner: true, admin: true, member: true, viewer: false, writer: false },
  { capability: "Run 0-write forks & Auto-Localize", owner: true, admin: true, member: true, viewer: false, writer: false },
  { capability: "Ingest SDK captures & CI checks", owner: true, admin: true, member: true, viewer: false, writer: true },
  { capability: "Issue & revoke vitryc_ API keys", owner: true, admin: true, member: false, viewer: false, writer: false },
  { capability: "Configure Database & GitHub App", owner: true, admin: true, member: false, viewer: false, writer: false },
  { capability: "Invite members & assign roles", owner: true, admin: true, member: false, viewer: false, writer: false },
  { capability: "Owner roles, SSO & billing", owner: true, admin: false, member: false, viewer: false, writer: false },
];

async function teamGql<T>(
  query: string,
  variables?: Record<string, unknown>,
): Promise<T | null> {
  const res = await fetch("/api/auth/graphql", {
    method: "POST",
    headers: { "Content-Type": "application/json", Accept: "application/json" },
    credentials: "same-origin",
    cache: "no-store",
    body: JSON.stringify({ query, variables }),
  });
  if (!res.ok) return null;
  const json = (await res.json()) as {
    data?: T;
    errors?: Array<{ message: string }>;
  };
  if (json.errors?.length) {
    throw new Error(json.errors[0]?.message ?? "GraphQL error");
  }
  return json.data ?? null;
}

const TEAM_QUERY = `query Team($org: String) {
  organizationTeam(organization: $org) {
    organizationId
    organizationName
    organizationSlug
    currentUserId
    currentUserRole
    canManageTeam
    members { id userId name email role createdAt }
    invitations { id email role status expiresAt inviteUrl }
  }
}`;

function initialsFor(name: string, email: string): string {
  const raw = (name || email || "VT").trim();
  const parts = raw.split(/[\s@._-]+/).filter(Boolean);
  if (parts.length >= 2) {
    return `${parts[0]![0] ?? ""}${parts[1]![0] ?? ""}`.toUpperCase();
  }
  return raw.slice(0, 2).toUpperCase();
}

function formatExpiry(iso: string): string {
  if (!iso) return "Pending";
  const ms = Date.parse(iso) - Date.now();
  if (Number.isNaN(ms)) return "Pending";
  if (ms <= 0) return "Expired";
  const hours = Math.round(ms / 3_600_000);
  return hours < 24 ? `${Math.max(1, hours)}h left` : `${Math.round(hours / 24)}d left`;
}

function buildInviteMailto(inv: OrgInvitation, orgName: string): string {
  const subject = encodeURIComponent(`Join ${orgName} on Vitryc Studio`);
  const body = encodeURIComponent(
    `You're invited to join ${orgName} on Vitryc Studio (${inv.role}):\n\n${inv.inviteUrl}\n`,
  );
  return `mailto:${encodeURIComponent(inv.email)}?subject=${subject}&body=${body}`;
}

function PermissionsDialog({
  open,
  onOpenChange,
  activeRole,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  activeRole: string;
}) {
  const normalized = activeRole.toLowerCase();
  const cols: Array<{ key: "owner" | "admin" | "member" | "viewer" | "writer"; label: string }> = [
    { key: "owner", label: "Owner" },
    { key: "admin", label: "Admin" },
    { key: "member", label: "Member" },
    { key: "viewer", label: "Viewer" },
    { key: "writer", label: "Writer" },
  ];

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-2xl border-border bg-card">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            <ShieldCheck size={16} className="text-primary" aria-hidden="true" />
            Roles &amp; Permissions
          </DialogTitle>
          <DialogDescription>
            Org roles govern teammates. Viewer &amp; Writer apply to scoped{" "}
            <code>vitryc_</code> API keys.
          </DialogDescription>
        </DialogHeader>

        <div className="overflow-x-auto border border-border">
          <table className="w-full border-collapse text-left text-xs">
            <thead>
              <tr className="border-b border-border bg-muted">
                <th className="px-3 py-2 font-mono font-semibold">Capability</th>
                {cols.map((col) => {
                  const isMine =
                    normalized === col.key ||
                    (normalized === "reviewer" && col.key === "member");
                  return (
                    <th
                      key={col.key}
                      className={`px-2.5 py-2 text-center font-mono font-semibold ${
                        isMine
                          ? "border-t-2 border-t-primary bg-primary/10 text-primary"
                          : "text-foreground"
                      }`}
                    >
                      {col.label}
                    </th>
                  );
                })}
              </tr>
            </thead>
            <tbody className="divide-y divide-border bg-card">
              {PERMISSION_MATRIX.map((row) => (
                <tr key={row.capability}>
                  <td className="px-3 py-2 font-medium text-foreground">
                    {row.capability}
                  </td>
                  {cols.map((col) => {
                    const isMine =
                      normalized === col.key ||
                      (normalized === "reviewer" && col.key === "member");
                    return (
                      <td
                        key={col.key}
                        className={`px-2.5 py-2 text-center ${
                          isMine ? "bg-primary/5" : ""
                        }`}
                      >
                        {row[col.key] ? (
                          <Check size={14} className="mx-auto text-primary" aria-label="Allowed" />
                        ) : (
                          <Minus size={13} className="mx-auto text-muted-foreground/40" aria-label="Not allowed" />
                        )}
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </DialogContent>
    </Dialog>
  );
}

export function TeamManagementPanel({
  onAvailability,
}: {
  onAvailability?: (available: boolean) => void;
}) {
  const { project, notify } = useWorkspace();
  const route = useRoute();
  const navigate = useStudioNavigate();
  const pendingInviteId = route.search.invite;

  const [team, setTeam] = useState<OrgTeam | null>(null);
  const [search, setSearch] = useState("");
  const [roleFilter, setRoleFilter] = useState<"all" | OrgRole>("all");

  const [inviteOpen, setInviteOpen] = useState(false);
  const [permsOpen, setPermsOpen] = useState(false);
  const [inviteEmail, setInviteEmail] = useState("");
  const [inviteRole, setInviteRole] = useState<OrgRole>("member");
  const [createdInvite, setCreatedInvite] = useState<OrgInvitation | null>(null);
  const [removeTarget, setRemoveTarget] = useState<OrgMember | null>(null);

  const [copiedId, setCopiedId] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const refresh = useCallback(async () => {
    try {
      const data = await teamGql<{ organizationTeam: OrgTeam | null }>(TEAM_QUERY, {
        org: project.id === "default" ? null : project.id,
      });
      const resolved = data?.organizationTeam ?? null;
      setTeam(resolved);
      onAvailability?.(resolved !== null);
    } catch {
      onAvailability?.(false);
    }
  }, [project.id, onAvailability]);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  const ownerCount = useMemo(
    () => (team?.members ?? []).filter((m) => m.role === "owner").length,
    [team],
  );

  const filteredMembers = useMemo(() => {
    const q = search.trim().toLowerCase();
    return (team?.members ?? []).filter((m) => {
      if (roleFilter !== "all" && m.role !== roleFilter) return false;
      if (!q) return true;
      return (
        m.name.toLowerCase().includes(q) ||
        m.email.toLowerCase().includes(q) ||
        m.role.toLowerCase().includes(q)
      );
    });
  }, [team, search, roleFilter]);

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
    if (!inviteEmail.trim() || busy || !team) return;
    setBusy(true);
    setError("");
    try {
      const data = await teamGql<{ inviteOrganizationMember: OrgInvitation }>(
        `mutation Invite($email: String!, $role: String, $org: String) {
          inviteOrganizationMember(email: $email, role: $role, organization: $org) {
            id email role status expiresAt inviteUrl
          }
        }`,
        { email: inviteEmail.trim(), role: inviteRole, org: team.organizationId },
      );
      const inv = data?.inviteOrganizationMember;
      if (inv) {
        setCreatedInvite(inv);
        setInviteEmail("");
        notify(`Invite created for ${inv.email}.`);
        await refresh();
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not invite teammate.");
    } finally {
      setBusy(false);
    }
  }

  async function handleRoleChange(memberId: string, nextRole: string) {
    if (busy || !team) return;
    setBusy(true);
    setError("");
    try {
      await teamGql(
        `mutation UpdateRole($memberId: ID!, $role: String!, $org: String) {
          updateOrganizationMemberRole(memberId: $memberId, role: $role, organization: $org)
        }`,
        { memberId, role: nextRole, org: team.organizationId },
      );
      notify(`Role updated to ${nextRole}.`);
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not update role.");
    } finally {
      setBusy(false);
    }
  }

  async function confirmRemoveMember() {
    if (!removeTarget || busy || !team) return;
    const target = removeTarget;
    setBusy(true);
    setError("");
    try {
      await teamGql(
        `mutation RemoveMember($target: String!, $org: String) {
          removeOrganizationMember(memberIdOrEmail: $target, organization: $org)
        }`,
        { target: target.id, org: team.organizationId },
      );
      setRemoveTarget(null);
      notify(`Removed ${target.email}.`);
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
      notify("Invite revoked.");
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not revoke invite.");
    } finally {
      setBusy(false);
    }
  }

  async function handleResendInvite(invitationId: string) {
    if (busy || !team) return;
    setBusy(true);
    setError("");
    try {
      const data = await teamGql<{ resendOrganizationInvitation: OrgInvitation }>(
        `mutation Resend($id: ID!, $org: String) {
          resendOrganizationInvitation(invitationId: $id, organization: $org) {
            id email role status expiresAt inviteUrl
          }
        }`,
        { id: invitationId, org: team.organizationId },
      );
      const fresh = data?.resendOrganizationInvitation;
      if (fresh) {
        await copyText(fresh.id, fresh.inviteUrl);
        notify(`Refreshed & copied invite link for ${fresh.email}.`);
      }
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not resend invite.");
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
      notify("Joined workspace.");
      navigate.patchSearch((prev) => ({ ...prev, invite: undefined }), { replace: true });
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not accept invite.");
    } finally {
      setBusy(false);
    }
  }

  const isOwner = team?.currentUserRole === "owner";
  const canManage = Boolean(team?.canManageTeam);

  return (
    <>
      <section className="panel" aria-label="Organization team management">
        <header>
          <div>
            <h2>
              <Users size={15} aria-hidden="true" /> Organization Team
              {team ? ` · ${team.organizationName}` : ""}
            </h2>
            <p className="minor">
              {team
                ? `${team.members.length} member${team.members.length === 1 ? "" : "s"} · ${team.invitations.length} pending · Your role: ${team.currentUserRole}`
                : "Manage teammates and workspace roles."}
            </p>
          </div>
          {team && (
            <div className="flex flex-wrap items-center gap-2">
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() => setPermsOpen(true)}
              >
                <ShieldCheck size={14} aria-hidden="true" /> Permissions
              </Button>
              {canManage && (
                <Button
                  type="button"
                  variant="default"
                  size="sm"
                  onClick={() => {
                    setCreatedInvite(null);
                    setError("");
                    setInviteRole("member");
                    setInviteOpen(true);
                  }}
                >
                  <UserPlus size={14} aria-hidden="true" /> Invite member
                </Button>
              )}
            </div>
          )}
        </header>

        <div className="space-y-4 p-5">
          {pendingInviteId && (
            <div className="flex flex-wrap items-center justify-between gap-3 border border-border border-l-4 border-l-primary bg-background px-4 py-3">
              <p className="text-sm font-medium text-foreground">
                You have a pending invitation to join this workspace.
              </p>
              <Button
                variant="default"
                size="sm"
                disabled={busy}
                onClick={() => void handleAcceptInvite()}
              >
                <UserCheck size={14} aria-hidden="true" /> Accept
              </Button>
            </div>
          )}

          {error && <Notice tone="bad">{error}</Notice>}

          {team && (
            <>
              {/* Compact toolbar: search + inline role filter pills */}
              <div className="flex flex-wrap items-center justify-between gap-2.5">
                <div className="relative min-w-[200px] flex-1 max-w-xs">
                  <Search
                    size={13}
                    aria-hidden="true"
                    className="pointer-events-none absolute top-1/2 left-2.5 -translate-y-1/2 text-muted-foreground"
                  />
                  <Input
                    type="search"
                    value={search}
                    onChange={(e) => setSearch(e.target.value)}
                    placeholder="Filter members…"
                    aria-label="Filter team members"
                    className="h-9 pl-8 text-xs"
                  />
                </div>
                <div className="inline-flex h-9 items-stretch border border-border bg-background p-0.5 font-mono text-[11px]">
                  {(["all", "owner", "admin", "member"] as const).map((key) => {
                    const active = roleFilter === key;
                    return (
                      <button
                        key={key}
                        type="button"
                        onClick={() => setRoleFilter(key)}
                        className={`inline-flex items-center px-3 capitalize transition-colors ${
                          active
                            ? "bg-primary font-semibold text-primary-foreground"
                            : "text-muted-foreground hover:text-foreground"
                        }`}
                      >
                        {key}
                      </button>
                    );
                  })}
                </div>
              </div>

              {/* Clean Members Table */}
              <div className="overflow-x-auto border border-border">
                <table className="w-full border-collapse text-left text-xs">
                  <thead>
                    <tr className="border-b border-border bg-muted">
                      <th className="px-3.5 py-2 font-mono font-semibold">Member</th>
                      <th className="px-3.5 py-2 font-mono font-semibold">Role</th>
                      <th className="px-3.5 py-2 text-right font-mono font-semibold">
                        Action
                      </th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border bg-card">
                    {filteredMembers.length === 0 ? (
                      <tr>
                        <td
                          colSpan={3}
                          className="px-4 py-6 text-center font-mono text-xs text-muted-foreground"
                        >
                          No matching members.
                        </td>
                      </tr>
                    ) : (
                      filteredMembers.map((m) => {
                        const isSelf = Boolean(
                          team.currentUserId && m.userId === team.currentUserId,
                        );
                        const isSoleOwner = m.role === "owner" && ownerCount <= 1;
                        const canEditRole =
                          canManage &&
                          !isSoleOwner &&
                          (isOwner || m.role !== "owner");
                        const canRemove =
                          canManage &&
                          !isSoleOwner &&
                          team.members.length > 1 &&
                          (isOwner || m.role !== "owner");
                        return (
                          <tr key={m.id}>
                            <td className="px-3.5 py-2.5">
                              <div className="flex items-center gap-2.5">
                                <Avatar className="size-7 rounded-none border border-border">
                                  <AvatarFallback
                                    className={`rounded-none font-mono text-[10px] font-bold ${
                                      m.role === "owner"
                                        ? "bg-primary text-primary-foreground"
                                        : "bg-muted text-foreground"
                                    }`}
                                  >
                                    {initialsFor(m.name, m.email)}
                                  </AvatarFallback>
                                </Avatar>
                                <div className="min-w-0">
                                  <div className="flex items-center gap-1.5">
                                    <span className="truncate font-medium text-foreground">
                                      {m.name}
                                    </span>
                                    {isSelf && (
                                      <span className="bg-primary/15 px-1 py-0.5 font-mono text-[9px] font-semibold text-primary uppercase">
                                        You
                                      </span>
                                    )}
                                  </div>
                                  <p className="truncate font-mono text-[11px] text-muted-foreground">
                                    {m.email}
                                  </p>
                                </div>
                              </div>
                            </td>
                            <td className="px-3.5 py-2.5">
                              <select
                                aria-label={`Role for ${m.email}`}
                                value={m.role}
                                disabled={busy || !canEditRole}
                                title={
                                  isSoleOwner
                                    ? "Promote another Owner before changing this role"
                                    : !canManage
                                      ? "Only Owners and Admins can change roles"
                                      : `Role for ${m.name}`
                                }
                                onChange={(e) =>
                                  void handleRoleChange(m.id, e.target.value)
                                }
                                className="h-9 border border-input bg-background px-2 font-mono text-xs disabled:opacity-60"
                              >
                                <option value="owner" disabled={!isOwner}>
                                  owner
                                </option>
                                <option value="admin">admin</option>
                                <option value="member">member</option>
                              </select>
                            </td>
                            <td className="px-3.5 py-2.5 text-right">
                              <Button
                                type="button"
                                variant="ghost"
                                size="xs"
                                disabled={busy || !canRemove}
                                title={
                                  isSoleOwner
                                    ? "Cannot remove the last Owner"
                                    : `Remove ${m.email}`
                                }
                                onClick={() => setRemoveTarget(m)}
                              >
                                <Trash2 size={12} aria-hidden="true" /> Remove
                              </Button>
                            </td>
                          </tr>
                        );
                      })
                    )}
                  </tbody>
                </table>
              </div>

              {/* Pending Invitations (rendered only when present) */}
              {team.invitations.length > 0 && (
                <div className="space-y-2 pt-1">
                  <p className="mono-label">
                    PENDING INVITES ({team.invitations.length})
                  </p>
                  <div className="overflow-x-auto border border-border">
                    <table className="w-full border-collapse text-left text-xs">
                      <tbody className="divide-y divide-border bg-card">
                        {team.invitations.map((inv) => (
                          <tr key={inv.id}>
                            <td className="px-3.5 py-2.5 font-mono text-foreground">
                              {inv.email}
                            </td>
                            <td className="px-3.5 py-2.5">
                              <UiBadge variant="default">{inv.role}</UiBadge>
                            </td>
                            <td className="hidden px-3.5 py-2.5 font-mono text-[11px] text-muted-foreground sm:table-cell">
                              <span className="inline-flex items-center gap-1">
                                <Clock size={11} aria-hidden="true" />
                                {formatExpiry(inv.expiresAt)}
                              </span>
                            </td>
                            <td className="px-3.5 py-2.5 text-right">
                              <div className="inline-flex items-center gap-1">
                                <Button
                                  type="button"
                                  variant="outline"
                                  size="xs"
                                  onClick={() => void copyText(inv.id, inv.inviteUrl)}
                                >
                                  {copiedId === inv.id ? (
                                    <Check size={11} aria-hidden="true" />
                                  ) : (
                                    <Copy size={11} aria-hidden="true" />
                                  )}
                                  {copiedId === inv.id ? "Copied" : "Copy"}
                                </Button>
                                <Button asChild variant="outline" size="xs">
                                  <a href={buildInviteMailto(inv, team.organizationName)}>
                                    <Mail size={11} aria-hidden="true" /> Email
                                  </a>
                                </Button>
                                {canManage && (
                                  <>
                                    <Button
                                      type="button"
                                      variant="ghost"
                                      size="xs"
                                      disabled={busy}
                                      onClick={() => void handleResendInvite(inv.id)}
                                      title="Refresh invite link"
                                    >
                                      <RefreshCw size={11} aria-hidden="true" />
                                    </Button>
                                    <Button
                                      type="button"
                                      variant="ghost"
                                      size="xs"
                                      disabled={busy}
                                      onClick={() => void handleCancelInvite(inv.id)}
                                    >
                                      Revoke
                                    </Button>
                                  </>
                                )}
                              </div>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              )}
            </>
          )}
        </div>
      </section>

      {/* Permissions Matrix Modal */}
      <PermissionsDialog
        open={permsOpen}
        onOpenChange={setPermsOpen}
        activeRole={team?.currentUserRole ?? project.role}
      />

      {/* Concise Invite Modal */}
      <Dialog
        open={inviteOpen}
        onOpenChange={(open) => {
          setInviteOpen(open);
          if (!open) {
            setCreatedInvite(null);
            setError("");
          }
        }}
      >
        <DialogContent className="max-w-md border-border bg-card">
          <DialogHeader>
            <DialogTitle className="flex items-center gap-2">
              <MailPlus size={15} className="text-primary" aria-hidden="true" />
              Invite to {team?.organizationName ?? "workspace"}
            </DialogTitle>
            <DialogDescription>
              Pick a role and generate a direct invite link.
            </DialogDescription>
          </DialogHeader>

          {createdInvite ? (
            <div className="space-y-4">
              <div className="border border-border border-l-4 border-l-primary bg-background p-3.5">
                <p className="font-mono text-[10px] font-semibold text-primary uppercase">
                  INVITATION READY · {createdInvite.role}
                </p>
                <p className="mt-1 text-xs text-foreground">
                  Send to <code>{createdInvite.email}</code>
                </p>
                <div className="mt-2.5 flex items-center gap-2 border border-border bg-card px-2.5 py-1.5 font-mono text-[11px]">
                  <span className="min-w-0 flex-1 truncate">
                    {createdInvite.inviteUrl}
                  </span>
                  <Button
                    type="button"
                    variant="outline"
                    size="xs"
                    onClick={() =>
                      void copyText("modal-invite", createdInvite.inviteUrl)
                    }
                  >
                    {copiedId === "modal-invite" ? "Copied" : "Copy"}
                  </Button>
                </div>
              </div>
              <DialogFooter className="gap-2 sm:justify-between">
                <Button asChild variant="outline" size="sm">
                  <a
                    href={buildInviteMailto(
                      createdInvite,
                      team?.organizationName ?? "Vitryc",
                    )}
                  >
                    <Mail size={13} aria-hidden="true" /> Email
                  </a>
                </Button>
                <div className="flex gap-2">
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    onClick={() => setCreatedInvite(null)}
                  >
                    Add another
                  </Button>
                  <Button
                    type="button"
                    variant="default"
                    size="sm"
                    onClick={() => setInviteOpen(false)}
                  >
                    Done
                  </Button>
                </div>
              </DialogFooter>
            </div>
          ) : (
            <form onSubmit={(e) => void handleInvite(e)} className="space-y-4">
              {error && <Notice tone="bad">{error}</Notice>}
              <label className="block space-y-1.5 text-xs font-medium text-foreground">
                <span>Email</span>
                <Input
                  id="invite-email"
                  type="email"
                  required
                  autoFocus
                  value={inviteEmail}
                  onChange={(e) => setInviteEmail(e.target.value)}
                  placeholder="teammate@company.com"
                />
              </label>

              <fieldset className="space-y-1.5">
                <legend className="text-xs font-medium text-foreground">
                  Role
                </legend>
                <div className="grid gap-1.5">
                  {ROLE_OPTIONS.map((opt) => {
                    const selected = inviteRole === opt.id;
                    const disabled = opt.id === "owner" && !isOwner;
                    const IconComp = opt.icon;
                    return (
                      <button
                        key={opt.id}
                        id={`invite-role-${opt.id}`}
                        type="button"
                        disabled={disabled}
                        onClick={() => setInviteRole(opt.id)}
                        className={`flex w-full items-center gap-2.5 border px-3 py-2.5 text-left transition-colors disabled:cursor-not-allowed disabled:opacity-50 ${
                          selected
                            ? "border-primary border-l-4 border-l-primary bg-primary/5"
                            : "border-border bg-background hover:border-foreground"
                        }`}
                      >
                        <IconComp
                          size={14}
                          aria-hidden="true"
                          className={selected ? "shrink-0 text-primary" : "shrink-0 text-muted-foreground"}
                        />
                        <div className="min-w-0 flex-1">
                          <p className="text-xs font-semibold text-foreground">
                            {opt.label}
                          </p>
                          <p className="truncate text-[11px] text-muted-foreground">
                            {disabled ? "Owner only" : opt.summary}
                          </p>
                        </div>
                      </button>
                    );
                  })}
                </div>
              </fieldset>

              <DialogFooter>
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  onClick={() => setInviteOpen(false)}
                >
                  Cancel
                </Button>
                <Button
                  id="invite-submit"
                  type="submit"
                  variant="default"
                  size="sm"
                  disabled={busy || !inviteEmail.trim()}
                >
                  {busy ? "Creating…" : "Create invite"}
                </Button>
              </DialogFooter>
            </form>
          )}
        </DialogContent>
      </Dialog>

      {/* Remove Member Confirmation Dialog */}
      <Dialog
        open={Boolean(removeTarget)}
        onOpenChange={(open) => {
          if (!open) setRemoveTarget(null);
        }}
      >
        <DialogContent className="max-w-sm border-border bg-card">
          <DialogHeader>
            <DialogTitle>Remove {removeTarget?.name}?</DialogTitle>
            <DialogDescription>
              <code>{removeTarget?.email}</code> will immediately lose access to{" "}
              <b>{team?.organizationName}</b>.
            </DialogDescription>
          </DialogHeader>
          <DialogFooter>
            <Button
              type="button"
              variant="outline"
              size="sm"
              disabled={busy}
              onClick={() => setRemoveTarget(null)}
            >
              Cancel
            </Button>
            <Button
              type="button"
              variant="destructive"
              size="sm"
              disabled={busy}
              onClick={() => void confirmRemoveMember()}
            >
              {busy ? "Removing…" : "Remove"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  );
}
