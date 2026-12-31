import {
  Check,
  Copy,
  Crown,
  Mail,
  RefreshCw,
  Search,
  Send,
  Shield,
  ShieldCheck,
  Trash2,
  UserCheck,
  UserPlus,
  Users,
  X,
} from "lucide-react";
import { useCallback, useEffect, useMemo, useState } from "react";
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
import {
  InputGroup,
  InputGroupAddon,
  InputGroupButton,
  InputGroupInput,
} from "@/components/ui/input-group";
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
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Notice } from "../shared/ui";
import { useWorkspace } from "../workspace/context";

type OrgRole = "owner" | "admin" | "member";

interface OrgMember {
  id: string;
  userId: string;
  name: string;
  email: string;
  role: string;
  createdAt: string;
}

interface OrgInvitation {
  id: string;
  email: string;
  role: string;
  status: string;
  expiresAt: string;
  inviteUrl: string;
  emailSent?: boolean;
}

interface OrgTeam {
  organizationId: string;
  organizationName: string;
  organizationSlug: string;
  currentUserId: string | null;
  currentUserRole: string;
  canManageTeam: boolean;
  members: OrgMember[];
  invitations: OrgInvitation[];
}

const ROLE_OPTIONS: Array<{
  id: OrgRole;
  label: string;
  summary: string;
  icon: typeof Crown;
}> = [
  {
    id: "member",
    label: "Member",
    summary: "Inspect traces, run 0-write forks & review cases",
    icon: UserCheck,
  },
  {
    id: "admin",
    label: "Admin",
    summary: "Manage members, invitations & API keys",
    icon: Shield,
  },
  {
    id: "owner",
    label: "Owner",
    summary: "Full control including billing, SSO & Owner roles",
    icon: Crown,
  },
];

const PERMISSIONS: Array<{
  capability: string;
  owner: boolean;
  admin: boolean;
  member: boolean;
}> = [
  { capability: "Inspect runs, spans & cases", owner: true, admin: true, member: true },
  { capability: "Run 0-write forks & Auto-Localize", owner: true, admin: true, member: true },
  { capability: "Invite & remove members", owner: true, admin: true, member: false },
  { capability: "Create & revoke API keys", owner: true, admin: true, member: false },
  { capability: "Promote/demote Owners & billing", owner: true, admin: false, member: false },
];

function initialsOf(name: string, email: string): string {
  const src = (name || email || "VT").trim();
  const parts = src.split(/[\s@._-]+/).filter(Boolean);
  if (parts.length >= 2) {
    return `${parts[0]![0] ?? ""}${parts[1]![0] ?? ""}`.toUpperCase();
  }
  return src.slice(0, 2).toUpperCase();
}

function formatExpiry(raw: string): string {
  if (!raw) return "48h";
  const ts = Date.parse(raw);
  if (Number.isNaN(ts)) return raw;
  const hrs = Math.round((ts - Date.now()) / 3_600_000);
  if (hrs <= 0) return "Expired";
  if (hrs < 48) return `${hrs}h left`;
  return `${Math.round(hrs / 24)}d left`;
}

function buildInviteMailto(orgName: string, invite: OrgInvitation): string {
  const subject = encodeURIComponent(`Join ${orgName} on Vitryc Studio`);
  const body = encodeURIComponent(
    `You've been invited to join ${orgName} on Vitryc Cloud Studio as ${invite.role}.\n\nAccept invitation:\n${invite.inviteUrl}\n`,
  );
  return `mailto:${encodeURIComponent(invite.email)}?subject=${subject}&body=${body}`;
}

