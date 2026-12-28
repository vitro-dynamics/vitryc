type Finding = "clear" | "unknown" | "violation";
type Value = string | number | number[];
type Facts = Record<string, Value>;
type Leaf = [label: string, op: string, left: string, right: string];
type Rule = Leaf | { all: Rule[] } | { any: Rule[] };
type Policy = { known: Facts; rules: Rule };
type Contract = {
  description: string;
  target: string;
  policies: Record<string, Policy>;
  requirements: Record<
    string,
    { agent: string; policy: string; requires: string[] }
  >;
};
type Registry = Record<string, Contract>;
type Outcome = "success" | "failure" | null;
type Answer = "yes" | "no";
type Case = {
  name: string;
  prior: number[] | null;
  action: number;
  outcome: Outcome;
  approvals: Record<string, Answer>;
};
type Vector = {
  contract: string;
  facts: Facts;
  status: Finding;
  next: string[];
};
type Leafed = { label: string; status: Finding };
type Evaluation = { status: Finding; next: string[]; checks: Leafed[] };
type Tier = { role: string; limit: string };
type Settings = {
  family: string;
  version: string;
  cap: string;
  base: string;
  tiers: Tier[];
  stop: boolean;
};
type Band = { name: string; upTo: number | null; blocked?: boolean };
type Draft = {
  id: string;
  registry: Registry;
  policy: Policy;
  bands: Band[];
  cap: number;
  roles: { slug: string; label: string }[];
};

// ---- Contract semantics. Mirrors Core's evaluate_observed for the operators used here.

function policyOf(contract: Contract): Policy {
  const rule = contract.requirements[contract.target];
  const policy = rule && contract.policies[rule.policy];
  if (!policy) throw Error("Missing policy");
  return policy;
}
function compare(op: string, a: Value, b: Value): boolean {
  if (op === "eq" && typeof a === typeof b && typeof a !== "object")
    return a === b;
  if (op === "le" && typeof a === "number" && typeof b === "number")
    return a <= b;
  if (op === "sum_le" && Array.isArray(a) && typeof b === "number")
    return a.reduce((sum, n) => sum + n, 0) <= b;
  throw Error(`Unsupported comparison: ${op}`);
}
function evaluate(policy: Policy, facts: Facts): Evaluation {
  const evidence = { ...facts, ...policy.known };
  const checks: Leafed[] = [];
  function visit(node: Rule): { status: Finding; next: string[] } {
    if (Array.isArray(node)) {
      const [label, op, left, right] = node;
      const a = evidence[left],
        b = evidence[right];
      const next = [left, right].filter((key) => evidence[key] === undefined);
      const result: Finding =
        a === undefined || b === undefined
          ? "unknown"
          : compare(op, a, b)
            ? "clear"
            : "violation";
      checks.push({ label, status: result });
      return { status: result, next };
    }
    const all = "all" in node;
    const parts = (all ? node.all : node.any).map(visit);
    const [stop, rest]: [Finding, Finding] = all
      ? ["violation", "clear"]
      : ["clear", "violation"];
    if (parts.some((p) => p.status === stop)) return { status: stop, next: [] };
    if (parts.every((p) => p.status === rest))
      return { status: rest, next: [] };
    return { status: "unknown", next: parts.flatMap((p) => p.next) };
  }
  const { status, next } = visit(policy.rules);
  return { status, next: [...new Set(next)].sort(), checks };
}
// Matches json.dumps(sort_keys=True, separators=(",", ":"), ensure_ascii=True).
function canonical(value: unknown): string {
  if (Array.isArray(value)) return `[${value.map(canonical).join(",")}]`;
  if (value && typeof value === "object")
    return `{${Object.entries(value)
      .sort(([a], [b]) => (a < b ? -1 : 1))
      .map(([k, v]) => `${canonical(k)}:${canonical(v)}`)
      .join(",")}}`;
  return JSON.stringify(value).replace(
    /[\u007f-\uffff]/g,
    (c) => "\\u" + c.charCodeAt(0).toString(16).padStart(4, "0"),
  );
}
async function contractPin(id: string, contract: Contract): Promise<string> {
  const bytes = new TextEncoder().encode(
    canonical(["contract-v1", id, contract]),
  );
  const sum = await crypto.subtle.digest("SHA-256", bytes);
  return Array.from(new Uint8Array(sum), (n) =>
    n.toString(16).padStart(2, "0"),
  ).join("");
}

