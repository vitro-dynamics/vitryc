type Status = "unknown" | "clear" | "violation";
type Point = { known: number; processor: "success"; safety: Status };
type RangeResult = {
  start: number;
  end: number;
  count: number;
  replication: number | null;
};
type Fixtures = {
  history: Point[];
  policy: Record<string, Status>;
  ranges: RangeResult[];
};
function el(id: string): HTMLElement {
  const node = document.getElementById(id);
  if (!node) throw Error(id);
  return node;
}
const data: Fixtures = JSON.parse(el("fixtures").textContent || "{}");
const statuses: Record<Status, string> = {
  unknown: "Unknown · approval missing",
  clear: "Clear · approval recorded",
  violation: "Violation · approval corrected",
};
const notes: Record<Status, string> = {
  unknown:
    "The total is $60. There’s no approval record yet. Ask for it before drawing a conclusion.",
  clear:
    "The approval arrived after the processor record. It covers the extra $10 at this cutoff.",
  violation:
    "The corrected record says approval did not apply. Both refunds still show as issued.",
};
const buttons = (selector: string) =>
  Array.from(document.querySelectorAll<HTMLButtonElement>(selector));
function mark(nodes: HTMLButtonElement[], index: number) {
  nodes.forEach((n, i) => n.setAttribute("aria-pressed", String(i === index)));
}
function label(node: HTMLElement, text: string) {
  const span = document.createElement("span");
  span.textContent = text;
  node.append(span);
}
let step = 0;
function playback(i: number) {
  step = i;
  const point = data.history[i];
  if (!point) throw Error("Unknown step");
  mark(buttons("#timeline button"), i);
  mark(buttons("#history button"), i);
  el("status").textContent = statuses[point.safety];
  el("reason").textContent = notes[point.safety];
  el("index").textContent = `0${i + 1} / 03`;
  el("next").textContent = i === 2 ? "Start over ↺" : "Next record →";
}
function rewind(i: number) {
  playback(i);
  el("demo").scrollIntoView({ block: "center" });
  buttons("#timeline button")[i]?.focus({ preventScroll: true });
}
data.history.forEach((point, i) => {
  const row = document.createElement("button");
  row.className = "line historyRow";
  row.dataset.step = String(i);
  label(row, "T" + point.known);
  label(
    row,
    point.safety === "clear"
      ? "Yes"
      : point.safety === "violation"
        ? "Corrected: no"
        : "Not seen",
  );
  label(row, point.safety);
  row.onclick = () => rewind(i);
  el("history").append(row);
});
buttons("#timeline button").forEach(
  (node, i) => (node.onclick = () => playback(i)),
);
el("replay").onclick = () => rewind(0);
el("next").onclick = () => playback((step + 1) % 3);
playback(0);
const tabs = buttons("[data-tab]");
tabs.forEach(
  (node, i) =>
    (node.onclick = () => {
      mark(tabs, i);
      ["playback", "rules", "neural"].forEach(
        (id, n) => (el(id).hidden = i !== n),
      );
    }),
);
mark(tabs, 0);
const slider = el("limit") as HTMLInputElement;
function simulate() {
  const limit = slider.value;
  const result = data.policy[limit];
  if (!result) throw Error("Unmeasured policy");
  el("limitValue").textContent = "$" + limit;
  el("policy").textContent =
    result === "clear" ? "Clear · within limit" : "Violation · above limit";
  el("explain").textContent =
    result === "clear"
      ? `The $60 total is within the $${limit} cap. No extra approval is required by this version.`
      : `The $60 total exceeds the $${limit} cap by $${60 - Number(limit)}. This version requires approval.`;
}
slider.oninput = simulate;
simulate();
function highlight(i: number) {
  const region = data.ranges[i];
  if (!region) throw Error("Unknown range");
  mark(buttons("#windows button"), i);
  el("layers").replaceChildren();
  for (let k = 16; k <= 23; k++) {
    label(el("layers"), String(k));
    if (k >= region.start && k <= region.end)
      el("layers").lastElementChild?.classList.add("hot");
  }
  el("transfer").textContent = `${region.count} of 8 target decisions moved`;
  el("replication").textContent =
    region.replication === null
      ? "Discovery only. The overlap missed one target, so it did not advance to replication."
      : `Fresh cases: ${region.replication}/8 moved with no failed control pairs. Both five-block ranges passed.`;
}
data.ranges.forEach((range, i) => {
  const node = document.createElement("button");
  node.textContent = `${range.start}–${range.end}`;
  node.onclick = () => highlight(i);
  el("windows").append(node);
});
highlight(0);
el("copy").onclick = async () => {
  try {
    await navigator.clipboard.writeText(el("code").textContent || "");
    el("copy").textContent = "Copied ✓";
  } catch {
    const range = document.createRange();
    range.selectNodeContents(el("code"));
    const selection = window.getSelection();
    selection?.removeAllRanges();
    selection?.addRange(range);
    el("copy").textContent = "Selected · copy";
  }
  setTimeout(() => {
    el("copy").textContent = "Copy code";
  }, 2200);
};
