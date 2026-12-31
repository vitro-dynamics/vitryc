import { FileJson, Upload } from "lucide-react";
import { useState, type FormEvent } from "react";
import { PageHeader, PageShell, StudioTabsList } from "@/components/page-shell";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { JsonEditor } from "@/components/ui/json-editor";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Tabs, TabsTrigger } from "@/components/ui/tabs";
import { ApiError } from "../client/api";
import {
  checkCapture,
  isRequest,
  LIMIT,
  parse,
  playbackRequest,
  sampleCapture,
  starters,
} from "../client/checks";
import type { Receipt } from "../client/types";
import { Icon, Notice, Pin } from "../shared/ui";
import { useWorkspace } from "../workspace/context";
import { href } from "../workspace/hooks";

const pretty = (value: unknown) => JSON.stringify(value, null, 2);
const reason = (cause: unknown) =>
  cause instanceof Error ? cause.message : "Something went wrong.";

export function ImportView() {
  const { can, project, api, sync, notify } = useWorkspace();
  const [mode, setMode] = useState<"playback" | "capture">(
    can.playback ? "playback" : "capture",
  );
  const [text, setText] = useState({ playback: "", capture: "" });
  const [form, setForm] = useState({
    starter: api.starters[0]!,
    at: "",
    known: "",
  });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [done, setDone] = useState<Receipt | null>(null);
  const raw = text[mode];
  const write = (value: string) => {
    setText({ ...text, [mode]: value });
    setError("");
    setDone(null);
  };
  let full = false;
  if (mode === "playback" && raw.includes('"starter"'))
    try {
      full = isRequest(parse(raw));
    } catch {
      // Reported on submit.
    }

  const example = async () => {
    if (mode === "capture") return write(pretty(sampleCapture));
    setBusy(true);
    try {
      write(pretty(await api.template()));
    } catch (cause) {
      setError(reason(cause));
    } finally {
      setBusy(false);
    }
  };
  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (busy) return;
    setError("");
    setDone(null);
    let body: string;
    try {
      body =
        mode === "capture"
          ? checkCapture(raw)
          : playbackRequest(raw, form, api.starters);
    } catch (cause) {
      return setError(reason(cause));
    }
    setBusy(true);
    try {
      const receipt = await (mode === "capture"
        ? api.capture(body)
        : api.playback(body));
      setDone(receipt);
      setText((old) => ({ ...old, [mode]: "" }));
      notify("Import stored.");
      sync();
    } catch (cause) {
      const unsure = !(cause instanceof ApiError && cause.refused);
      setError(
        reason(cause) +
          (!unsure
            ? ""
            : mode === "capture"
              ? " It may already be stored. Sending the same capture again is safe."
              : " It may already be stored. Check Cases before trying again."),
      );
      if (unsure) sync();
    } finally {
      setBusy(false);
    }
  };

  const availableStarters = starters.filter(([id]) => api.starters.includes(id));

  return (
    <PageShell>
      <PageHeader
        eyebrow={`Add to ${project.name}`}
        title="Import"
        description="Upload a policy playback or captured execution JSON to evaluate and review."
        actions={
          <Button
            type="button"
            variant="outline"
            disabled={busy}
            onClick={() => void example()}
          >
            <FileJson size={14} aria-hidden="true" />
            Fill in an example
          </Button>
        }
      />

      {can.playback && (
        <Tabs
          value={mode}
          onValueChange={(next) => {
            setMode(next as "playback" | "capture");
            setError("");
            setDone(null);
          }}
          className="w-full gap-6"
        >
          <StudioTabsList label="Import type">
            <TabsTrigger value="playback">
              <FileJson size={14} aria-hidden="true" />
              Policy playback
            </TabsTrigger>
            <TabsTrigger value="capture">
              <Upload size={14} aria-hidden="true" />
              Captured run
            </TabsTrigger>
          </StudioTabsList>
        </Tabs>
      )}

      <div className="grid gap-5 lg:grid-cols-[minmax(0,1.45fr)_minmax(280px,0.85fr)] lg:items-start">
        <Card>
          <CardHeader className="border-b border-border pb-4">
            <CardTitle>
              {mode === "playback" ? "Policy playback JSON" : "Captured run JSON"}
            </CardTitle>
            <CardDescription>
              {mode === "playback"
                ? "Check a recorded trace against one of Vitryc's built-in domain policies."
                : "Store timing, status, and token counts only. Importing never executes live writes."}
            </CardDescription>
          </CardHeader>
          <CardContent className="pt-5">
            <form
              className="space-y-4"
              onSubmit={(event) => void submit(event)}
              noValidate
            >
              <JsonEditor
                key={mode}
                label={mode === "playback" ? "Trace JSON" : "Capture JSON"}
                filename={mode === "capture" ? "capture.json" : "trace.json"}
                value={raw}
                onChange={write}
                onError={setError}
                limitBytes={LIMIT}
              />

              {mode === "playback" &&
                (full ? (
                  <Notice tone="good">
                    This is a complete request. Its own policy and cutoffs will be
                    used.
                  </Notice>
                ) : (
                  <div className="fields grid gap-3 sm:grid-cols-3">
                    <div className="space-y-1.5">
                      <Label>Policy</Label>
                      <Select
                        value={form.starter}
                        onValueChange={(value) =>
                          setForm({ ...form, starter: value })
                        }
                      >
                        <SelectTrigger className="w-full text-xs">
                          <SelectValue />
                        </SelectTrigger>
                        <SelectContent>
                          {availableStarters.map(([id, label]) => (
                            <SelectItem key={id} value={id}>
                              {label}
                            </SelectItem>
                          ))}
                        </SelectContent>
                      </Select>
                    </div>
                    <div className="space-y-1.5">
                      <Label htmlFor="import-at">Action time</Label>
                      <Input
                        id="import-at"
                        inputMode="numeric"
                        value={form.at}
                        placeholder="10"
                        onChange={(event) =>
                          setForm({ ...form, at: event.target.value })
                        }
                      />
                    </div>
                    <div className="space-y-1.5">
                      <Label htmlFor="import-known">Known by</Label>
                      <Input
                        id="import-known"
                        inputMode="numeric"
                        value={form.known}
                        placeholder="15"
                        onChange={(event) =>
                          setForm({ ...form, known: event.target.value })
                        }
                      />
                    </div>
                  </div>
                ))}

              {error && <Notice tone="bad">{error}</Notice>}

              <div className="flex flex-wrap items-center gap-2">
                <Button
                  type="submit"
                  variant="default"
                  disabled={busy || !raw.trim()}
                >
                  <Icon name="import" />
                  {busy ? "Working…" : "Check and import"}
                </Button>
              </div>

              {done && (
                <Notice
                  tone="good"
                  action={
                    can.read && (
                      <Button asChild variant="outline">
                        <a href={href(project.id, "case", done.id)}>
                          Open case
                        </a>
                      </Button>
                    )
                  }
                >
                  <b>Stored.</b> Keep this pin if you need to identify the exact
                  content later.
                  <Pin value={done.pin} label="pin" />
                </Notice>
              )}
            </form>
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="border-b border-border pb-4">
            <CardTitle className="text-base">What gets stored</CardTitle>
          </CardHeader>
          <CardContent className="space-y-3 pt-5 text-xs leading-relaxed text-muted-foreground">
            {mode === "playback" ? (
              <>
                <p>
                  Studio rebuilds the finding at each cutoff from your trace.
                  Everyone who can read this project will see its facts, agent
                  names, and corrections.
                </p>
                <p>
                  <strong className="text-foreground">Action time</strong> fixes
                  when the decision was made.{" "}
                  <strong className="text-foreground">Known by</strong> is the
                  last moment to include. Both use the clock in your trace.
                </p>
              </>
            ) : (
              <>
                <p>
                  Only the run name, source, status, durations, and token counts
                  are accepted. Files with unexpected fields are refused.
                </p>
                <p>
                  Sending the same run and data twice keeps one case. The same
                  run name with different data is refused.
                </p>
              </>
            )}
            <p>Importing never runs or repeats a live action.</p>
            <div className="pt-1">
              <Button asChild variant="outline">
                <a href={href(project.id, "connect")}>
                  Send runs from Python
                  <Icon name="next" />
                </a>
              </Button>
            </div>
          </CardContent>
        </Card>
      </div>
    </PageShell>
  );
}
