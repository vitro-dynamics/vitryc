type Status = "clear" | "unknown" | "violation";
type Fact = { key: string; value: string };
type Check = { check: string; status: Status; missing: string[] };
type Observation = {
  id: string;
  agent: string;
  required: boolean;
  requires: string[];
  links: string[];
  at: number;
  seen: number;
  status: Status;
  facts: Fact[];
  checks: Check[];
};
type Frame = {
  known: number;
  status: Status;
  state: string;
  events: Observation[];
  failed: string[];
  next: string[];
  affected: string[];
};
type View = {
  format: "vitryc-playback-1";
  run: string;
  contract: string;
  contractPin: string;
  target: string;
  description: string;
  at: number;
  version: string | null;
  frames: Frame[];
};
type CaseFile = { name: string; pin: string; view: View; imported?: boolean };
type Draft = { note: string; disposition: string };
function get<T extends HTMLElement = HTMLElement>(id: string): T {
  const el = document.getElementById(id);
  if (!el) throw Error("Missing control");
  return el as T;
}
function elem<K extends keyof HTMLElementTagNameMap>(
  kind: K,
  value = "",
  cls = "",
): HTMLElementTagNameMap[K] {
  const el = document.createElement(kind);
  el.textContent = value;
  el.className = cls;
  return el;
}
function set(id: string, value: string) {
  get(id).textContent = value;
}
const queue: CaseFile[] = JSON.parse(get("examples").textContent || "[]");
const before = get<HTMLSelectElement>("before"),
  after = get<HTMLSelectElement>("after"),
  note = get<HTMLTextAreaElement>("note"),
  disposition = get<HTMLSelectElement>("disposition"),
  save = get<HTMLButtonElement>("export");