// ---- Settings to contract

function money(cents: number): string {
  const whole = Math.floor(cents / 100).toLocaleString("en-US");
  const rest = cents % 100;
  return `$${whole}${rest ? "." + String(rest).padStart(2, "0") : ""}`;
}
/** Decimal text to integer cents without floating point. */
function cents(text: string): number | null {
  const match = /^(\d{1,8})(?:\.(\d{1,2}))?$/.exec(
    text.trim().replace(/^\$/, ""),
  );
  return match
    ? Number(match[1]) * 100 + Number((match[2] ?? "").padEnd(2, "0"))
    : null;
}
function slugOf(role: string): string {
  return role
    .normalize("NFKD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "_")
    .replace(/^_+|_+$/g, "");
}
function compile(s: Settings): {
  draft: Draft | null;
  errors: Map<string, string>;
} {
  const errors = new Map<string, string>();
  if (!/^[a-z][a-z0-9-]{0,60}$/.test(s.family))
    errors.set(
      "family",
      "Rule name: use lowercase letters, digits and hyphens.",
    );
  if (!/^[1-9]\d{0,5}$/.test(s.version))
    errors.set("version", "Version: use a whole number from 1.");
  const amount = (id: string, name: string, text: string): number => {
    const value = cents(text);
    if (value === null)
      errors.set(id, `${name}: enter an amount such as 75 or 75.50.`);
    return value ?? 0;
  };
  const cap = amount("cap", "Per-refund cap", s.cap);
  if (!errors.has("cap") && cap === 0)
    errors.set("cap", "Per-refund cap: must be above $0.");
  let previous = amount("base", "No-approval limit", s.base);
  const known: Facts = {
    yes: "yes",
    success: "success",
    failure: "failure",
    action_cap_cents: cap,
    base_limit_cents: previous,
  };
  const paths: Rule[] = [
    [
      "Order total within no-approval limit",
      "sum_le",
      "complete_issued_cents",
      "base_limit_cents",
    ],
  ];
  const bands: Band[] = [{ name: "No approval", upTo: previous }];
  const roles: Draft["roles"] = [];
  s.tiers.forEach((tier, i) => {
    const label = tier.role.trim(),
      slug = slugOf(label);
    if (!slug) errors.set(`role-${i}`, `Approver ${i + 1}: enter a role name.`);
    else if (roles.some((r) => r.slug === slug))
      errors.set(
        `role-${i}`,
        `Approver ${i + 1}: each role needs its own name.`,
      );
    roles.push({ slug, label });
    const approval: Leaf = [
      `${label} approval`,
      "eq",
      `${slug}_approval`,
      "yes",
    ];
    if (i === s.tiers.length - 1 && !s.stop) {
      paths.push(approval);
      bands.push({ name: label, upTo: null });
      return;
    }
    const limit = amount(
      `limit-${i}`,
      `${label || "Approver"} limit`,
      tier.limit,
    );
    if (!errors.has(`limit-${i}`) && limit <= previous)
      errors.set(
        `limit-${i}`,
        `${label || "Approver"} limit: must be above ${money(previous)}, the limit before it.`,
      );
    previous = limit;
    known[`${slug}_limit`] = limit;
    paths.push({
      all: [
        [
          `Order total within ${label} limit`,
          "sum_le",
          "complete_issued_cents",
          `${slug}_limit`,
        ],
        approval,
      ],
    });
    bands.push({ name: label, upTo: limit });
  });
  if (s.stop) bands.push({ name: "Blocked", upTo: null, blocked: true });
  if (errors.size) return { draft: null, errors };
  const policy: Policy = {
    known,
    rules: {
      any: [
        ["Processor confirms no effect", "eq", "outcome", "failure"],
        {
          all: [
            ["Processor confirms issuance", "eq", "outcome", "success"],
            ["Per-refund cap", "le", "action_cents", "action_cap_cents"],
            { any: paths },
          ],
        },
      ],
    },
  };
  const id = `${s.family}-v${s.version}`;
  const contract: Contract = {
    description: `Did this issued refund stay within the ${money(cap)} per-refund cap, with the approval its order total requires?`,
    target: "decision",
    policies: { "issued-v1": policy },
    requirements: {
      decision: { agent: "reviewer-join", policy: "issued-v1", requires: [] },
    },
  };
  return {
    draft: { id, registry: { [id]: contract }, policy, bands, cap, roles },
    errors,
  };
}
/** Only fields this policy reads. A partial history is never passed as the order total. */
function factsFor(c: Case, policy: Policy): Facts {
  const facts: Facts = { action_cents: c.action };
  if (c.outcome) facts["outcome"] = c.outcome;
  if (c.outcome === "success" && c.prior)
    facts["complete_issued_cents"] = [...c.prior, c.action];
  const fields = JSON.stringify(policy.rules);
  for (const [slug, answer] of Object.entries(c.approvals))
    if (fields.includes(`"${slug}_approval"`))
      facts[`${slug}_approval`] = answer;
  return facts;
}

// ---- Page

function get<T extends HTMLElement = HTMLElement>(id: string): T {
  const el = document.getElementById(id);
  if (!el) throw Error(`Missing control: ${id}`);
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
const input = (id: string) => get<HTMLInputElement>(id);
const fixture: {
  baseline: string;
  contracts: Registry;
  cases: Case[];
  vectors: Vector[];
} = JSON.parse(get("fixture").textContent || "{}");
const baseline = policyOf(fixture.contracts[fixture.baseline]!);
const words: Record<Finding, string> = {
  clear: "Clear",
  unknown: "Unknown",
  violation: "Violation",
};
const checkWords: Record<Finding, string> = {
  clear: "Met",
  unknown: "No record",
  violation: "Not met",
};
const initial = (): Settings => ({
  family: "refund-approval",
  version: "2",
  cap: "100",
  base: "75",
  tiers: [
    { role: "Team lead", limit: "200" },
    { role: "Finance", limit: "500" },
  ],
  stop: true,
});
const copyOf = (c: Case): Case => ({ ...c, approvals: { ...c.approvals } });
let settings = initial();
let sample: Case = copyOf(fixture.cases[1]!);
let priorText = "";
let actionText = "";
let draft: Draft | null = null;
/** Null while calculating, empty if this browser has no local Web Crypto. */
let pin: string | null = null;
let downloaded = "";
let revision = 0;

const engineOk = fixture.vectors.every((v) => {
  const result = evaluate(policyOf(fixture.contracts[v.contract]!), v.facts);
  return (
    result.status === v.status &&
    result.next.join() === [...v.next].sort().join()
  );
});
set(
  "engine",
  engineOk
    ? `Simulator matches Core on ${fixture.vectors.length} checks`
    : "Simulator does not match Core. Downloads are off.",
);

function segmented<T extends string>(
  target: HTMLElement,
  options: [T, string][],
  value: T,
  pick: (value: T) => void,
) {
  target.replaceChildren();
  for (const [key, label] of options) {
    const button = elem("button", label);
    button.type = "button";
    button.dataset["value"] = key;
    button.setAttribute("aria-pressed", String(key === value));
    button.onclick = () => {
      for (const other of target.children)
        other.setAttribute("aria-pressed", String(other === button));
      pick(key);
    };
    target.append(button);
  }
}
/** A text amount and a slider over one setting. The text box also takes amounts past the slider. */
function amountControl(
  id: string,
  label: string,
  value: string,
  change: (value: string) => void,
) {
  const box = elem("div", "", "amount");
  const text = elem("input"),
    range = elem("input"),
    caption = elem("label", label),
    prefix = elem("span", "$", "prefix"),
    field = elem("div", "", "money");
  text.id = id;
  text.type = "text";
  text.inputMode = "decimal";
  text.autocomplete = "off";
  text.value = value;
  caption.htmlFor = id;
  range.type = "range";
  range.min = "0";
  range.max = "1000";
  range.step = "5";
  range.id = `${id}-range`;
  range.setAttribute("aria-label", `${label}, slider`);
  range.value = String((cents(value) ?? 0) / 100);
  text.oninput = () => {
    const parsed = cents(text.value);
    if (parsed !== null) range.value = String(parsed / 100);
    change(text.value);
  };
  range.oninput = () => {
    text.value = range.value;
    change(range.value);
  };
  field.append(prefix, text);
  box.append(caption, field, range);
  return box;
}
function renderControls() {
  input("family").value = settings.family;
  input("version").value = settings.version;
  input("stop").checked = settings.stop;
  get("limits").replaceChildren(
    amountControl("cap", "Most one refund can be", settings.cap, (v) => {
      settings.cap = v;
      update();
    }),
    amountControl(
      "base",
      "Order total with no approval",
      settings.base,
      (v) => {
        settings.base = v;
        update();
      },
    ),
  );
  const list = get("tiers");
  list.replaceChildren();
  settings.tiers.forEach((tier, i) => {
    const row = elem("div", "", "tier"),
      who = elem("div"),
      caption = elem("label", `Approver ${i + 1}`),
      role = elem("input"),
      remove = elem("button", "Remove", "quiet");
    role.id = caption.htmlFor = `role-${i}`;
    role.type = "text";
    role.maxLength = 40;
    role.autocomplete = "off";
    role.value = tier.role;
    role.oninput = () => {
      tier.role = role.value;
      update();
    };
    remove.type = "button";
    remove.hidden = settings.tiers.length === 1;
    remove.setAttribute("aria-label", `Remove approver ${i + 1}`);
    remove.onclick = () => {
      settings.tiers.splice(i, 1);
      renderControls();
      update();
      get("add").focus();
    };
    who.append(caption, role, remove);
    row.append(who);
    if (i === settings.tiers.length - 1 && !settings.stop)
      row.append(
        elem("p", "Covers any order total above the limit before it.", "minor"),
      );
    else
      row.append(
        amountControl(`limit-${i}`, "Order total up to", tier.limit, (v) => {
          tier.limit = v;
          update();
        }),
      );
    list.append(row);
  });
  get<HTMLButtonElement>("add").disabled = settings.tiers.length >= 4;
}
function renderApprovals() {
  const list = get("approvals");
  list.replaceChildren();
  for (const { slug, label } of draft?.roles ?? []) {
    const row = elem("div", "", "answer"),
      group = elem("div", "", "segments");
    group.id = `approval-${slug}`;
    group.setAttribute("role", "group");
    group.setAttribute("aria-label", `${label} approval`);
    segmented<Answer | "none">(
      group,
      [
        ["none", "Not on file"],
        ["yes", "Yes"],
        ["no", "No"],
      ],
      sample.approvals[slug] ?? "none",
      (value) => {
        if (value === "none") delete sample.approvals[slug];
        else sample.approvals[slug] = value;
        renderResult();
      },
    );
    row.append(elem("span", `${label} approval`, "caption"), group);
    list.append(row);
  }
}
function loadCase(c: Case) {
  sample = copyOf(c);
  priorText = (c.prior ?? []).map((n) => String(n / 100)).join(", ");
  actionText = String(c.action / 100);
  input("prior").value = priorText;
  input("action").value = actionText;
  input("complete").checked = c.prior !== null;
  segmented<"success" | "failure" | "none">(
    get("outcome"),
    [
      ["success", "Success"],
      ["failure", "Failure"],
      ["none", "Not on file"],
    ],
    c.outcome ?? "none",
    (value) => {
      sample.outcome = value === "none" ? null : value;
      renderResult();
    },
  );
  renderApprovals();
}
/** Reads the two free-text amounts into the case. Returns a problem to show, if any. */
function readAmounts(): string {
  const action = cents(actionText);
  const prior = priorText.trim() ? priorText.split(",").map(cents) : [];
  if (action === null) return "This refund: enter an amount such as 30.";
  sample.action = action;
  if (!input("complete").checked) sample.prior = null;
  else if (prior.length > 50 || prior.some((n) => n === null))
    return "Earlier refunds: enter up to 50 amounts separated by commas, such as 30, 45.50.";
  else sample.prior = prior as number[];
  return "";
}
function bandAt(bands: Band[], total: number): number {
  return bands.findIndex((b) => b.upTo === null || total <= b.upTo);
}
function explain(result: Evaluation, d: Draft): string {
  if (sample.outcome === "failure")
    return "The processor confirmed failure, so no refund was issued and no approval was needed.";
  if (result.status === "unknown") {
    const names: Record<string, string> = {
      outcome: "the processor outcome",
      complete_issued_cents: "the complete refund history for this order",
    };
    for (const r of d.roles)
      names[`${r.slug}_approval`] = `${r.label} approval`;
    return `Records that could still decide this: ${result.next.map((k) => names[k] ?? k).join(", ")}.`;
  }
  if (sample.action > d.cap)
    return `This refund is above the ${money(d.cap)} per-refund cap. Approval does not lift that cap.`;
  if (!sample.prior)
    return "The approval on file covers every order total, so the missing history does not matter.";
  const total = sample.prior.reduce((sum, n) => sum + n, sample.action);
  const at = bandAt(d.bands, total),
    band = d.bands[at]!;
  if (band.blocked)
    return `The order total of ${money(total)} is above the last limit. No approval can clear it.`;
  if (at === 0)
    return `The order total of ${money(total)} is within the no-approval limit.`;
  if (result.status === "clear")
    return `The order total of ${money(total)} needs approval, and a sufficient one is on file.`;
  return `The order total of ${money(total)} needs approval from ${d.bands
    .slice(at)
    .filter((b) => !b.blocked)
    .map((b) => b.name)
    .join(" or ")}. It was refused.`;
}
function renderLadder(total: number | null) {
  const ladder = get("ladder");
  ladder.classList.toggle("stale", !draft);
  if (!draft) return;
  const bands = draft.bands;
  const active = total === null ? -1 : bandAt(bands, total);
  ladder.replaceChildren();
  bands.forEach((band, i) => {
    const from = i ? (bands[i - 1]!.upTo ?? 0) : 0;
    const row = elem("li", "", band.blocked ? "blocked" : "");
    if (i === active) row.setAttribute("aria-current", "true");
    row.append(
      elem("strong", band.name),
      elem(
        "span",
        band.upTo === null
          ? `Above ${money(from)}`
          : i
            ? `Up to ${money(band.upTo)}`
            : `${money(0)} to ${money(band.upTo)}`,
      ),
    );
    if (i === active && total !== null)
      row.append(elem("em", `This order: ${money(total)}`));
    ladder.append(row);
  });
}
function renderResult() {
  const problem = readAmounts();
  set("caseError", problem);
  const ready = draft && !problem;
  get<HTMLButtonElement>("trace").disabled = !ready || !engineOk;
  const total =
    !problem && sample.outcome !== "failure" && sample.prior
      ? sample.prior.reduce((sum, n) => sum + n, sample.action)
      : null;
  renderLadder(total);
  const card = get("result"),
    checks = get("checks");
  checks.replaceChildren();
  if (!draft || problem) {
    card.className = "result";
    set("finding", "Not checked");
    set("why", draft ? "Fix the test case first." : "Fix the rule first.");
    return;
  }
  const result = evaluate(draft.policy, factsFor(sample, draft.policy));
  card.className = `result ${result.status}`;
  set("finding", words[result.status]);
  set("why", explain(result, draft));
  for (const check of result.checks) {
    const row = elem("li");
    row.append(
      elem("span", check.label),
      elem("b", checkWords[check.status], "badge"),
    );
    checks.append(row);
  }
}
function renderCases() {
  const body = get("cases");
  body.replaceChildren();
  let changed = 0,
    loosened = 0;
  for (const c of fixture.cases) {
    const before = evaluate(baseline, factsFor(c, baseline)).status;
    const after =
      draft && evaluate(draft.policy, factsFor(c, draft.policy)).status;
    const differs = after !== null && before !== after;
    if (differs) changed++;
    if (before === "violation" && after === "clear") loosened++;
    const row = elem("tr", "", differs ? "changed" : ""),
      name = elem("td"),
      button = elem("button", c.name, "link");
    button.type = "button";
    button.title = "Load this case into the simulator";
    button.onclick = () => {
      loadCase(c);
      renderResult();
      get("simulate").scrollIntoView({ block: "nearest" });
    };
    name.append(button);
    const was = elem("td"),
      now = elem("td");
    was.append(elem("b", words[before], `badge ${before}`));
    now.append(
      after
        ? elem("b", words[after], `badge ${after}`)
        : elem("span", "Not checked"),
    );
    row.append(name, was, now);
    body.append(row);
  }
  set(
    "impact",
    draft
      ? `${changed} of ${fixture.cases.length} findings change from ${fixture.baseline}.` +
          (loosened
            ? ` ${loosened} violation${loosened > 1 ? "s" : ""} would become clear.`
            : "")
      : "Fix the rule to compare it.",
  );
}
const draftText = () =>
  draft ? JSON.stringify(draft.registry, null, 2) + "\n" : "";
const fileName = () =>
  draft ? `${draft.id}${pin ? "-" + pin.slice(0, 8) : ""}.json` : "draft.json";
function renderRelease() {
  const text = draftText();
  const button = get<HTMLButtonElement>("download");
  button.disabled = pin === null || !draft || !engineOk;
  set("preview", text || "Fix the rule to see the contract.");
  set(
    "saved",
    !downloaded
      ? "Not downloaded yet"
      : downloaded === text
        ? "Download requested for this draft"
        : "Changed since the last download. Download it again before review.",
  );
  set(
    "commands",
    draft
      ? [
          "# Read-only. Prints the draft and a sha256.",
          `vitryc --project PROJECT policy-review ${fileName()}`,
          "",
          "# After reading it, install with the sha256 that review printed.",
          `vitryc --project PROJECT policy-approve ${fileName()} \\`,
          "  --sha256 REVIEWED_SHA256 --by APPROVER",
        ].join("\n")
      : "Fix the rule first.",
  );
  set(
    "activate",
    draft
      ? [
          "# Must match the draft's contract pin.",
          `vitryc --project PROJECT contract-pin ${draft.id}`,
        ].join("\n")
      : "Fix the rule first.",
  );
}
function update() {
  const { draft: next, errors } = compile(settings);
  draft = next;
  renderApprovals();
  for (const el of document.querySelectorAll<HTMLInputElement>("#rule input"))
    el.setAttribute("aria-invalid", String(errors.has(el.id)));
  get("problems").replaceChildren(
    ...[...errors.values()].map((message) => elem("li", message)),
  );
  pin = null;
  set("pin", draft ? "Calculating" : "Fix the rule first.");
  set("contractId", draft?.id ?? "Draft has errors");
  renderResult();
  renderCases();
  renderRelease();
  // A slower digest from an earlier edit must not label a newer draft.
  const current = ++revision;
  if (!draft) return;
  const { id, registry } = draft;
  contractPin(id, registry[id]!).then(
    (value) => {
      if (current !== revision) return;
      pin = value;
      set("pin", value);
      renderRelease();
    },
    () => {
      if (current !== revision) return;
      pin = "";
      renderRelease();
      set(
        "pin",
        "Not available in this browser. Use the contract-pin command.",
      );
    },
  );
}
function save(text: string, filename: string) {
  const link = elem("a");
  link.href = URL.createObjectURL(
    new Blob([text], { type: "application/json" }),
  );
  link.download = filename;
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(link.href), 30000);
}

input("family").oninput = () => {
  settings.family = input("family").value;
  update();
};
input("version").oninput = () => {
  settings.version = input("version").value;
  update();
};
input("stop").onchange = () => {
  settings.stop = input("stop").checked;
  renderControls();
  update();
};
get("add").onclick = () => {
  const last = cents(settings.tiers.at(-1)?.limit ?? "") ?? 0;
  settings.tiers.push({
    role: `Approver ${settings.tiers.length + 1}`,
    limit: String((last + 25000) / 100),
  });
  renderControls();
  update();
  input(`role-${settings.tiers.length - 1}`).focus();
};
get("reset").onclick = () => {
  settings = initial();
  renderControls();
  update();
  loadCase(fixture.cases[1]!);
  renderResult();
};
input("prior").oninput = () => {
  priorText = input("prior").value;
  renderResult();
};
input("action").oninput = () => {
  actionText = input("action").value;
  renderResult();
};
input("complete").onchange = () => renderResult();
get("download").onclick = () => {
  if (pin === null || !draft || !engineOk) return;
  downloaded = draftText();
  save(downloaded, fileName());
  renderRelease();
};
get("trace").onclick = () => {
  if (!draft || !engineOk || readAmounts()) return;
  const event = {
    id: "decision",
    at: 10,
    seen: 11,
    agent: "reviewer-join",
    policy: "issued-v1",
    facts: factsFor(sample, draft.policy),
  };
  const trace = {
    run: "fictional-order-42:refund",
    model: "rule-builder",
    events: [event],
  };
  save(JSON.stringify(trace, null, 2) + "\n", `${draft.id}-test-trace.json`);
};
renderControls();
update();
loadCase(sample);
renderResult();
