import type { FormEvent } from "react";
import { noteLength, noteReady, type Draft } from "./drafts";
import { clock, plural } from "../shared/format";
import type { Detail, Disposition } from "../client/types";
import { Decision, Notice, Time } from "../shared/ui";
import { useWorkspace } from "../workspace/context";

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
    <section className="panel notes">
      <header>
        <h2>Review notes</h2>
        <span className="mono">{reviews.length}</span>
      </header>
      {can.review ? (
        <Composer id={id} detail={detail} draft={draft} />
      ) : (
        <p className="minor inset">
          Your {project.role} role can read notes. Ask a project owner for
          reviewer access to add one.
        </p>
      )}
      {reviews.length ? (
        <ol className="thread">
          {reviews.map((review) => (
            <li key={review.version}>
              <p>
                <span className="avatar" aria-hidden="true">
                  {review.actor.slice(0, 2)}
                </span>
                <b>{review.actor}</b>
                <Time stamp={review.created} />
              </p>
              <blockquote>{review.note}</blockquote>
              <p className="mono">
                <Decision value={review.disposition} />
                <span>#{review.version}</span>
                {review.before !== null && review.after !== null && (
                  <span>
                    {clock(review.before)} → {clock(review.after)}
                  </span>
                )}
              </p>
            </li>
          ))}
        </ol>
      ) : (
        <p className="minor inset">No notes yet.</p>
      )}
    </section>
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
    <form className="composer" onSubmit={(event) => void send(event)}>
      <label htmlFor="note">Add a note</label>
      <textarea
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
      <div className="between minor" id="note-help">
        <span>
          {draft.before === null
            ? "Covers the whole run"
            : `Covers ${clock(draft.before)} → ${clock(draft.after ?? draft.before)}`}
        </span>
        <span className={length > 2000 ? "problem" : ""}>{length}/2000</span>
      </div>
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
      {stale && (
        <Notice
          action={
            <button
              type="button"
              className="button"
              onClick={() => drafts.edit(id, detail, { base: version })}
            >
              I’ve read the update
            </button>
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
            <div className="actions">
              <button className="button primary">Retry same note</button>
              <button
                type="button"
                className="button"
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
              </button>
            </div>
          }
        >
          <b>Not confirmed.</b> {draft.error} Your note may already be saved.
          Retrying won’t add it twice.
        </Notice>
      ) : (
        <>
          {draft.error && !stale && <Notice tone="bad">{draft.error}</Notice>}
          <button
            className="button primary wide"
            disabled={locked || stale || !noteReady(draft.note)}
          >
            {draft.phase === "sending"
              ? "Saving…"
              : {
                  open: "Save note",
                  escalate: "Save and escalate",
                  resolved: "Save and resolve",
                }[draft.disposition ?? disposition]}
          </button>
        </>
      )}
      <p className="minor">
        Saved under your name and visible to this project. A note never changes
        the finding or approves an action.
      </p>
    </form>
  );
}
