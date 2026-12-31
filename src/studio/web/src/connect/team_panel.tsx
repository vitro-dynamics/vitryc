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

const ROLE_CARDS: Array<{
  id: OrgRole;
  label: string;
  tagline: string;
  icon: typeof Crown;
  bullets: string[];
}> = [
  {
    id: "owner",
    label: "Owner",
    tagline: "Full workspace, security & billing authority",
    icon: Crown,
    bullets: [
      "Invite & remove any member, promote/demote Owners",
      "Manage SSO, billing plans & scoped vitryc_ API keys",
      "Full access to cases, forks, Database & GitHub App",
    ],
  },
  {
    id: "admin",
    label: "Admin",
    tagline: "Day-to-day team & CI operations",
    icon: Shield,
    bullets: [
      "Invite & manage Admins and Members, revoke invites",
      "Issue scoped API keys & configure GitHub App CI",
      "Review cases, run 0-write forks & Auto-Localize",
    ],
  },
  {
    id: "member",
    label: "Member",
    tagline: "Engineering review & debugging collaborator",
    icon: User,
    bullets: [
      "Inspect recorded runs, two-clock cases & diffs",
      "Run 0-write replays, Auto-Localize & add review notes",
      "Cannot invite users, alter roles or manage billing",
    ],
  },
];

const PERMISSION_MATRIX: Array<{
  capability: string;
  detail: string;
  owner: boolean;
  admin: boolean;
  member: boolean;
  viewer: boolean;
  writer: boolean;
}> = [
  {
    capability: "Inspect runs, spans & cases",
    detail: "Read recorded traces, two-clock findings & activity logs",
    owner: true,
    admin: true,
    member: true,
    viewer: true,
    writer: false,
  },
  {
    capability: "Review cases & add dispositions",
    detail: "Save signed review notes, escalate or resolve violations",
    owner: true,
    admin: true,
    member: true,
    viewer: false,
    writer: false,
  },
  {
    capability: "Run 0-write forks & Auto-Localize",
    detail: "Replay traces from any span with fail-closed write lock",
    owner: true,
    admin: true,
    member: true,
    viewer: false,
    writer: false,
  },
  {
    capability: "Ingest captures & CI verdicts",
    detail: "Submit SDK runs & GitHub Actions verification checks",
    owner: true,
    admin: true,
    member: true,
    viewer: false,
    writer: true,
  },
  {
    capability: "Issue & revoke scoped API keys",
    detail: "Mint role-scoped vitryc_ keys for CI, SDKs & MCP",
    owner: true,
    admin: true,
    member: false,
    viewer: false,
    writer: false,
  },
  {
    capability: "Configure Database & GitHub App",
    detail: "Connect Postgres 17 DSNs, Electric Sync & vitryc[bot]",
    owner: true,
    admin: true,
    member: false,
    viewer: false,
    writer: false,
  },
  {
    capability: "Invite teammates & manage roles",
    detail: "Send invites, resend/revoke links & assign Admin/Member",
    owner: true,
    admin: true,
    member: false,
    viewer: false,
    writer: false,
  },
  {
    capability: "Owner promotion, SSO & billing",
    detail: "Assign/remove Owners, configure Entra/OAuth SSO & plans",
    owner: true,
    admin: false,
    member: false,
    viewer: false,
    writer: false,
  },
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
  if (hours < 24) return `Expires in ${Math.max(1, hours)}h`;
  return `Expires in ${Math.round(hours / 24)}d`;
}

function formatJoined(iso: string): string {
  if (!iso) return "";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "";
  return d.toLocaleDateString(undefined, {
    month: "short",
    day: "numeric",
    year: "numeric",
  });
}

function buildInviteMailto(inv: OrgInvitation, orgName: string): string {
  const subject = encodeURIComponent(`You're invited to ${orgName} on Vitryc Studio`);
  const body = encodeURIComponent(
    `Hi,\n\nYou've been invited to join ${orgName} on Vitryc Studio as ${inv.role}.\n\nAccept your invitation here:\n${inv.inviteUrl}\n`,
  );
  return `mailto:${encodeURIComponent(inv.email)}?subject=${subject}&body=${body}`;
}