async function teamGql<T>(
  query: string,
  variables?: Record<string, unknown>,
): Promise<T> {
  const res = await fetch("/api/auth/graphql", {
    method: "POST",
    credentials: "same-origin",
    headers: { "Content-Type": "application/json", Accept: "application/json" },
    body: JSON.stringify(variables ? { query, variables } : { query }),
  });
  const json = (await res.json().catch(() => ({}))) as {
    data?: T;
    errors?: Array<{ message?: string }>;
  };
  if (json.errors?.length) {
    throw new Error(json.errors[0]?.message || "Team request failed.");
  }
  if (!json.data) throw new Error("Empty GraphQL response.");
  return json.data;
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

export function TeamManagementPanel({
  onAvailability,
}: {
  onAvailability?: (available: boolean) => void;
} = {}) {
  const { project, notify } = useWorkspace();
  const [team, setTeam] = useState<OrgTeam | null>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [search, setSearch] = useState("");
  const [roleFilter, setRoleFilter] = useState<"all" | OrgRole>("all");
  const [copiedId, setCopiedId] = useState("");

  // Modals (all built on official shadcn Dialog)
  const [permissionsOpen, setPermissionsOpen] = useState(false);
  const [inviteOpen, setInviteOpen] = useState(false);
  const [inviteEmail, setInviteEmail] = useState("");
  const [inviteRole, setInviteRole] = useState<OrgRole>("member");
  const [createdInvite, setCreatedInvite] = useState<OrgInvitation | null>(null);
  const [removeTarget, setRemoveTarget] = useState<OrgMember | null>(null);

  const pendingInviteFromUrl = (() => {
    const hash = window.location.hash;
    const qIndex = hash.indexOf("?");
    if (qIndex === -1) return "";
    return new URLSearchParams(hash.slice(qIndex + 1)).get("invite") || "";
  })();

  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const data = await teamGql<{ organizationTeam: OrgTeam | null }>(
        TEAM_QUERY,
        { org: project.id },
      );
      setTeam(data.organizationTeam);
      onAvailability?.(Boolean(data.organizationTeam));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load team.");
      onAvailability?.(false);
    } finally {
      setLoading(false);
    }
  }, [onAvailability, project.id]);

  useEffect(() => {
    void load();
  }, [load]);

  const ownerCount = useMemo(
    () => (team?.members ?? []).filter((m) => m.role === "owner").length,
    [team],
  );
  const pendingInvites = useMemo(
    () => (team?.invitations ?? []).filter((i) => i.status === "pending"),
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

  const isOwner = team?.currentUserRole === "owner";
  const canManage = Boolean(team?.canManageTeam);

  async function copyLink(invite: OrgInvitation) {
    try {
      await navigator.clipboard.writeText(invite.inviteUrl);
      setCopiedId(invite.id);
      notify(`Invite link copied for ${invite.email}.`);
      window.setTimeout(() => setCopiedId(""), 2500);
    } catch {
      notify("Copy failed — select and copy the link manually.");
    }
  }

  async function handleInvite(e: React.FormEvent) {
    e.preventDefault();
    const clean = inviteEmail.trim().toLowerCase();
    if (!clean) return;
    setBusy(true);
    setError("");
    try {
      const data = await teamGql<{ inviteOrganizationMember: OrgInvitation }>(
        `mutation Invite($email: String!, $role: String, $org: String) {
          inviteOrganizationMember(email: $email, role: $role, organization: $org) {
            id email role status expiresAt inviteUrl emailSent
          }
        }`,
        { email: clean, role: inviteRole, org: team?.organizationId ?? project.id },
      );
      setCreatedInvite(data.inviteOrganizationMember);
      setInviteEmail("");
      notify(
        data.inviteOrganizationMember.emailSent
          ? `Branded invite email sent to ${clean}.`
          : `Invitation link ready for ${clean}.`,
      );
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to invite member.");
    } finally {
      setBusy(false);
    }
  }

  async function handleRoleChange(member: OrgMember, role: OrgRole) {
    if (member.role === role) return;
    setBusy(true);
    setError("");
    try {
      await teamGql(
        `mutation UpdateRole($memberId: ID!, $role: String!, $org: String) {
          updateOrganizationMemberRole(memberId: $memberId, role: $role, organization: $org)
        }`,
        { memberId: member.id, role, org: team?.organizationId ?? project.id },
      );
      notify(`${member.name} is now ${role}.`);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update role.");
    } finally {
      setBusy(false);
    }
  }

  async function confirmRemoveMember() {
    if (!removeTarget) return;
    setBusy(true);
    setError("");
    try {
      await teamGql(
        `mutation RemoveMember($target: String!, $org: String) {
          removeOrganizationMember(memberIdOrEmail: $target, organization: $org)
        }`,
        { target: removeTarget.id, org: team?.organizationId ?? project.id },
      );
      notify(`Removed ${removeTarget.name}.`);
      setRemoveTarget(null);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to remove member.");
    } finally {
      setBusy(false);
    }
  }

  async function handleCancelInvite(inv: OrgInvitation) {
    setBusy(true);
    setError("");
    try {
      await teamGql(
        `mutation CancelInvite($id: ID!) {
          cancelOrganizationInvitation(invitationId: $id)
        }`,
        { id: inv.id },
      );
      notify(`Revoked invite for ${inv.email}.`);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to revoke invite.");
    } finally {
      setBusy(false);
    }
  }

  async function handleResendInvite(inv: OrgInvitation) {
    setBusy(true);
    setError("");
    try {
      const data = await teamGql<{ resendOrganizationInvitation: OrgInvitation }>(
        `mutation Resend($id: ID!, $org: String) {
          resendOrganizationInvitation(invitationId: $id, organization: $org) {
            id email role status expiresAt inviteUrl emailSent
          }
        }`,
        { id: inv.id, org: team?.organizationId ?? project.id },
      );
      const fresh = data.resendOrganizationInvitation;
      setCreatedInvite(fresh);
      setInviteOpen(true);
      notify(
        fresh.emailSent
          ? `Resent branded email to ${fresh.email}.`
          : `Refreshed invite link for ${fresh.email}.`,
      );
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to resend invite.");
    } finally {
      setBusy(false);
    }
  }

  async function handleAcceptInvite(invitationId: string) {
    setBusy(true);
    setError("");
    try {
      await teamGql(
        `mutation AcceptInvite($id: ID!) {
          acceptOrganizationInvitation(invitationId: $id)
        }`,
        { id: invitationId },
      );
      notify("Joined organization.");
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to accept invite.");
    } finally {
      setBusy(false);
    }
  }

  function openInviteModal() {
    setCreatedInvite(null);
    setError("");
    setInviteEmail("");
    setInviteRole("member");
    setInviteOpen(true);
  }

  return (
    <>
      <section className="panel" aria-label="Organization team and access">
        <header>
          <div>
            <h2>
              <Users size={15} aria-hidden="true" />{" "}
              {team ? `${team.organizationName} · Team` : "Organization Team"}
            </h2>
            <p className="minor">
              {team
                ? `${team.members.length} ${team.members.length === 1 ? "member" : "members"} · ${pendingInvites.length} pending · Your role: ${team.currentUserRole}`
                : "Manage teammates, roles, and invitations."}
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <Button
              type="button"
              variant="outline"
              onClick={() => setPermissionsOpen(true)}
            >
              <ShieldCheck size={14} aria-hidden="true" />
              Permissions
            </Button>
            {canManage && (
              <Button
                type="button"
                variant="default"
                disabled={busy}
                onClick={openInviteModal}
              >
                <UserPlus size={14} aria-hidden="true" />
                Invite member
              </Button>
            )}
          </div>
        </header>

        <div className="space-y-4 p-5">
          {pendingInviteFromUrl && (
            <div className="flex flex-wrap items-center justify-between gap-3 border border-primary/40 border-l-4 border-l-primary bg-primary/5 px-4 py-3 text-sm">
              <div className="flex items-center gap-2.5">
                <Mail size={15} className="shrink-0 text-primary" aria-hidden="true" />
                <span>You have a pending workspace invitation.</span>
              </div>
              <Button
                type="button"
                variant="default"
                disabled={busy}
                onClick={() => void handleAcceptInvite(pendingInviteFromUrl)}
              >
                Accept invitation
              </Button>
            </div>
          )}

          {error && <Notice tone="bad">{error}</Notice>}

          {loading ? (
            <p className="text-sm text-muted-foreground">Loading team…</p>
          ) : !team ? (
            <p className="text-sm text-muted-foreground">
              Sign in with a Cloud Studio account to manage team access.
            </p>
          ) : (
            <>
              {/* Official shadcn InputGroup search + shadcn Tabs role filter */}
              <div className="flex flex-wrap items-center justify-between gap-3">
                <InputGroup className="max-w-xs bg-background">
                  <InputGroupAddon>
                    <Search className="size-3.5 text-muted-foreground" aria-hidden="true" />
                  </InputGroupAddon>
                  <InputGroupInput
                    type="search"
                    value={search}
                    onChange={(e) => setSearch(e.target.value)}
                    placeholder="Filter members…"
                    aria-label="Filter team members"
                  />
                </InputGroup>

                <Tabs
                  value={roleFilter}
                  onValueChange={(v) => setRoleFilter(v as "all" | OrgRole)}
                >
                  <TabsList className="border-b-0">
                    <TabsTrigger value="all">All</TabsTrigger>
                    <TabsTrigger value="owner">Owner</TabsTrigger>
                    <TabsTrigger value="admin">Admin</TabsTrigger>
                    <TabsTrigger value="member">Member</TabsTrigger>
                  </TabsList>
                </Tabs>
              </div>

              {/* Official shadcn Table for Members */}
              <div className="border border-border bg-card">
                <Table>
                  <TableHeader>
                    <TableRow className="bg-muted/60 hover:bg-muted/60">
                      <TableHead className="font-mono text-xs">Member</TableHead>
                      <TableHead className="font-mono text-xs">Role</TableHead>
                      <TableHead className="text-right font-mono text-xs">
                        {canManage ? "Actions" : "Access"}
                      </TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {filteredMembers.length === 0 ? (
                      <TableRow>
                        <TableCell
                          colSpan={3}
                          className="py-6 text-center text-xs text-muted-foreground"
                        >
                          No members match &ldquo;{search || roleFilter}&rdquo;.
                        </TableCell>
                      </TableRow>
                    ) : (
                      filteredMembers.map((m) => {
                        const isSelf =
                          Boolean(team.currentUserId) &&
                          m.userId === team.currentUserId;
                        const isLastOwner = m.role === "owner" && ownerCount <= 1;
                        const canEditThisMember =
                          canManage &&
                          (isOwner || m.role !== "owner") &&
                          !isLastOwner;
                        const canRemoveThisMember =
                          canManage &&
                          !isSelf &&
                          (isOwner || m.role !== "owner") &&
                          !isLastOwner;

                        return (
                          <TableRow key={m.id}>
                            <TableCell>
                              <div className="flex items-center gap-2.5">
                                <Avatar className="size-8 rounded-none border border-border">
                                  <AvatarFallback
                                    className={`rounded-none font-mono text-[11px] font-bold ${
                                      m.role === "owner"
                                        ? "bg-primary text-primary-foreground"
                                        : "bg-muted text-foreground"
                                    }`}
                                  >
                                    {initialsOf(m.name, m.email)}
                                  </AvatarFallback>
                                </Avatar>
                                <div className="min-w-0">
                                  <p className="flex items-center gap-1.5 truncate font-medium text-foreground">
                                    <span>{m.name}</span>
                                    {isSelf && (
                                      <UiBadge variant="default">You</UiBadge>
                                    )}
                                  </p>
                                  <p className="truncate font-mono text-[11px] text-muted-foreground">
                                    {m.email}
                                  </p>
                                </div>
                              </div>
                            </TableCell>
                            <TableCell>
                              {canEditThisMember ? (
                                <Select
                                  value={m.role}
                                  disabled={busy}
                                  onValueChange={(val) =>
                                    void handleRoleChange(m, val as OrgRole)
                                  }
                                >
                                  <SelectTrigger
                                    aria-label={`Role for ${m.name}`}
                                    className="w-32 font-mono text-xs"
                                  >
                                    <SelectValue />
                                  </SelectTrigger>
                                  <SelectContent>
                                    {isOwner && (
                                      <SelectItem value="owner">Owner</SelectItem>
                                    )}
                                    <SelectItem value="admin">Admin</SelectItem>
                                    <SelectItem value="member">Member</SelectItem>
                                  </SelectContent>
                                </Select>
                              ) : (
                                <UiBadge
                                  variant={
                                    m.role === "owner" ? "clear" : "default"
                                  }
                                >
                                  {m.role}
                                </UiBadge>
                              )}
                            </TableCell>
                            <TableCell className="text-right">
                              {canRemoveThisMember ? (
                                <Button
                                  type="button"
                                  variant="ghost"
                                  disabled={busy}
                                  onClick={() => setRemoveTarget(m)}
                                  className="text-destructive hover:bg-destructive/10 hover:text-destructive"
                                >
                                  <Trash2 size={13} aria-hidden="true" />
                                  Remove
                                </Button>
                              ) : (
                                <span className="font-mono text-[11px] text-muted-foreground">
                                  {isLastOwner ? "Primary owner" : "—"}
                                </span>
                              )}
                            </TableCell>
                          </TableRow>
                        );
                      })
                    )}
                  </TableBody>
                </Table>
              </div>

              {/* Pending Invitations — Official shadcn Table */}
              {pendingInvites.length > 0 && (
                <div className="space-y-2 pt-1">
                  <div className="flex items-center justify-between">
                    <span className="font-mono text-[11px] font-semibold tracking-wider text-muted-foreground uppercase">
                      Pending invitations ({pendingInvites.length})
                    </span>
                  </div>
                  <div className="border border-border bg-card">
                    <Table>
                      <TableBody>
                        {pendingInvites.map((inv) => (
                          <TableRow key={inv.id}>
                            <TableCell>
                              <div className="flex flex-wrap items-center gap-2">
                                <span className="font-mono text-xs font-medium text-foreground">
                                  {inv.email}
                                </span>
                                <UiBadge variant="default">{inv.role}</UiBadge>
                                <span className="font-mono text-[11px] text-muted-foreground">
                                  {formatExpiry(inv.expiresAt)}
                                </span>
                              </div>
                            </TableCell>
                            <TableCell className="text-right">
                              <div className="inline-flex flex-wrap items-center justify-end gap-1.5">
                                <Button
                                  type="button"
                                  variant="outline"
                                  onClick={() => void copyLink(inv)}
                                >
                                  {copiedId === inv.id ? (
                                    <Check
                                      size={13}
                                      className="text-primary"
                                      aria-hidden="true"
                                    />
                                  ) : (
                                    <Copy size={13} aria-hidden="true" />
                                  )}
                                  {copiedId === inv.id ? "Copied" : "Copy"}
                                </Button>
                                {canManage && (
                                  <>
                                    <Button
                                      type="button"
                                      variant="outline"
                                      disabled={busy}
                                      onClick={() => void handleResendInvite(inv)}
                                      title="Resend branded invitation email"
                                    >
                                      <RefreshCw size={13} aria-hidden="true" />
                                      Resend
                                    </Button>
                                    <Button
                                      type="button"
                                      variant="ghost"
                                      size="icon"
                                      disabled={busy}
                                      onClick={() => void handleCancelInvite(inv)}
                                      aria-label={`Revoke invite for ${inv.email}`}
                                      className="text-destructive hover:bg-destructive/10 hover:text-destructive"
                                    >
                                      <X size={14} aria-hidden="true" />
                                    </Button>
                                  </>
                                )}
                              </div>
                            </TableCell>
                          </TableRow>
                        ))}
                      </TableBody>
                    </Table>
                  </div>
                </div>
              )}
            </>
          )}
        </div>
      </section>

      {/* Permissions Matrix Modal — Official shadcn Dialog + Table */}
      <Dialog open={permissionsOpen} onOpenChange={setPermissionsOpen}>
        <DialogContent className="max-w-lg border-border bg-card">
          <DialogHeader>
            <DialogTitle className="flex items-center gap-2">
              <ShieldCheck size={16} className="text-primary" aria-hidden="true" />
              Roles &amp; permissions
            </DialogTitle>
            <DialogDescription>
              Better Auth workspace RBAC. At least one Owner always remains protected.
            </DialogDescription>
          </DialogHeader>
          <div className="border border-border">
            <Table>
              <TableHeader>
                <TableRow className="bg-muted/60 hover:bg-muted/60">
                  <TableHead className="font-mono text-xs">Capability</TableHead>
                  <TableHead className="text-center font-mono text-xs">Owner</TableHead>
                  <TableHead className="text-center font-mono text-xs">Admin</TableHead>
                  <TableHead className="text-center font-mono text-xs">Member</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {PERMISSIONS.map((row) => (
                  <TableRow key={row.capability}>
                    <TableCell className="text-xs font-medium text-foreground">
                      {row.capability}
                    </TableCell>
                    {([row.owner, row.admin, row.member] as const).map(
                      (allowed, idx) => (
                        <TableCell key={idx} className="text-center">
                          {allowed ? (
                            <Check
                              size={14}
                              className="mx-auto text-primary"
                              aria-label="Allowed"
                            />
                          ) : (
                            <span
                              className="text-muted-foreground/40"
                              aria-label="Not allowed"
                            >
                              —
                            </span>
                          )}
                        </TableCell>
                      ),
                    )}
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
        </DialogContent>
      </Dialog>

      {/* Invite Member Modal — Official shadcn Dialog + InputGroup (zero overflow!) */}
      <Dialog
        open={inviteOpen}
        onOpenChange={(open) => {
          setInviteOpen(open);
          if (!open) setCreatedInvite(null);
        }}
      >
        <DialogContent className="max-w-md min-w-0 overflow-hidden border-border bg-card">
          <DialogHeader>
            <DialogTitle className="flex items-center gap-2">
              <UserPlus size={16} className="text-primary" aria-hidden="true" />
              Invite to {team?.organizationName ?? "Workspace"}
            </DialogTitle>
            <DialogDescription>
              Pick a role and send a branded Vitryc invitation email.
            </DialogDescription>
          </DialogHeader>

          {createdInvite ? (
            <div className="min-w-0 space-y-4">
              <div className="min-w-0 space-y-2.5 border border-primary/40 border-l-4 border-l-primary bg-primary/5 p-3.5">
                <p className="flex items-center gap-1.5 font-mono text-[11px] font-semibold text-primary uppercase">
                  <Send size={12} aria-hidden="true" />
                  {createdInvite.emailSent
                    ? `Email sent · ${createdInvite.role}`
                    : `Invitation ready · ${createdInvite.role}`}
                </p>
                <p className="truncate text-xs text-foreground">
                  {createdInvite.emailSent ? "Delivered via Resend to " : "Share link with "}
                  <code className="font-mono font-semibold">{createdInvite.email}</code>
                </p>
                <InputGroup className="bg-background">
                  <InputGroupInput
                    readOnly
                    value={createdInvite.inviteUrl}
                    aria-label="Shareable invite link"
                    className="font-mono text-xs"
                    onFocus={(e) => e.currentTarget.select()}
                  />
                  <InputGroupAddon align="inline-end">
                    <InputGroupButton
                      variant="ghost"
                      size="sm"
                      onClick={() => void copyLink(createdInvite)}
                    >
                      {copiedId === createdInvite.id ? (
                        <Check size={13} className="text-primary" aria-hidden="true" />
                      ) : (
                        <Copy size={13} aria-hidden="true" />
                      )}
                      {copiedId === createdInvite.id ? "Copied" : "Copy"}
                    </InputGroupButton>
                  </InputGroupAddon>
                </InputGroup>
              </div>
              <DialogFooter className="flex-wrap justify-between gap-2 sm:justify-between">
                <Button asChild variant="outline">
                  <a
                    href={buildInviteMailto(
                      team?.organizationName ?? "Vitryc",
                      createdInvite,
                    )}
                  >
                    <Mail size={13} aria-hidden="true" /> Open mail app
                  </a>
                </Button>
                <div className="flex gap-2">
                  <Button
                    type="button"
                    variant="outline"
                    onClick={() => setCreatedInvite(null)}
                  >
                    Add another
                  </Button>
                  <Button
                    type="button"
                    variant="default"
                    onClick={() => {
                      setCreatedInvite(null);
                      setInviteOpen(false);
                    }}
                  >
                    Done
                  </Button>
                </div>
              </DialogFooter>
            </div>
          ) : (
            <form onSubmit={(e) => void handleInvite(e)} className="min-w-0 space-y-4">
              {error && <Notice tone="bad">{error}</Notice>}
              <div className="space-y-1.5">
                <Label htmlFor="invite-email">Email</Label>
                <Input
                  id="invite-email"
                  type="email"
                  required
                  value={inviteEmail}
                  onChange={(e) => setInviteEmail(e.target.value)}
                  placeholder="teammate@company.com"
                />
              </div>

              <div className="space-y-1.5">
                <Label htmlFor="invite-role-select">Role</Label>
                <div className="grid gap-1.5">
                  {ROLE_OPTIONS.map((opt) => {
                    const selected = inviteRole === opt.id;
                    const disabled = opt.id === "owner" && !isOwner;
                    const IconComp = opt.icon;
                    return (
                      <Button
                        key={opt.id}
                        id={`invite-role-${opt.id}`}
                        type="button"
                        variant={selected ? "outline" : "ghost"}
                        disabled={disabled}
                        onClick={() => setInviteRole(opt.id)}
                        className={`h-auto w-full justify-start gap-2.5 border px-3 py-2.5 text-left font-normal ${
                          selected
                            ? "border-primary border-l-4 border-l-primary bg-primary/5 hover:bg-primary/10"
                            : "border-border bg-background hover:border-foreground"
                        }`}
                      >
                        <IconComp
                          size={14}
                          aria-hidden="true"
                          className={
                            selected
                              ? "shrink-0 text-primary"
                              : "shrink-0 text-muted-foreground"
                          }
                        />
                        <div className="min-w-0 flex-1">
                          <p className="text-xs font-semibold text-foreground">
                            {opt.label}
                          </p>
                          <p className="truncate text-[11px] text-muted-foreground">
                            {disabled ? "Owner only" : opt.summary}
                          </p>
                        </div>
                      </Button>
                    );
                  })}
                </div>
              </div>

              <DialogFooter>
                <Button
                  type="button"
                  variant="outline"
                  onClick={() => setInviteOpen(false)}
                >
                  Cancel
                </Button>
                <Button
                  id="invite-submit"
                  type="submit"
                  variant="default"
                  disabled={busy || !inviteEmail.trim()}
                >
                  {busy ? "Sending…" : "Send invite"}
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
              {busy ? "Removing…" : "Remove"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  );
}