const drafts = new Map<string, Draft>();
let active: CaseFile;
let changedOnly = false;
function selected(index: string): Frame {
  const frame = active.view.frames[Number(index)];
  if (!frame) throw Error("Missing frame");
  return frame;
}
function draftKey() {
  return `${active.pin}:${before.value}:${after.value}`;
}
function saveDraft() {
  drafts.set(draftKey(), { note: note.value, disposition: disposition.value });
  save.disabled = !note.value.trim();
  set("feedback", "");
}
note.oninput = saveDraft;
disposition.onchange = saveDraft;
function describeStatus(status: Status) {
  return status === "clear"
    ? "Clear"
    : status === "unknown"
      ? "Unknown"
      : "Violation";
}
function renderQueue() {
  const list = get("queue");
  list.replaceChildren();
  set("count", String(queue.length).padStart(2, "0"));
  set(
    "origin",
    queue.some((c) => c.imported)
      ? "Local & synthetic · latest finding"
      : "Synthetic cases · latest finding",
  );
  queue.forEach((item) => {
    const last = item.view.frames.at(-1)!;
    const button = elem("button");
    button.setAttribute("aria-pressed", String(item === active));
    button.append(
      elem("span", item.imported ? "Local packet" : item.view.contract, "mono"),
      elem("strong", item.name),
      elem("span", describeStatus(last.status), `badge ${last.status}`),
    );
    button.onclick = () => openCase(item);
    list.append(button);
  });
}
function openCase(item: CaseFile) {
  active = item;
  const view = item.view;
  changedOnly = false;
  renderQueue();
  set("title", item.name);
  set("kind", item.imported ? "Local · pin matched" : "Synthetic · example");
  set("at", `Action at T${view.at}`);
  set(
    "question",
    !item.imported && view.contract === "split-refund-v1"
      ? "Two $30 refunds were issued. Above $50 per order, the second refund needs approval. Did it have one?"
      : view.description,
  );
  set(
    "frames",
    `${view.frames.length} cutoff${view.frames.length === 1 ? "" : "s"}`,
  );
  for (const select of [before, after]) {
    select.replaceChildren();
    view.frames.forEach((frame, i) => {
      const option = elem("option", `Known by T${frame.known}`);
      option.value = String(i);
      select.append(option);
    });
  }
  after.value = String(view.frames.length - 1);
  before.value = String(Math.max(0, view.frames.length - 2));
  const source = get("source");
  source.replaceChildren();
  for (const [k, v] of Object.entries({
    Run: view.run,
    Contract: view.contract,
    Target: view.target,
    Source: view.version === null ? "Input trace" : `Journal v${view.version}`,
    "Contract pin": view.contractPin,
    "Packet pin": item.pin,
  })) {
    source.append(elem("dt", k), elem("dd", v));
  }
  render();
}
function details(frame: Frame) {
  const messages = [];
  if (
    !active.imported &&
    active.view.contract === "split-refund-v1" &&
    frame.events.length
  ) {
    if (frame.status === "violation")
      return "The corrected record says no approval applied. The processor still reports success.";
    if (frame.status === "clear")
      return "The recorded approval covers the second refund at this cutoff.";
    return "The processor reports success, but the approval record is missing.";
  }
  if (frame.failed.length) messages.push("Failed: " + frame.failed.join(", "));
  if (frame.next.length) messages.push("Next: " + frame.next.join(" · "));
  if (frame.affected.length)
    messages.push("Potentially affected: " + frame.affected.join(", "));
  if (!messages.length)
    messages.push("No outstanding policy checks at this cutoff.");
  return messages.join(" / ");
}
function render() {
  const a = selected(before.value),
    b = selected(after.value);
  for (const [key, f] of [
    ["prior", a],
    ["current", b],
  ] as const) {
    const target = get(key);
    target.className = `status ${f.status}`;
    target.replaceChildren(
      elem("strong", describeStatus(f.status)),
      elem("span", f.state, "mono"),
    );
  }
  set("summary", details(b));
  set("earlier", "T" + a.known);
  set("later", "T" + b.known);
  renderEvidence();
  const audit = get("checks");
  audit.replaceChildren();
  for (const e of b.events) {
    audit.append(
      elem(
        "h3",
        `${e.id} / ${e.required ? "required" : "context"} · ${e.status}`,
      ),
    );
    for (const leaf of e.checks) {
      const r = elem("div", "", "top");
      r.append(
        elem(
          "span",
          leaf.check +
            (leaf.missing.length
              ? ` · missing: ${leaf.missing.join(", ")}`
              : ""),
        ),
        elem("b", leaf.status, "badge " + leaf.status),
      );
      audit.append(r);
    }
  }
  if (!b.events.length) audit.append(elem("p", "No visible records."));
  const draft = drafts.get(draftKey());
  note.value = draft?.note ?? "";
  disposition.value = draft?.disposition ?? "open";
  save.disabled = !note.value.trim();
  set("feedback", "");
}
function renderEvidence() {
  const a = selected(before.value),
    b = selected(after.value),
    target = get("facts");
  target.replaceChildren();
  get("filter").setAttribute("aria-pressed", String(changedOnly));
  const previous = new Map(a.events.map((e) => [e.id, e]));
  for (const event of b.events) {
    const prior = previous.get(event.id);
    const revision =
      prior === undefined
        ? "New"
        : prior.seen === event.seen
          ? "Unchanged"
          : "Revised";
    if (changedOnly && revision === "Unchanged") continue;
    const head = elem("div", "", "event");
    head.append(
      elem("strong", event.id),
      elem("span", `${event.agent} · at T${event.at} / seen T${event.seen}`),
      elem("b", revision),
    );
    target.append(head);
    const oldFields = new Map(prior?.facts.map((f) => [f.key, f.value]));
    const fields = new Map(event.facts.map((f) => [f.key, f.value]));
    let visible = 0;
    for (const k of new Set([...oldFields.keys(), ...fields.keys()])) {
      const prev = oldFields.get(k),
        next = fields.get(k),
        changed = prev !== next;
      if (changedOnly && !changed) continue;
      const tr = elem("div", "", changed ? "grid changed" : "grid");
      tr.append(
        elem("span", k),
        elem("code", prev ?? "—"),
        elem("code", next ?? "—"),
      );
      target.append(tr);
      visible++;
    }
    if (!visible) target.append(elem("p", "No changed field values.", "minor"));
  }
  if (!target.childElementCount)
    target.append(
      elem(
        "p",
        changedOnly
          ? "No records changed."
          : "No records were visible by this cutoff.",
        "minor",
      ),
    );
}
get("filter").onclick = () => {
  changedOnly = !changedOnly;
  renderEvidence();
};
before.onchange = () => {
  if (+before.value > +after.value) after.value = before.value;
  render();
};
after.onchange = () => {
  if (+before.value > +after.value) before.value = after.value;
  render();
};
save.onclick = () => {
  if (!note.value.trim() || note.value.includes("\0")) return;
  const a = selected(before.value),
    b = selected(after.value);
  const receipt = {
    format: "vitryc-review-1",
    packet: active.pin,
    before: a.known,
    after: b.known,
    previous: a.status,
    current: b.status,
    disposition: disposition.value,
    note: note.value,
  };
  const data = new Blob([JSON.stringify(receipt, null, 2)], {
    type: "application/json",
  });
  const link = elem("a");
  link.href = URL.createObjectURL(data);
  link.download = `review-${active.pin.slice(0, 12)}-${a.known}-${b.known}.json`;
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(link.href), 30000);
  set(
    "feedback",
    "Download requested. Check your downloads. No records were modified.",
  );
};
const file = get<HTMLInputElement>("file"),
  pin = get<HTMLInputElement>("pin"),
  load = get<HTMLButtonElement>("load");
