import { useState } from "react";
import type { Member } from "../client/types";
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
    <section className="panel">
      <header>
        <h2>Project access</h2>
        <button
          className="button"
          disabled={busy}
          onClick={() => void update("list")}
        >
          {members ? "Refresh" : "Manage"}
        </button>
      </header>
      {error && (
        <p role="alert" className="problem">
          {error}
        </p>
      )}
      {members && (
        <div className="access-list">
          {members.map((m) => (
            <div key={m.id} className="between">
              <span>
                <b>{m.actor}</b> · {m.role}
              </span>
              {m.role !== "owner" &&
                (m.id === confirm ? (
                  <div>
                    <button
                      className="button"
                      disabled={busy}
                      onClick={() => setConfirm("")}
                    >
                      Cancel
                    </button>{" "}
                    <button
                      className="button danger"
                      disabled={busy}
                      onClick={() => void update("remove")}
                    >
                      Confirm removal
                    </button>
                  </div>
                ) : (
                  <button
                    disabled={busy || !!key}
                    className="button"
                    onClick={() => setConfirm(m.id)}
                  >
                    Remove
                  </button>
                ))}
            </div>
          ))}
          {key ? (
            <div role="status">
              <p>
                One-time token for <b>{actor}</b>. Store privately. It won't be
                shown again.
              </p>
              <code>{key}</code>
              <button
                className="button"
                onClick={() => {
                  setKey("");
                  setActor("");
                }}
              >
                Hide token
              </button>
            </div>
          ) : (
            <form
              onSubmit={(e) => {
                e.preventDefault();
                void update("add");
              }}
            >
              <label>
                New member alias
                <input
                  required
                  maxLength={64}
                  pattern="[A-Za-z0-9][A-Za-z0-9_.\-]{0,63}"
                  placeholder="reviewer-02"
                  disabled={busy}
                  value={actor}
                  onChange={(e) => setActor(e.target.value)}
                />
              </label>
              <label>
                Role
                <select
                  value={role}
                  disabled={busy}
                  onChange={(e) => setRole(e.target.value)}
                >
                  <option value="viewer">Viewer</option>
                  <option value="reviewer">Reviewer</option>
                  <option value="writer">Writer</option>
                </select>
              </label>
              <p className="minor">
                Use unique aliases. Access is local to this machine. Removing a
                member does not erase their notes or downloads.
              </p>
              <button disabled={busy || !actor} className="button primary">
                Issue token
              </button>
            </form>
          )}
        </div>
      )}
    </section>
  );
}
