import type { FormEvent } from "react";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import type { Detail, Disposition } from "../client/types";
import { plural } from "../shared/format";
import { Decision, Notice, Time } from "../shared/ui";
import { useWorkspace } from "../workspace/context";
import { noteLength, noteReady, type Draft } from "./drafts";

export function Notes({
  id,
  detail,
  draft,
}: {
  id: string;
  detail: Detail;
  draft: Draft;
}) {
  const { can, project } = useWorkspace();
  const reviews = [...detail.reviews].sort((a, b) => b.version - a.version);
  return (
    <Card className="notes gap-0 py-0">
      <CardHeader className="flex flex-row items-center justify-between border-b border-border px-5 py-4">
        <CardTitle className="text-base">Review notes</CardTitle>
        <span className="font-mono text-xs text-muted-foreground">{reviews.length}</span>
      </CardHeader>
      <CardContent className="space-y-4 p-5">
        {can.review ? (
          <Composer id={id} detail={detail} draft={draft} />
        ) : (
          <p className="text-xs text-muted-foreground">
            Your {project.role} role can read notes. Ask a project owner for
            reviewer access to add one.
          </p>
        )}
        {reviews.length ? (
          <ol className="thread space-y-3 border-t border-border pt-4">
            {reviews.map((review) => (
              <li key={review.version} className="space-y-1.5 border border-border bg-background p-3">
                <p className="flex items-center gap-2 text-xs">
                  <span className="avatar" aria-hidden="true">
                    {review.actor.slice(0, 2)}
                  </span>
                  <b className="font-semibold text-foreground">{review.actor}</b>
                  <span className="ml-auto text-[11px] text-muted-foreground">
                    <Time stamp={review.created} />
                  </span>
                </p>
                <blockquote className="text-xs leading-relaxed text-foreground">
                  {review.note}
                </blockquote>
                <p className="flex flex-wrap items-center gap-2 font-mono text-[11px] text-muted-foreground">
                  <Decision value={review.disposition} />
                  <span>#{review.version}</span>
                  {review.before !== null && review.after !== null && (
                    <span>
                      T{review.before} → T{review.after}
                    </span>
                  )}
                </p>
              </li>
            ))}
          </ol>
        ) : (
          <p className="text-xs text-muted-foreground">No notes yet.</p>
        )}
      </CardContent>
    </Card>
  );
}

function Composer({
  id,
  detail,
  draft,
}: {
  id: string;
  detail: Detail;
  draft: Draft;
}) {
  const { api, drafts, notify, sync } = useWorkspace();
  const { version, disposition } = detail.item;
  const missed = draft.base === null ? 0 : version - draft.base;
  const stale = missed > 0 && draft.phase === "editing";
  const locked = draft.phase !== "editing" || missed < 0;
  const length = noteLength(draft.note);
  const send = async (event?: FormEvent) => {
    event?.preventDefault();
    if (stale || missed < 0) return;
    const stored = await drafts.send(id, detail, api);
    if (stored !== null) notify(`Note #${stored} saved.`);
    // Refresh after a failure too: a conflict needs the newer notes on screen.
    sync();
  };
  return (
    <form className="composer space-y-3" onSubmit={(event) => void send(event)}>
      <div className="space-y-1.5">
        <Label htmlFor="note">Add a note</Label>
        <Textarea
          id="note"
          rows={4}
          value={draft.note}
          readOnly={locked}
          placeholder="What did you check, and what should happen next?"
          aria-describedby="note-help"
          onChange={(event) =>
            drafts.edit(id, detail, { note: event.target.value })
          }
        />
        <div className="flex items-center justify-between font-mono text-[11px] text-muted-foreground" id="note-help">
          <span>
            {draft.before === null
              ? "Covers the whole run"
              : `Covers T${draft.before} → T${draft.after}`}
          </span>
          <span className={length > 2000 ? "text-destructive" : ""}>{length}/2000</span>
        </div>
      </div>
      <div className="space-y-1.5">
        <p className="label">Review outcome</p>
        <fieldset className="segments" disabled={locked}>
          <legend className="sr">Disposition</legend>
          {(
            [
              ["open", "Keep open"],
              ["escalate", "Escalate"],
              ["resolved", "Resolve"],
            ] as [Disposition, string][]
          ).map(([value, label]) => (
            <label key={value}>
              <input
                type="radio"
                name="disposition"
                value={value}
                checked={(draft.disposition ?? disposition) === value}
                onChange={() => drafts.edit(id, detail, { disposition: value })}
              />
              <span>{label}</span>
            </label>
          ))}
        </fieldset>
      </div>
      {stale && (
        <Notice
          action={
            <Button
              type="button"
              variant="outline"
              onClick={() => drafts.edit(id, detail, { base: version })}
            >
              I’ve read the update
            </Button>
          }
        >
          <b>This case changed while you were writing.</b>{" "}
          {missed > 0 && `${plural(missed, "new note")} below. `}
          Your draft is safe.
        </Notice>
      )}
      {draft.phase === "uncertain" ? (
        <Notice
          tone="bad"
          action={
            <div className="flex flex-wrap gap-2">
              <Button type="submit" variant="default">
                Retry same note
              </Button>
              <Button
                type="button"
                variant="outline"
                onClick={() =>
                  drafts.put(id, {
                    ...draft,
                    phase: "editing",
                    sent: null,
                    error: "",
                  })
                }
              >
                Edit instead
              </Button>
            </div>
          }
        >
          <b>Not confirmed.</b> {draft.error} Your note may already be saved.
          Retrying won’t add it twice.
        </Notice>
      ) : (
        <>
          {draft.error && !stale && <Notice tone="bad">{draft.error}</Notice>}
          <Button
            type="submit"
            variant="default"
            className="w-full"
            disabled={locked || stale || !noteReady(draft.note)}
          >
            {draft.phase === "sending"
              ? "Saving…"
              : {
                  open: "Save note",
                  escalate: "Save and escalate",
                  resolved: "Save and resolve",
                }[draft.disposition ?? disposition]}
          </Button>
        </>
      )}
      <p className="text-[11px] leading-relaxed text-muted-foreground">
        Saved under your name and visible to this project. A note never changes
        the finding or approves an action.
      </p>
    </form>
  );
}