export function RolePermissionsMatrix({ activeRole }: { activeRole?: string }) {
  const normalized = (activeRole || "owner").toLowerCase();
  const cols: Array<{ key: "owner" | "admin" | "member" | "viewer" | "writer"; label: string; scope: string }> = [
    { key: "owner", label: "Owner", scope: "Org" },
    { key: "admin", label: "Admin", scope: "Org" },
    { key: "member", label: "Member", scope: "Org / Reviewer" },
    { key: "viewer", label: "Viewer", scope: "API Key" },
    { key: "writer", label: "Writer", scope: "CI / SDK" },
  ];

  return (
    <section className="panel" aria-label="Role and permissions matrix">
      <header>
        <div>
          <h2>
            <ShieldCheck size={15} aria-hidden="true" /> Roles &amp; Permissions Matrix
          </h2>
          <p className="minor">
            Organization roles govern human teammates; scoped <code>vitryc_</code> API keys
            govern CI runners and SDK writers.
          </p>
        </div>
        <UiBadge variant="default">Your role: {normalized}</UiBadge>
      </header>

      <div className="p-5">
        <div className="overflow-x-auto border border-border">
          <table className="w-full border-collapse text-left text-xs">
            <thead>
              <tr className="border-b border-border bg-muted">
                <th className="px-3.5 py-2.5 font-mono font-semibold text-foreground">
                  Capability
                </th>
                {cols.map((col) => {
                  const isMine =
                    normalized === col.key ||
                    (normalized === "reviewer" && col.key === "member");
                  return (
                    <th
                      key={col.key}
                      className={`px-3 py-2.5 text-center font-mono font-semibold ${
                        isMine
                          ? "border-t-2 border-t-primary bg-primary/10 text-primary"
                          : "text-foreground"
                      }`}
                    >
                      <div>{col.label}</div>
                      <div className="text-[10px] font-normal text-muted-foreground">
                        {col.scope}
                      </div>
                    </th>
                  );
                })}
              </tr>
            </thead>
            <tbody className="divide-y divide-border bg-card">
              {PERMISSION_MATRIX.map((row) => (
                <tr key={row.capability}>
                  <td className="px-3.5 py-2.5">
                    <p className="font-medium text-foreground">{row.capability}</p>
                    <p className="text-[11px] text-muted-foreground">{row.detail}</p>
                  </td>
                  {cols.map((col) => {
                    const allowed = row[col.key];
                    const isMine =
                      normalized === col.key ||
                      (normalized === "reviewer" && col.key === "member");
                    return (
                      <td
                        key={col.key}
                        className={`px-3 py-2.5 text-center ${
                          isMine ? "bg-primary/5" : ""
                        }`}
                      >
                        {allowed ? (
                          <Check
                            size={15}
                            className="mx-auto text-primary"
                            aria-label={`${col.label} can ${row.capability}`}
                          />
                        ) : (
                          <Minus
                            size={14}
                            className="mx-auto text-muted-foreground/45"
                            aria-label={`${col.label} cannot ${row.capability}`}
                          />
                        )}
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </section>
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

  // Invite modal state
  const [inviteOpen, setInviteOpen] = useState(false);
  const [inviteEmail, setInviteEmail] = useState("");
  const [inviteRole, setInviteRole] = useState<OrgRole>("member");
  const [createdInvite, setCreatedInvite] = useState<OrgInvitation | null>(null);

  // Remove member confirmation modal state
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
  const adminCount = useMemo(
    () => (team?.members ?? []).filter((m) => m.role === "admin").length,
    [team],
  );
  const memberCount = useMemo(
    () => (team?.members ?? []).filter((m) => m.role === "member").length,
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

  if (!team && !pendingInviteId) {
    return <RolePermissionsMatrix activeRole={project.role} />;
  }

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
        {
          email: inviteEmail.trim(),
          role: inviteRole,
          org: team.organizationId,
        },
      );
      const inv = data?.inviteOrganizationMember;
      if (inv) {
        setCreatedInvite(inv);
        setInviteEmail("");
        notify(`Invitation created for ${inv.email} (${inv.role}).`);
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
      notify(`Updated member role to ${nextRole}.`);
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
      notify(`Removed ${target.email} from ${team.organizationName}.`);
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
        notify(`Refreshed invite link for ${fresh.email} and copied to clipboard.`);
      }
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not resend invitation.");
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

  const isOwner = team?.currentUserRole === "owner";
  const canManage = Boolean(team?.canManageTeam);

  return (
    <div className="space-y-5">
      <section className="panel" aria-label="Organization team management">
        <header>
          <div>
            <h2>
              <Users size={15} aria-hidden="true" /> Organization Team
              {team ? ` · ${team.organizationName}` : ""}
            </h2>
            <p className="minor">
              Manage workspace members, assign role-based permissions, and issue
              shareable invitations via Better Auth organizations.
            </p>
          </div>
          {team && (
            <div className="flex flex-wrap items-center gap-2">
              <UiBadge variant={isOwner ? "clear" : "default"}>
                {isOwner ? (
                  <Crown size={11} aria-hidden="true" />
                ) : team.currentUserRole === "admin" ? (
                  <Shield size={11} aria-hidden="true" />
                ) : (
                  <User size={11} aria-hidden="true" />
                )}{" "}
                You: {team.currentUserRole}
              </UiBadge>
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

        <div className="space-y-5 p-5">
          {pendingInviteId && (
            <div className="flex flex-wrap items-center justify-between gap-3 border border-border border-l-4 border-l-primary bg-background p-4">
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
            <>
              {/* Role Breakdown KPI Strip (also acts as quick filter) */}
              <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-4">
                {(
                  [
                    ["all", "All members", team.members.length],
                    ["owner", "Owners", ownerCount],
                    ["admin", "Admins", adminCount],
                    ["member", "Members", memberCount],
                  ] as const
                ).map(([key, label, count]) => {
                  const active = roleFilter === key;
                  return (
                    <button
                      key={key}
                      type="button"
                      onClick={() => setRoleFilter(key)}
                      className={`border p-3 text-left transition-colors ${
                        active
                          ? "border-primary border-t-3 border-t-primary bg-primary/5"
                          : "border-border bg-background hover:border-foreground"
                      }`}
                    >
                      <p className="font-mono text-[10px] tracking-wider text-muted-foreground uppercase">
                        {label}
                      </p>
                      <p className="mt-1 font-serif text-2xl font-black text-primary">
                        {count}
                      </p>
                    </button>
                  );
                })}
              </div>

              {/* Search + Quick Invite Bar */}
              <div className="flex flex-wrap items-center justify-between gap-2.5">
                <div className="relative min-w-[220px] flex-1 max-w-sm">
                  <Search
                    size={14}
                    aria-hidden="true"
                    className="pointer-events-none absolute top-1/2 left-3 -translate-y-1/2 text-muted-foreground"
                  />
                  <Input
                    type="search"
                    value={search}
                    onChange={(e) => setSearch(e.target.value)}
                    placeholder="Filter members by name or email…"
                    aria-label="Filter team members"
                    className="pl-8"
                  />
                </div>
                <p className="font-mono text-[11px] text-muted-foreground">
                  Showing {filteredMembers.length} of {team.members.length} ·{" "}
                  {team.invitations.length} pending invite
                  {team.invitations.length === 1 ? "" : "s"}
                </p>
              </div>

              {/* Active Members Directory */}
              <div className="space-y-2">
                <p className="mono-label">ACTIVE MEMBERS</p>
                <div className="overflow-x-auto border border-border">
                  <table className="w-full border-collapse text-left text-xs">
                    <thead>
                      <tr className="border-b border-border bg-muted">
                        <th className="px-3.5 py-2.5 font-mono font-semibold">Member</th>
                        <th className="px-3.5 py-2.5 font-mono font-semibold">Role</th>
                        <th className="hidden px-3.5 py-2.5 font-mono font-semibold sm:table-cell">
                          Joined
                        </th>
                        <th className="px-3.5 py-2.5 text-right font-mono font-semibold">
                          Actions
                        </th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-border bg-card">
                      {filteredMembers.length === 0 ? (
                        <tr>
                          <td
                            colSpan={4}
                            className="px-4 py-6 text-center font-mono text-xs text-muted-foreground"
                          >
                            No members match your filter.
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
                              <td className="px-3.5 py-3">
                                <div className="flex items-center gap-2.5">
                                  <Avatar className="size-8 rounded-none border border-border">
                                    <AvatarFallback
                                      className={`rounded-none font-mono text-[11px] font-bold ${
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
                                        <span className="bg-primary/15 px-1.5 py-0.5 font-mono text-[9px] font-semibold text-primary uppercase">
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
                              <td className="px-3.5 py-3">
                                <select
                                  aria-label={`Role for ${m.email}`}
                                  value={m.role}
                                  disabled={busy || !canEditRole}
                                  title={
                                    isSoleOwner
                                      ? "Assign another Owner before changing this role"
                                      : !canManage
                                        ? "Only Owners and Admins can change roles"
                                        : !isOwner && m.role === "owner"
                                          ? "Only an Owner can modify another Owner"
                                          : `Change role for ${m.name}`
                                  }
                                  onChange={(e) =>
                                    void handleRoleChange(m.id, e.target.value)
                                  }
                                  className="h-8 border border-input bg-background px-2.5 font-mono text-xs disabled:opacity-60"
                                >
                                  <option value="owner" disabled={!isOwner}>
                                    owner
                                  </option>
                                  <option value="admin">admin</option>
                                  <option value="member">member</option>
                                </select>
                              </td>
                              <td className="hidden px-3.5 py-3 font-mono text-[11px] text-muted-foreground sm:table-cell">
                                {formatJoined(m.createdAt)}
                              </td>
                              <td className="px-3.5 py-3 text-right">
                                <Button
                                  type="button"
                                  variant="ghost"
                                  size="sm"
                                  disabled={busy || !canRemove}
                                  title={
                                    isSoleOwner
                                      ? "Cannot remove the last Owner"
                                      : !canRemove
                                        ? "Insufficient permissions"
                                        : `Remove ${m.email}`
                                  }
                                  onClick={() => setRemoveTarget(m)}
                                >
                                  <Trash2 size={13} aria-hidden="true" /> Remove
                                </Button>
                              </td>
                            </tr>
                          );
                        })
                      )}
                    </tbody>
                  </table>
                </div>
              </div>

              {/* Pending Invitations */}
              {team.invitations.length > 0 && (
                <div className="space-y-2">
                  <p className="mono-label">
                    PENDING INVITATIONS ({team.invitations.length})
                  </p>
                  <div className="overflow-x-auto border border-border">
                    <table className="w-full border-collapse text-left text-xs">
                      <thead>
                        <tr className="border-b border-border bg-muted">
                          <th className="px-3.5 py-2.5 font-mono font-semibold">Email</th>
                          <th className="px-3.5 py-2.5 font-mono font-semibold">Role</th>
                          <th className="hidden px-3.5 py-2.5 font-mono font-semibold sm:table-cell">
                            Status
                          </th>
                          <th className="px-3.5 py-2.5 text-right font-mono font-semibold">
                            Actions
                          </th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-border bg-card">
                        {team.invitations.map((inv) => (
                          <tr key={inv.id}>
                            <td className="px-3.5 py-3 font-mono text-foreground">
                              {inv.email}
                            </td>
                            <td className="px-3.5 py-3">
                              <UiBadge variant="default">{inv.role}</UiBadge>
                            </td>
                            <td className="hidden px-3.5 py-3 font-mono text-[11px] text-muted-foreground sm:table-cell">
                              <span className="inline-flex items-center gap-1">
                                <Clock size={11} aria-hidden="true" />
                                {formatExpiry(inv.expiresAt)}
                              </span>
                            </td>
                            <td className="px-3.5 py-3 text-right">
                              <div className="inline-flex flex-wrap items-center justify-end gap-1.5">
                                <Button
                                  type="button"
                                  variant="outline"
                                  size="xs"
                                  onClick={() => void copyText(inv.id, inv.inviteUrl)}
                                >
                                  {copiedId === inv.id ? (
                                    <>
                                      <Check size={11} aria-hidden="true" /> Copied
                                    </>
                                  ) : (
                                    <>
                                      <Copy size={11} aria-hidden="true" /> Copy link
                                    </>
                                  )}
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
                                    >
                                      <RefreshCw size={11} aria-hidden="true" /> Resend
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

      {/* Full Interactive Role & Permissions Matrix */}
      <RolePermissionsMatrix activeRole={team?.currentUserRole ?? project.role} />

      {/* Invite Member Modal (shadcn Dialog) */}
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
        <DialogContent className="max-w-lg border-border bg-card">
          <DialogHeader>
            <DialogTitle className="flex items-center gap-2">
              <MailPlus size={16} className="text-primary" aria-hidden="true" />
              Invite teammate to {team?.organizationName ?? "workspace"}
            </DialogTitle>
            <DialogDescription>
              Choose a role and generate a scoped invitation link backed by Better
              Auth organizations.
            </DialogDescription>
          </DialogHeader>

          {createdInvite ? (
            <div className="space-y-4 py-2">
              <div className="border border-border border-l-4 border-l-primary bg-background p-4">
                <p className="font-mono text-[10px] font-semibold tracking-wider text-primary uppercase">
                  INVITATION READY · {createdInvite.role.toUpperCase()}
                </p>
                <p className="mt-1 text-sm font-medium text-foreground">
                  Share this link with <code>{createdInvite.email}</code>
                </p>
                <div className="mt-3 flex items-center gap-2 border border-border bg-card px-2.5 py-2 font-mono text-[11px]">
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
                    {copiedId === "modal-invite" ? (
                      <>
                        <Check size={11} aria-hidden="true" /> Copied
                      </>
                    ) : (
                      <>
                        <Copy size={11} aria-hidden="true" /> Copy
                      </>
                    )}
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
                    <Mail size={14} aria-hidden="true" /> Open in email client
                  </a>
                </Button>
                <div className="flex gap-2">
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    onClick={() => setCreatedInvite(null)}
                  >
                    Invite another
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
                <span>Teammate email</span>
                <Input
                  type="email"
                  required
                  autoFocus
                  value={inviteEmail}
                  onChange={(e) => setInviteEmail(e.target.value)}
                  placeholder="teammate@company.com"
                />
              </label>

              <fieldset className="space-y-2">
                <legend className="text-xs font-medium text-foreground">
                  Assign role &amp; permissions
                </legend>
                <div className="grid gap-2">
                  {ROLE_CARDS.map((card) => {
                    const selected = inviteRole === card.id;
                    const disabled = card.id === "owner" && !isOwner;
                    const IconComp = card.icon;
                    return (
                      <button
                        key={card.id}
                        type="button"
                        disabled={disabled}
                        onClick={() => setInviteRole(card.id)}
                        className={`flex w-full items-start gap-3 border p-3 text-left transition-colors disabled:cursor-not-allowed disabled:opacity-50 ${
                          selected
                            ? "border-primary border-l-4 border-l-primary bg-primary/5"
                            : "border-border bg-background hover:border-foreground"
                        }`}
                      >
                        <IconComp
                          size={16}
                          aria-hidden="true"
                          className={`mt-0.5 shrink-0 ${
                            selected ? "text-primary" : "text-muted-foreground"
                          }`}
                        />
                        <div className="min-w-0 flex-1 space-y-1">
                          <div className="flex items-center justify-between gap-2">
                            <span className="text-xs font-semibold text-foreground">
                              {card.label}
                            </span>
                            <span className="font-mono text-[10px] text-muted-foreground">
                              {disabled ? "Owner only" : card.tagline}
                            </span>
                          </div>
                          <ul className="space-y-0.5 text-[11px] text-muted-foreground">
                            {card.bullets.map((b) => (
                              <li key={b}>· {b}</li>
                            ))}
                          </ul>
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
                  onClick={() => setInviteOpen(false)}
                >
                  Cancel
                </Button>
                <Button
                  type="submit"
                  variant="default"
                  disabled={busy || !inviteEmail.trim()}
                >
                  <MailPlus size={14} aria-hidden="true" />
                  {busy ? "Creating…" : "Create invitation"}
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
        <DialogContent className="max-w-md border-border bg-card">
          <DialogHeader>
            <DialogTitle>Remove workspace member?</DialogTitle>
            <DialogDescription>
              <b>{removeTarget?.name}</b> (<code>{removeTarget?.email}</code>) will
              immediately lose access to <b>{team?.organizationName}</b>. Their
              prior review notes and audit history stay preserved.
            </DialogDescription>
          </DialogHeader>
          <DialogFooter>
            <Button
              type="button"
              variant="outline"
              disabled={busy}
              onClick={() => setRemoveTarget(null)}
            >
              Cancel
            </Button>
            <Button
              type="button"
              variant="destructive"
              disabled={busy}
              onClick={() => void confirmRemoveMember()}
            >
              {busy ? "Removing…" : "Remove member"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
