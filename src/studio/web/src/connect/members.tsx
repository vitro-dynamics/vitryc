import { useState } from "react";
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
import type { Member } from "../client/types";
import { Notice } from "../shared/ui";
import { useWorkspace } from "../workspace/context";

export function Members() {
  const { api } = useWorkspace();
  const [members, setMembers] = useState<Member[] | null>(null);
  const [actor, setActor] = useState("");
  const [role, setRole] = useState("viewer");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [key, setKey] = useState("");
  const [confirm, setConfirm] = useState("");

  async function update(op: "list" | "add" | "remove") {
    if (busy) return;
    setError("");
    setBusy(true);
    try {
      if (op === "add") setKey((await api.issue(actor, role)).token);
      if (op === "remove") await api.remove(confirm);
      setMembers((await api.members()).members);
    } catch {
      setError(
        "Could not confirm access. Refresh the list before retrying. If a token was lost, remove that membership first.",
      );
    } finally {
      setBusy(false);
      setConfirm("");
    }
  }

  return (
    <Card>
      <CardHeader className="flex flex-row flex-wrap items-center justify-between gap-3 border-b border-border pb-4">
        <div className="space-y-1">
          <CardTitle>Project access</CardTitle>
          <CardDescription>
            Issue or revoke local workspace access tokens for this self-hosted instance.
          </CardDescription>
        </div>
        <Button
          type="button"
          variant="outline"
          disabled={busy}
          onClick={() => void update("list")}
        >
          {members ? "Refresh" : "Manage"}
        </Button>
      </CardHeader>
      <CardContent className="space-y-4 pt-5">
        {error && <Notice tone="bad">{error}</Notice>}
        {members && (
          <div className="access-list space-y-4">
            <div className="divide-y divide-border border border-border bg-background">
              {members.map((m) => (
                <div
                  key={m.id}
                  className="flex flex-wrap items-center justify-between gap-3 px-3.5 py-2.5 text-xs"
                >
                  <span>
                    <strong className="font-semibold text-foreground">{m.actor}</strong>{" "}
                    <span className="font-mono text-muted-foreground">· {m.role}</span>
                  </span>
                  {m.role !== "owner" &&
                    (m.id === confirm ? (
                      <div className="flex items-center gap-2">
                        <Button
                          type="button"
                          variant="outline"
                          disabled={busy}
                          onClick={() => setConfirm("")}
                        >
                          Cancel
                        </Button>
                        <Button
                          type="button"
                          variant="destructive"
                          disabled={busy}
                          onClick={() => void update("remove")}
                        >
                          Confirm removal
                        </Button>
                      </div>
                    ) : (
                      <Button
                        type="button"
                        variant="outline"
                        disabled={busy || !!key}
                        onClick={() => setConfirm(m.id)}
                      >
                        Remove
                      </Button>
                    ))}
                </div>
              ))}
            </div>

            {key ? (
              <div
                role="status"
                className="space-y-3 border border-primary/40 bg-primary/5 p-4 text-xs"
              >
                <p>
                  One-time token for <strong>{actor}</strong>. Store privately — it will not be
                  shown again.
                </p>
                <code className="block break-all border border-border bg-background p-2.5 font-mono text-xs">
                  {key}
                </code>
                <Button
                  type="button"
                  variant="outline"
                  onClick={() => {
                    setKey("");
                    setActor("");
                  }}
                >
                  Hide token
                </Button>
              </div>
            ) : (
              <form
                className="grid gap-4 border border-border bg-background p-4 sm:grid-cols-[minmax(0,1fr)_160px_auto] sm:items-end"
                onSubmit={(e) => {
                  e.preventDefault();
                  void update("add");
                }}
              >
                <div className="flex flex-col gap-1.5">
                  <Label htmlFor="local-member-alias">New member alias</Label>
                  <Input
                    id="local-member-alias"
                    required
                    maxLength={64}
                    pattern="[A-Za-z0-9][A-Za-z0-9_.\-]{0,63}"
                    placeholder="reviewer-02"
                    disabled={busy}
                    value={actor}
                    onChange={(e) => setActor(e.target.value)}
                  />
                </div>
                <div className="flex flex-col gap-1.5">
                  <Label htmlFor="local-member-role">Role</Label>
                  <select
                    id="local-member-role"
                    className="h-9 w-full border border-input bg-background px-3 text-sm text-foreground outline-none focus-visible:border-ring focus-visible:ring-[3px] focus-visible:ring-ring/50"
                    value={role}
                    disabled={busy}
                    onChange={(e) => setRole(e.target.value)}
                  >
                    <option value="viewer">Viewer</option>
                    <option value="reviewer">Reviewer</option>
                    <option value="writer">Writer</option>
                  </select>
                </div>
                <Button type="submit" variant="default" disabled={busy || !actor}>
                  Issue token
                </Button>
              </form>
            )}
          </div>
        )}
      </CardContent>
    </Card>
  );
}
