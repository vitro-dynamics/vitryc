import { CheckCircle2, Mail, UserCheck, XCircle } from "lucide-react";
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
import { tour } from "../client/api";
import { useWorkspace } from "../workspace/context";

type TeamMember = {
  id: string;
  email: string;
  name: string;
  role: string;
};

type Assignment = {
  id: string;
  targetType: string;
  targetId: string;
  targetTitle: string;
  assigneeEmail: string;
  assigneeName: string;
  assignedBy: string;
  status: string;
  note: string;
  emailSent: boolean;
  createdAt: string;
  updatedAt: string;
};

/**
 * Reusable Teammate Verification Assignment card used on both Case detail
 * and DevTools Execution detail so teams can route findings to a colleague
 * for independent review and sign-off via Resend email + Postgres tracking.
 */
export function VerifyAssignCard({
  targetType,
  targetId,
  targetTitle,
}: {
  targetType: "case" | "run";
  targetId: string;
  targetTitle: string;
}) {
  const { api, project, can, notify } = useWorkspace();
  const [members, setMembers] = useState<TeamMember[]>([]);
  const [assignments, setAssignments] = useState<Assignment[]>([]);
  const [selectedEmail, setSelectedEmail] = useState("");
  const [customEmail, setCustomEmail] = useState("");
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (tour || !api.isCookieSession) return;
    let alive = true;
    void (async () => {
      try {
        const [teamRes, assignRes] = await Promise.all([
          fetch("/api/auth/graphql", {
            method: "POST",
            credentials: "same-origin",
            headers: { "Content-Type": "application/json", Accept: "application/json" },
            body: JSON.stringify({
              query: `query Team($org: String) {
                organizationTeam(organization: $org) {
                  members { id email name role }
                }
              }`,
              variables: { org: project.id },
            }),
          })
            .then((r) => (r.ok ? r.json() : null))
            .catch(() => null),
          api.verificationAssignments(targetType, targetId).catch(() => []),
        ]);
        if (!alive) return;
        const list =
          (teamRes as { data?: { organizationTeam?: { members?: TeamMember[] } } } | null)
            ?.data?.organizationTeam?.members ?? [];
        setMembers(list);
        if (list[0]?.email) setSelectedEmail((prev) => prev || list[0]!.email);
        setAssignments(assignRes as Assignment[]);
      } catch {
        // Non-fatal in tour or offline mode.
      }
    })();
    return () => {
      alive = false;
    };
  }, [api, project.id, targetId, targetType]);

  if (tour || !can.review) return null;

  const effectiveEmail =
    selectedEmail === "__custom__" ? customEmail.trim() : selectedEmail.trim();
  const selectedMember = members.find((m) => m.email === effectiveEmail);

  async function handleAssign(e: FormEvent) {
    e.preventDefault();
    if (!effectiveEmail || busy) return;
    setBusy(true);
    try {
      const created = (await api.assignVerification({
        targetType,
        targetId,
        targetTitle,
        assigneeEmail: effectiveEmail,
        ...(selectedMember?.name ? { assigneeName: selectedMember.name } : {}),
        ...(note.trim() ? { note: note.trim() } : {}),
      })) as Assignment;
      setAssignments((prev) => [created, ...prev]);
      setNote("");
      notify(
        created.emailSent
          ? `Assigned to ${created.assigneeName} and sent verification email.`
          : `Assigned to ${created.assigneeName} for verification.`,
      );
    } catch (err) {
      notify(err instanceof Error ? err.message : "Could not assign verification.");
    } finally {
      setBusy(false);
    }
  }

  async function handleStatus(id: string, status: "verified" | "rejected") {
    if (busy) return;
    setBusy(true);
    try {
      const updated = (await api.updateVerificationStatus(id, status)) as Assignment;
      setAssignments((prev) => prev.map((a) => (a.id === id ? updated : a)));
      notify(
        status === "verified"
          ? "Verification marked as verified."
          : "Verification flagged as needing changes.",
      );
    } catch (err) {
      notify(err instanceof Error ? err.message : "Could not update verification status.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card>
      <CardHeader className="border-b border-border pb-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="space-y-1">
            <CardTitle className="flex items-center gap-2 text-sm">
              <UserCheck size={15} className="text-primary" aria-hidden="true" />
              Team verification review
            </CardTitle>
            <CardDescription>
              Assign this {targetType === "run" ? "execution" : "case"} to a teammate for a second-pair-of-eyes sign-off.
            </CardDescription>
          </div>
          {assignments.length > 0 ? (
            <UiBadge
              variant={
                assignments[0]!.status === "verified"
                  ? "clear"
                  : assignments[0]!.status === "rejected"
                    ? "violation"
                    : "default"
              }
            >
              {assignments[0]!.status}
            </UiBadge>
          ) : null}
        </div>
      </CardHeader>
      <CardContent className="space-y-4 pt-4">
        <form onSubmit={(e) => void handleAssign(e)} className="grid gap-3 sm:grid-cols-[minmax(0,1fr)_minmax(0,1.2fr)_auto] sm:items-end">
          <div className="space-y-1.5">
            <Label>Assignee</Label>
            {members.length > 0 ? (
              <Select
                value={selectedEmail || "__custom__"}
                onValueChange={(v) => setSelectedEmail(v)}
              >
                <SelectTrigger className="w-full text-xs">
                  <SelectValue placeholder="Choose teammate" />
                </SelectTrigger>
                <SelectContent>
                  {members.map((m) => (
                    <SelectItem key={m.id} value={m.email}>
                      {m.name || m.email} ({m.role})
                    </SelectItem>
                  ))}
                  <SelectItem value="__custom__">Enter email address…</SelectItem>
                </SelectContent>
              </Select>
            ) : (
              <Input
                type="email"
                value={customEmail}
                onChange={(e) => {
                  setSelectedEmail("__custom__");
                  setCustomEmail(e.target.value);
                }}
                placeholder="teammate@company.com"
              />
            )}
          </div>

          {selectedEmail === "__custom__" && members.length > 0 ? (
            <div className="space-y-1.5">
              <Label htmlFor={`verify-email-${targetId}`}>Teammate email</Label>
              <Input
                id={`verify-email-${targetId}`}
                type="email"
                value={customEmail}
                onChange={(e) => setCustomEmail(e.target.value)}
                placeholder="teammate@company.com"
              />
            </div>
          ) : (
            <div className="space-y-1.5">
              <Label htmlFor={`verify-note-${targetId}`}>Verification note (optional)</Label>
              <Input
                id={`verify-note-${targetId}`}
                value={note}
                onChange={(e) => setNote(e.target.value)}
                placeholder="e.g. Confirm fork resolves policy violation"
              />
            </div>
          )}

          <Button type="submit" variant="default" disabled={busy || !effectiveEmail}>
            <Mail size={14} aria-hidden="true" />
            {busy ? "Assigning…" : "Assign review"}
          </Button>
        </form>

        {assignments.length > 0 ? (
          <div className="space-y-2 border-t border-border pt-3">
            {assignments.slice(0, 4).map((a) => (
              <div
                key={a.id}
                className="flex flex-wrap items-center justify-between gap-2 border border-border bg-background px-3 py-2.5 text-xs"
              >
                <div className="min-w-0 space-y-0.5">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-semibold text-foreground">{a.assigneeName}</span>
                    <span className="font-mono text-[11px] text-muted-foreground">
                      {a.assigneeEmail}
                    </span>
                    <UiBadge
                      variant={
                        a.status === "verified"
                          ? "clear"
                          : a.status === "rejected"
                            ? "violation"
                            : "default"
                      }
                    >
                      {a.status}
                    </UiBadge>
                    {a.emailSent ? (
                      <span className="font-mono text-[10px] text-muted-foreground">
                        email sent
                      </span>
                    ) : null}
                  </div>
                  {a.note ? (
                    <p className="text-muted-foreground">{a.note}</p>
                  ) : null}
                </div>
                {a.status === "pending" ? (
                  <div className="flex items-center gap-1.5">
                    <Button
                      type="button"
                      variant="outline"
                      size="xs"
                      disabled={busy}
                      onClick={() => void handleStatus(a.id, "verified")}
                    >
                      <CheckCircle2 size={12} className="text-primary" aria-hidden="true" />
                      Verify
                    </Button>
                    <Button
                      type="button"
                      variant="ghost"
                      size="xs"
                      disabled={busy}
                      onClick={() => void handleStatus(a.id, "rejected")}
                      className="text-destructive hover:bg-destructive/10 hover:text-destructive"
                    >
                      <XCircle size={12} aria-hidden="true" />
                      Flag
                    </Button>
                  </div>
                ) : null}
              </div>
            ))}
          </div>
        ) : null}
      </CardContent>
    </Card>
  );
}
