type Subject = {
  domain: string;
  evidence: string;
  question: string;
  answer: string;
  reading: string | null;
  basis: string;
  reason: string;
  pairCorrect: number;
};
type Rate = { count: number; of: number };
type Result = {
  passed: string[];
  cases: Subject[];
  shadow: {
    arms: { vitryc: Record<string, Rate>; sql: Record<string, Rate> };
    gates: Record<string, boolean>;
    decision: string;
    vitryc_vs_sql: { same_finding: number; evaluated: number };
  };
};
function el<T extends HTMLElement = HTMLElement>(id: string): T {
  const x = document.getElementById(id);
  if (!x) throw Error(id);
  return x as T;
}
const results: Result = JSON.parse(el("fixtures").textContent!);
const names: Record<string, string> = {
  entity: "Badge custody",
  time: "Time windows",
  planning: "Prerequisites",
  missing: "Missing fields",
  software: "Build rules",
};
const subjects = el<HTMLSelectElement>("subject"),
  reviewOnly = el<HTMLInputElement>("review");
const pending = results.cases.filter((c) => c.reading === null);
let active = pending[0]?.domain ?? "entity";
const total = results.cases.length;
const mode = el<HTMLSelectElement>("mode");
function points(c: Subject): number {
  if (c.reading === null) return mode.value === "hybrid" ? c.pairCorrect : 0;
  return c.answer === c.reading ? 2 : 0;
}
function score(cases: Subject[]): number {
  return cases.reduce((n, c) => n + points(c), 0);
}
function show() {
  const c = results.cases[Number(subjects.value)];
  if (!c) return;
  el("tag").textContent =
    c.reading === null
      ? mode.value === "hybrid"
        ? "Qwen fallback · archived"
        : "Needs review"
      : "Computed from text";
  el("question").textContent = c.question.replace("{}", "_____");
  el("source").textContent = c.evidence;
  el("finding").textContent =
    c.reading === null
      ? mode.value === "hybrid"
        ? `No computed value. Claim checks: ${c.reason}.`
        : "No supported reading. Confirm the relevant fields before deciding."
      : `${c.reading} · ${c.basis}`;
  el<HTMLDetailsElement>("compare").open = false;
  el("reference").textContent =
    `Reference: ${c.answer}. ${c.reading === null ? "The interpreter withheld this subject." : c.reading === c.answer ? "Matches." : "Does not match."}`;
  el("reason").textContent =
    `Qwen3-4B, tested on each claim separately: ${c.reason}. Not used to fill in the blank.`;
}
function draw() {
  const assisted = mode.value === "hybrid";
  el("score").textContent =
    `${score(results.cases)} of ${2 * total} claims correct. ${pending.length * 2} ${assisted ? "checked by Qwen after the interpreter withheld them." : "withheld for human review."} Select a group to inspect its evidence.`;
  const group = el("groups");
  group.replaceChildren();
  subjects.replaceChildren();
  if (reviewOnly.checked && !pending.some((c) => c.domain === active))
    active = pending[0]?.domain ?? active;
  for (const [key, name] of Object.entries(names)) {
    const cases = results.cases.filter((c) => c.domain === key);
    const button = document.createElement("button");
    button.textContent = name;
    const b = document.createElement("b");
    b.textContent = `${score(cases)} / ${cases.length * 2}`;
    const span = document.createElement("span");
    const passed = assisted
      ? score(cases) === 2 * cases.length
      : results.passed.includes(key);
    button.dataset.complete = String(passed);
    span.textContent = passed
      ? assisted
        ? `${cases.filter((c) => c.reading === null).length * 2} via Qwen`
        : "Passed"
      : "Review";
    button.append(b, span);
    button.disabled =
      reviewOnly.checked && !cases.some((c) => c.reading === null);
    button.setAttribute("aria-pressed", String(key === active));
    button.onclick = () => {
      active = key;
      draw();
    };
    group.append(button);
  }
  results.cases.forEach((c, i) => {
    if (c.domain !== active || (reviewOnly.checked && c.reading !== null))
      return;
    const item = document.createElement("option");
    item.value = String(i);
    item.textContent = `${String(i + 1).padStart(2, "0")} · ${c.reading === null ? "Review" : "Answered"}`;
    subjects.append(item);
  });
  subjects.selectedIndex = 0;
  show();
}
mode.onchange = draw;
subjects.onchange = show;
reviewOnly.onchange = draw;
reviewOnly.disabled = !pending.length;
draw();
function line(id: string, label: string, value: string) {
  const row = document.createElement("div");
  row.className = "line";
  row.textContent = label;
  const stat = document.createElement("span");
  stat.textContent = value;
  row.append(stat);
  el(id).append(row);
}
const { arms, gates, decision, vitryc_vs_sql: pair } = results.shadow;
el("outcome").textContent =
  `${decision.toUpperCase()} · Vitryc and SQL agreed on ${pair.same_finding} of ${pair.evaluated} evaluated cases. Agreement does not establish correctness.`;
for (const [k, label] of Object.entries({
  decided: "Decisions / registered",
  correct: "Correct / adjudicated",
  missed_violations: "Missed violations",
  false_flags: "False flags",
  unsupported_clears: "Unsupported clears",
})) {
  const fmt = (r: Rate) => `${r.count}/${r.of}`;
  line(
    "metrics",
    label,
    `Vitryc ${fmt(arms.vitryc[k]!)}  ·  SQL ${fmt(arms.sql[k]!)}`,
  );
}
for (const [key, ok] of Object.entries(gates))
  line("gates", key.replaceAll("_", " "), ok ? "Passed" : "Not met");