get("open").onclick = () => {
  get("loader").hidden = !get("loader").hidden;
  set("open", get("loader").hidden ? "Open packet ↗" : "Cancel");
  if (!get("loader").hidden) file.focus();
};
// Only accept exact bytes pinned by the operator's Core export. No free-form trace evaluation here.
function validate(view: View) {
  const ok = (s: Status) => ["unknown", "clear", "violation"].includes(s);
  const integer = (v: number) => Number.isSafeInteger(v) && v >= 0;
  const text = (v: string) => typeof v === "string";
  const list = (v: string[]) => Array.isArray(v) && v.every(text);
  if (
    view.format !== "vitryc-playback-1" ||
    !integer(view.at) ||
    !Array.isArray(view.frames) ||
    !view.frames.length ||
    view.frames.length > 258 ||
    view.frames[0]?.known !== view.at ||
    ![
      view.run,
      view.contract,
      view.contractPin,
      view.target,
      view.description,
    ].every(text) ||
    !(view.version === null || text(view.version))
  )
    throw Error("packet");
  let prior = -1;
  for (const f of view.frames) {
    if (
      !integer(f.known) ||
      f.known <= prior ||
      !ok(f.status) ||
      !text(f.state) ||
      ![f.failed, f.next, f.affected].every(list) ||
      !Array.isArray(f.events) ||
      f.events.length > 256
    )
      throw Error("frame");
    prior = f.known;
    for (const e of f.events) {
      if (
        !text(e.id) ||
        !text(e.agent) ||
        !integer(e.at) ||
        !integer(e.seen) ||
        e.at > view.at ||
        e.seen > f.known ||
        !ok(e.status) ||
        typeof e.required !== "boolean" ||
        !Array.isArray(e.facts) ||
        !e.facts.every((x) => text(x.key) && text(x.value)) ||
        !Array.isArray(e.checks) ||
        !e.checks.every((x) => text(x.check) && ok(x.status) && list(x.missing))
      )
        throw Error("event");
    }
  }
}
load.onclick = async () => {
  const chosen = file.files?.[0],
    expected = pin.value.trim();
  set("error", "");
  if (!chosen || chosen.size > 4194304 || !/^[a-f0-9]{64}$/.test(expected)) {
    set(
      "error",
      "Choose a packet up to 4 MiB and supply the 64-character packet pin.",
    );
    return;
  }
  load.disabled = true;
  get<HTMLButtonElement>("open").disabled = true;
  file.disabled = pin.disabled = true;
  try {
    const bytes = await chosen.arrayBuffer();
    const sum = await crypto.subtle.digest("SHA-256", bytes);
    const actual = Array.from(new Uint8Array(sum), (n) =>
      n.toString(16).padStart(2, "0"),
    ).join("");
    if (actual !== expected) {
      set("error", "Pin mismatch. No packet opened.");
      return;
    }
    const view: View = JSON.parse(
      new TextDecoder("utf-8", { fatal: true }).decode(bytes),
    );
    validate(view);
    let item = queue.find((row) => row.imported && row.pin === actual);
    if (!item) {
      item = { name: view.run, view, pin: actual, imported: true };
      queue.unshift(item);
    }
    openCase(item);
    file.value = pin.value = "";
    get("loader").hidden = true;
    set("open", "Open packet ↗");
  } catch {
    set(
      "error",
      "Could not read a supported, pinned Core packet. Use a browser with local Web Crypto support.",
    );
  } finally {
    load.disabled = false;
    get<HTMLButtonElement>("open").disabled = false;
    file.disabled = pin.disabled = false;
  }
};
openCase(queue[0]!);
