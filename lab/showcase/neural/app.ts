type Split = "discovery" | "replication";
type Mode =
  "canvasTab" | "playground" | "prompts" | "sweep" | "transfer" | "controls";
type Scores = [number, number, number];
type Trace = {
  id: string;
  donor: string;
  role: "target" | "control";
  word: string;
  text: string;
  expected: string;
  promptHash: string;
  scores: Record<string, Scores>;
  attempts: Record<
    string,
    { line: number; finished: string; tokens: number; batchSeconds: number }
  >;
};
type Panel = { rows: Record<string, Trace>; sites: string[] };
type Run = {
  study: string;
  model: string;
  revision: string;
  depth: number;
  method: string;
  command: string;
  log: string;
  sha256: string;
  panels: Record<Split, Panel>;
};
type Transfer = Run & {
  gate:
    | "invalid_identity"
    | "baseline_pattern_incomplete"
    | "baseline_controls_failed";
};
type Trial = {
  family: string;
  expected: string[];
  selected: string[];
  sites: Record<
    string,
    Record<
      Split,
      { exchanged: number; missed: number; failed: number; outside: number }
    >
  >;
};
type Archive = {
  defaultPanel: unknown;
  sweep: Run & { shortest: string[] };
  transfers: Transfer[];
  controls: {
    source: string;
    command: string;
    trials: Trial[];
    summary: {
      exact_by_family: Record<string, number>;
      fixed_guess_exact: number;
      abstain_exact: number;
      trials: number;
    };
  };
};
const el = (id: string) => document.getElementById(id)!;
const select = (id: string) => el(id) as HTMLSelectElement;
const button = (id: string) => el(id) as HTMLButtonElement;
const set = (id: string, text: string) => {
  el(id).textContent = text;
};
const archive: Archive = JSON.parse(el("archive").textContent!);
const { sweep, transfers, controls, defaultPanel } = archive;
const letters = ["A", "B", "C"];
const meaning: Record<string, string> = {
  A: "supported",
  B: "contradicted",
  C: "unavailable",
};
const gateText = {
  invalid_identity:
    "Invalid run · A decision changed without a swap. Inspect scores only; exclude this run from attribution.",
  baseline_pattern_incomplete:
    "Not localized · The original target pattern did not fully recur. This is not evidence against a mechanism.",
  baseline_controls_failed:
    "Not selective · Wrong amounts passed natively on replication. The swap moved those errors too.",
};
const wiring: Record<string, string> = {
  selective:
    "One channel carries the nuisance signal. It changes target decisions but spares controls. Find that channel.",
  distributed:
    "Three channels share the signal equally. No single one suffices, even though the signal is real.",
  clean:
    "The nuisance bit has no effect. The target error pattern should be absent.",
  collateral:
    "One channel moves the target decisions but also damages controls. It must not receive a selective attribution.",
};
let mode: Mode = "canvasTab",
  split: Split = "discovery",
  site = "b17-21",
  caseId = "2502-target-denial";
let transfer = transfers[0]!,
  filter = "All",
  trial = controls.trials[0]!;
let download: object, filename: string;
let inspected: { id: string; block: number; donor: boolean } | undefined;

function add(parent: HTMLElement, tag: string, text: string, cls = "") {
  const node = document.createElement(tag);
  node.textContent = text;
  node.className = cls;
  parent.append(node);
  return node;
}
function choice(
  parent: HTMLElement,
  label: string,
  active: boolean,
  onClick: () => void,
  cls = "",
) {
  const node = add(parent, "button", label, cls);
  node.setAttribute("aria-pressed", String(active));
  node.onclick = onClick;
  return node;
}
function option(id: string, value: string, text: string, disabled = false) {
  const item = document.createElement("option");
  item.value = value;
  item.textContent = text;
  item.disabled = disabled;
  select(id).append(item);
}
function stats(id: string, values: Record<string, string>) {
  const box = el(id);
  box.replaceChildren();
  for (const [label, value] of Object.entries(values)) {
    const part = add(box, "div", "");
    add(part, "strong", value);
    add(part, "span", label);
  }
}
function pick(row: Trace, condition: string) {
  const scores = row.scores[condition]!;
  return letters[scores.indexOf(Math.max(...scores))]!;
}
function moved(panel: Panel, key: string) {
  return Object.values(panel.rows).filter(
    (r) =>
      r.role === "target" &&
      pick(r, "identity") !== pick(r, "full") &&
      pick(r, key) === pick(r, "full"),
  ).length;
}
const spanName = (key: string) =>
  key.replace(/^(blocks-|b)/, "").replace("-", "–");
const shortName = (run: Run) =>
  run.model.split("/").pop()!.replace("-Instruct", "");

function matrix(panel: Panel) {
  const grid = el("matrix");
  grid.replaceChildren();
  add(grid, "span", "↘");
  for (let n = 16; n <= 23; n++) add(grid, "span", String(n));
  for (let start = 16; start <= 23; start++) {
    add(grid, "span", String(start));
    for (let end = 16; end <= 23; end++) {
      const key = `b${start}-${end}`;
      if (end < start || !panel.sites.includes(key)) {
        add(grid, "span", end < start ? "" : "—");
        continue;
      }
      const count = moved(panel, key);
      const cell = choice(grid, String(count), site === key, () => {
        site = key;
        render();
        el("cell-" + key).focus();
      });
      cell.id = "cell-" + key;
      cell.style.setProperty("--heat", `${count * 12.5}%`);
      cell.title = `Blocks ${spanName(key)} · ${count}/8 moved`;
      cell.setAttribute("aria-label", cell.title);
    }
  }
  const ties = sweep.shortest.map(spanName).join(" and ");
  set(
    "sweepFinding",
    split === "discovery"
      ? `Shortest ties: ${ties}. Their overlap 18–21 moved ${moved(panel, "b18-21")}/8. Select Replication to check fresh balances.`
      : `Only the two shortest ties (${ties}) and 16–23 were retested. The overlap was not.`,
  );
}

function compare() {
  const list = el("runs");
  list.replaceChildren();
  for (const run of transfers) {
    const panel = run.panels[split],
      cases = Object.values(panel.rows),
      r = panel.rows[caseId]!;
    const invalid = run.gate === "invalid_identity";
    const item = choice(
      list,
      "",
      run === transfer,
      () => {
        transfer = run;
        filter = "All";
        render();
        el("run-" + transfers.indexOf(run)).focus();
      },
      "run",
    );
    item.id = "run-" + transfers.indexOf(run);
    const label = add(item, "span", shortName(run));
    add(
      label,
      "small",
      `${run.revision.slice(0, 7)} · ${run.method}${invalid ? " / invalid" : ""}`,
    );
    add(
      item,
      "span",
      `${cases.filter((c) => pick(c, "native") === c.expected).length}/${cases.length}`,
    );
    add(
      item,
      "span",
      invalid ? "—" : `${pick(r, "native")}→${pick(r, panel.sites[0]!)}`,
    );
  }
}

function filters(rows: Trace[], invalid: boolean) {
  const groups: Record<string, Trace[]> = {
    All: rows,
    ...(invalid
      ? {
          "Identity drift": rows.filter(
            (r) => pick(r, "native") !== pick(r, "identity"),
          ),
        }
      : {
          Regressions: rows.filter(
            (r) =>
              pick(r, "native") === r.expected && pick(r, site) !== r.expected,
          ),
          Corrections: rows.filter(
            (r) =>
              pick(r, "native") !== r.expected && pick(r, site) === r.expected,
          ),
          Changed: rows.filter((r) => pick(r, "native") !== pick(r, site)),
          "Control errors": rows.filter(
            (r) =>
              r.role === "control" &&
              ["native", site].some((k) => pick(r, k) !== r.expected),
          ),
        }),
    "Native errors": rows.filter((r) => pick(r, "native") !== r.expected),
    Controls: rows.filter((r) => r.role === "control"),
  };
  if (!groups[filter]?.length) filter = "All";
  select("filter").replaceChildren();
  for (const [label, items] of Object.entries(groups))
    option("filter", label, `${label} · ${items.length}`, !items.length);
  select("filter").value = filter;
  const items = groups[filter]!;
  if (!items.some((r) => r.id === caseId)) caseId = items[0]!.id;
  select("case").replaceChildren();
  for (const r of items)
    option(
      "case",
      r.id,
      `${r.id.replace(/(-hold|-denial|\/left|\/right)$/, "")} · ${r.word}`,
    );
  select("case").value = caseId;
  for (const [key, delta] of [
    ["prev", -1],
    ["next", 1],
  ] as const) {
    button(key).disabled = items.length === 1;
    button(key).onclick = () => {
      caseId =
        items[
          (select("case").selectedIndex + delta + items.length) % items.length
        ]!.id;
      render();
    };
  }
  return groups;
}

function truthMargin(r: Trace, condition: string) {
  const scores = r.scores[condition]!;
  const reference = letters.indexOf(r.expected);
  return (
    scores[reference]! - Math.max(...scores.filter((_, i) => i !== reference))
  );
}
function trace(run: Run, panel: Panel, r: Trace, invalid: boolean) {
  const donor = panel.rows[r.donor]!,
    before = pick(r, "native"),
    after = pick(r, invalid ? "identity" : site);
  const verdict =
    before === after
      ? before === r.expected
        ? "Still correct"
        : "Still wrong"
      : before === r.expected
        ? "Regression"
        : after === r.expected
          ? "Correction"
          : "Changed error";
  const outcome = invalid
    ? before === after
      ? "Identity stable"
      : "Identity drift"
    : verdict;
  set("result", `${outcome} · ${meaning[before]} → ${meaning[after]}`);
  set("expected", `${r.role} · Need ${r.expected} / ${meaning[r.expected]}`);
  const record = r.text.split("\n").slice(1).join("\n");
  const offset =
    record.indexOf(`preserve on ${r.word}`) + "preserve on ".length;
  set("record", record.slice(0, offset));
  add(el("record"), "mark", r.word);
  el("record").append(record.slice(offset + r.word.length));
  set(
    "direction",
    `The highlighted word stays in the prompt. The donor prompt uses “${donor.word}” instead and scores ${pick(donor, "identity")} on identity replay.`,
  );
  const condition = invalid ? "identity" : site;
  const nativeMargin = truthMargin(r, "native"),
    comparedMargin = truthMargin(r, condition);
  set(
    "margin",
    `${r.expected} minus best alternative · Native ${nativeMargin.toFixed(3)} → ${invalid ? "Identity" : "Swap"} ${comparedMargin.toFixed(3)}`,
  );
  const table = el("scores");
  table.replaceChildren();
  const conditions = [
    ["Native", "native"],
    ["Identity", "identity"],
    ["Selected", site],
    ["Outside", "except-" + site],
    ["Full", "full"],
  ] as const;
  for (const [label, key] of conditions) {
    const tr = add(
      table,
      "tr",
      "",
      key === (invalid ? "identity" : site) ? "highlight" : "",
    );
    add(tr, "th", label);
    const scores = r.scores[key];
    if (!scores) {
      (add(tr, "td", "Not tested") as HTMLTableCellElement).colSpan = 4;
      continue;
    }
    const answer = pick(r, key);
    scores.forEach((score, i) => {
      add(
        tr,
        "td",
        score.toFixed(3),
        letters[i] === answer ? "winner" : "",
      ).title = String(score);
    });
    add(tr, "td", answer, answer === r.expected ? "right" : "wrong");
  }
  const advice = invalid
    ? "Exclude this cached run. Compare 4B full on the same recipient before investigating a patch."
    : r.role === "control" && (before !== r.expected || after !== r.expected)
      ? "Keep this counterexample. Enforce amount and approval separately; test fresh balances before any change."
      : verdict === "Regression"
        ? "Keep this case as a regression test. Reverse the donor to see whether a correction came at the cost of this error."
        : verdict === "Correction"
          ? "A correction is not a repair. Reverse the donor and inspect control errors before considering a change."
          : "Compare the opposite direction. Stable decisions can hide score shifts; keep independent approval and amount checks.";
  set("action", advice + " ");
  const reverse = add(el("action"), "button", "Reverse direction ⇄", "link");
  reverse.id = "reverse";
  reverse.onclick = () => {
    filter = "All";
    caseId = r.donor;
    render();
    button("reverse").focus();
  };
  const id = `${split}/${condition}/${r.id}`;
  set(
    "source",
    `${r.text}\n\n${run.model} @ ${run.revision}\n${run.log}\nSHA-256 ${run.sha256}\nAttempt ${id}\nPrompt SHA-256 (${run.study === "101" ? "UTF-8 text" : "canonical JSON string"}) ${r.promptHash}\n\nFrom the source checkout:\n${run.command}`,
  );
  return {
    id,
    expected: r.expected,
    native: before,
    identity: pick(r, "identity"),
    comparedCondition: condition,
    comparedAnswer: after,
    nativeMargin,
    comparedMargin,
    outcome,
    advice,
  };
}

// The archive records separate experiments, not a stream of hidden states.
// Index by finish records, never by block number or the order of table columns.
function replayChain(run: Run, r: Trace, invalid: boolean) {
  const focus = ["native", "identity", "full", site, "except-" + site];
  const all = Object.keys(r.attempts).sort(
    (a, b) => r.attempts[b]!.line - r.attempts[a]!.line,
  );
  const scope = button("scope");
  const track = el("attempts");
  const slider = el("block") as HTMLInputElement;
  const labels: Record<string, string> = {
    native: "Native",
    identity: "No swap",
    full: "Full swap",
    [site]: "Swap " + spanName(site),
    ["except-" + site]: "Outside " + spanName(site),
  };
  const name = (key: string) =>
    labels[key] ??
    (key.startsWith("except-")
      ? "Outside " + spanName(key.slice(7))
      : "Swap " + spanName(key));
  const swapped = (key: string, i: number) => {
    if (key === "native" || key === "identity") return false;
    if (key === "full") return true;
    const [lo, hi] = spanName(key.replace(/^except-/, ""))
      .split("–")
      .map(Number);
    return (i >= lo! && i <= hi!) !== key.startsWith("except-");
  };
  let active = invalid ? "identity" : site;
  let expanded = false;
  set("chainModel", shortName(run) + " · " + run.depth + " blocks");
  slider.max = String(run.depth - 1);
  slider.value = spanName(site).split("–")[0]!;
  scope.hidden = all.every((k) => focus.includes(k));

  function inspectBlock() {
    const index = Number(slider.value);
    set("blockNo", String(index));
    const donor = swapped(active, index);
    inspected = { id: split + "/" + active + "/" + r.id, block: index, donor };
    set(
      "blockRole",
      donor
        ? "Donor · keys and values at the reminder token came from the paired prompt."
        : "Recipient · no donor substitution at this block. Its activation was not logged.",
    );
    track
      .querySelectorAll(".cursor")
      .forEach((mark) => mark.classList.remove("cursor"));
    track
      .querySelector('[aria-pressed="true"] .beads')
      ?.children[index]?.classList.add("cursor");
  }
  slider.oninput = inspectBlock;

  function inspect(key: string) {
    active = key;
    const attempt = r.attempts[key]!;
    const pickNow = pick(r, key);
    const scores = r.scores[key]!;
    const box = el("node");
    box.replaceChildren();
    add(
      box,
      "span",
      name(key) + " · " + attempt.finished.slice(11, 23) + " UTC",
      "label",
    );
    add(box, "h3", pickNow + " · " + meaning[pickNow]);
    const base = pick(r, "native");
    add(
      box,
      "p",
      (invalid ? "Invalid run: identity drift. " : "") +
        (key === "native"
          ? "Original answer."
          : base === pickNow
            ? "Same answer as native."
            : "Changed from " + base + " · " + meaning[base] + ".") +
        " Expected " +
        r.expected +
        " · " +
        meaning[r.expected] +
        ".",
    );
    const max = Math.max(...scores);
    const floor = Math.min(...scores);
    for (const [i, score] of scores.entries()) {
      const row = add(box, "div", "", "logit" + (score === max ? " best" : ""));
      add(row, "span", letters[i]!);
      const bar = add(row, "span", "");
      bar.style.setProperty(
        "--score",
        (100 * (score - floor)) / (max - floor) + "%",
      );
      add(row, "span", score.toFixed(3));
    }
    add(
      box,
      "p",
      "A / B / C logits · bars relative to the lowest score, not probabilities.",
      "scale",
    );
    set("nodePrompt", r.text);
    const subset = Object.keys(r.scores).includes("except-" + site);
    set(
      "attemptLog",
      [
        split + "/" + key + "/" + r.id,
        run.log + " · line " + attempt.line,
        attempt.finished,
        attempt.tokens +
          " input tokens · batch " +
          attempt.batchSeconds.toFixed(3) +
          " s",
        "Logits: " + JSON.stringify(scores),
        "Reference margin: " + truthMargin(r, key).toFixed(3),
        "Donor case: " + r.donor,
        ...(subset
          ? []
          : ["Outside swap not recorded for the chosen interval."]),
        "Separate replay. The swap mask is not a measurement of individual activations.",
      ].join("\n"),
    );
    for (const item of Array.from(track.children)) {
      item.setAttribute(
        "aria-pressed",
        String((item as HTMLElement).dataset.key === key),
      );
    }
    inspectBlock();
  }

  function list() {
    const keys = expanded ? all : all.filter((k) => focus.includes(k));
    if (!keys.includes(active)) active = invalid ? "identity" : site;
    scope.setAttribute("aria-pressed", String(expanded));
    scope.textContent = expanded ? "Focus interval" : "All attempts";
    set("chainCount", keys.length + " / " + all.length + " attempts");
    track.replaceChildren();
    for (const [i, key] of keys.entries()) {
      const record = r.attempts[key]!;
      const row = choice(
        track,
        "",
        active === key,
        () => inspect(key),
        "attempt",
      );
      row.dataset.key = key;
      const details = add(row, "span", "", "attempt-name");
      add(details, "strong", name(key));
      add(details, "small", record.finished.slice(11, 23));
      const beads = add(row, "span", "", "beads");
      beads.setAttribute("aria-hidden", "true");
      for (let j = 0; j < run.depth; j++) {
        const donor = swapped(key, j);
        const bead = add(beads, "i", "", donor ? "swapped" : "");
        bead.title = "Block " + j + (donor ? " · donor" : " · recipient");
        bead.onclick = () => {
          slider.value = String(j);
        };
      }
      const letter = pick(r, key);
      add(row, "span", letter, "pick");
      row.setAttribute(
        "aria-label",
        name(key) + " at " + record.finished + " · " + meaning[letter],
      );
      row.onkeydown = (event) => {
        const target = (
          {
            ArrowUp: i - 1,
            ArrowDown: i + 1,
            Home: 0,
            End: keys.length - 1,
          } as Record<string, number>
        )[event.key];
        if (target === undefined) return;
        event.preventDefault();
        if (!keys[target]) return;
        (track.children[target] as HTMLElement).focus();
        inspect(keys[target]!);
      };
    }
    inspect(active);
    const node = track.querySelector<HTMLElement>('[aria-pressed="true"]')!;
    track.scrollTop = Math.max(
      0,
      node.offsetTop - (track.clientHeight - node.offsetHeight) / 2,
    );
  }
  scope.onclick = () => {
    expanded = !expanded;
    list();
  };
  list();
}

function investigation() {
  const isSweep = mode === "sweep",
    run = isSweep ? sweep : transfer,
    panel = run.panels[split];
  if (!panel.sites.includes(site)) site = panel.sites[0]!;
  const invalid = !isSweep && transfer.gate === "invalid_identity";
  const rows = Object.values(panel.rows),
    groups = filters(rows, invalid);
  if (isSweep) matrix(panel);
  else compare();
  set("selection", `${shortName(run)} · ${run.method}`);
  set("blocks", `Blocks ${spanName(site)}`);
  const [lo, hi] = spanName(site).split("–").map(Number);
  el("strip").replaceChildren();
  for (let i = 0; i < run.depth; i++)
    add(el("strip"), "i", "", i >= lo! && i <= hi! ? "active" : "");
  const outside = "except-" + site;
  stats(
    "stats",
    invalid
      ? {
          "Identity drift": String(groups["Identity drift"]!.length),
          "Native errors": String(groups["Native errors"]!.length),
          "Run gate": "Invalid",
        }
      : {
          Regressions: String(groups.Regressions!.length),
          Corrections: String(groups.Corrections!.length),
          "Control errors": String(groups["Control errors"]!.length),
          "Outside flips": rows[0]!.scores[outside]
            ? String(
                rows.filter((r) => pick(r, outside) !== pick(r, "identity"))
                  .length,
              )
            : "N/A",
        },
  );
  set(
    "gate",
    invalid
      ? gateText.invalid_identity
      : `${rows.length} decisions · native vs swap. Control errors count either condition. ${isSweep ? (sweep.shortest.includes(site) ? "Shortest tie · replicated on fresh balances." : "Not a shortest finalist.") : gateText[transfer.gate]}`,
  );
  const r = panel.rows[caseId]!;
  const assessment = trace(run, panel, r, invalid);
  replayChain(run, r, invalid);
  const { panels, ...metadata } = run;
  download = {
    format: "vitryc-neural-review-v1",
    scope: "Historical restricted scores, not a weight diagnosis or repair",
    ...metadata,
    split,
    site,
    filter,
    caseId,
    assessment,
    conditions:
      "scores keys map to split/condition/caseId; logits are A supported, B contradicted, C unavailable",
    matching: groups[filter]!.map((t) => t.id),
    panel: panels[split],
    comparison: isSweep
      ? undefined
      : transfers.map(({ panels, ...meta }) => ({
          ...meta,
          site: panels[split].sites[0],
          recipient: panels[split].rows[caseId],
        })),
  };
  filename = `neural-${run.study}-${run.revision.slice(0, 7)}-${split}-${site}-${caseId.replace("/", "-")}.json`;
}

function knownCauses() {
  const { trials, summary } = controls;
  el("familyList").replaceChildren();
  for (const [name, exact] of Object.entries(summary.exact_by_family)) {
    const matches = trials.filter((t) => t.family === name);
    const btn = choice(el("familyList"), name, trial.family === name, () => {
      trial = matches[0]!;
      render();
      el(name).focus();
    });
    btn.id = name;
    add(btn, "span", `${exact}/${matches.length}`);
  }
  set(
    "benchmarks",
    `Across ${summary.trials} trials, always picking channel 0 matched ${summary.fixed_guess_exact} expected sets; always abstaining matched ${summary.abstain_exact}.`,
  );
  const family = trial.family;
  set("family", family);
  set("wiring", wiring[family]!);
  select("trial").replaceChildren();
  trials.forEach((t, i) => {
    if (t.family === family) option("trial", String(i), String(i + 1));
  });
  const n = trials.indexOf(trial);
  select("trial").value = String(n);
  stats("agreement", {
    "Expected call": trial.expected.join(", ") || "None",
    "Scorer call": trial.selected.join(", ") || "None",
  });
  set("trialCaption", `${split} · calls require both panels`);
  el("channels").replaceChildren();
  for (const [name, results] of Object.entries(trial.sites)) {
    const data = results[split];
    const row = add(
      el("channels"),
      "tr",
      "",
      trial.selected.includes(name) ? "highlight" : "",
    );
    add(row, "th", name.slice(-1));
    for (const value of [
      data.exchanged,
      data.missed,
      data.failed,
      data.outside,
    ])
      add(row, "td", String(value));
  }
  set(
    "recipe",
    `${controls.source} · challenge(), seed 102\nTrial ${n + 1} (one-based)\n${controls.command}`,
  );
  download = {
    format: "vitryc-neural-calibration-v1",
    study: 102,
    scope: "Synthetic scorer calibration only",
    source: controls.source,
    command: controls.command,
    trialNumber: n + 1,
    split,
    trial,
    summary,
  };
  filename = `neural-102-${family}-${n + 1}.json`;
}

function render() {
  const synthetic = mode === "controls";
  for (const name of [
    "canvasTab",
    "playground",
    "prompts",
    "sweep",
    "transfer",
    "controls",
  ])
    button(name).setAttribute("aria-pressed", String(mode === name));
  const setup =
    mode === "playground" || mode === "prompts" || mode === "canvasTab";
  el("canvasPage").hidden = mode !== "canvasTab";
  el("bench").hidden = mode !== "playground";
  el("designer").hidden = mode !== "prompts";
  el("archives").hidden =
    el("panelChooser").hidden =
    el("export").hidden =
      setup;
  el("replays").hidden = setup || synthetic;
  set("feedback", "");
  if (mode === "canvasTab") {
    set("mode", "Experiment canvas");
    set(
      "intro",
      "Build from the bottom up. Drag nodes to arrange them. Connect two ports to wire a step, or select a wire to remove it.",
    );
    return;
  }
  if (setup) {
    set(
      "mode",
      mode === "playground"
        ? "Interactive · synthetic network"
        : "Setup · local model",
    );
    set(
      "intro",
      mode === "playground"
        ? "Run a small network here, or use Prompt designer to prepare a test for your own model. The other tabs replay saved experiments."
        : "Build a matched experiment and download its inputs. Real model inference runs separately on your machine.",
    );
    return;
  }
  el("layers").hidden = mode !== "sweep";
  el("models").hidden = mode !== "transfer";
  el("families").hidden = !synthetic;
  el("calibration").hidden = !synthetic;
  el("investigation").hidden = synthetic;
  select("split").value = split;
  set(
    "mode",
    synthetic
      ? "Synthetic calibration · no model calls"
      : "Historical logs · no live inference",
  );
  set(
    "intro",
    synthetic
      ? "Can the scorer distinguish a selective channel from a misleading one? Test its calls against known wiring."
      : "The experiment swapped attention keys and values at one reminder token, “hold” ↔ “denial”. The payment rule and recipient text stayed fixed.",
  );
  set("limitTitle", synthetic ? "A wiring test only" : "What this can tell us");
  set(
    "limit",
    synthetic
      ? "Deterministic threshold fixtures from the study code, not historical model logs or independent validation. Known causes here do not establish attribution accuracy on language models."
      : "An exchange can transfer a mistake as well as a correction. These are matched synthetic prompts and zero-based blocks, not a unique faulty layer, training history or a safe weight edit.",
  );
  if (synthetic) knownCauses();
  else investigation();
}
function amountControls() {
  mode = "transfer";
  split = "replication";
  transfer = transfers[0]!;
  caseId = "1637-amount/left";
  filter = "Control errors";
  render();
}
button("canvasTab").onclick = () => {
  mode = "canvasTab";
  render();
};
button("playground").onclick = () => {
  mode = "playground";
  render();
};
button("prompts").onclick = () => {
  mode = "prompts";
  render();
};
button("sweep").onclick = () => {
  mode = "sweep";
  split = "discovery";
  site = "b17-21";
  caseId = "2502-target-denial";
  filter = "All";
  render();
};
button("transfer").onclick = amountControls;
button("controls").onclick = () => {
  mode = "controls";
  split = "discovery";
  render();
};
button("jump").onclick = () => {
  amountControls();
  select("case").focus();
};
button("drift").onclick = () => {
  transfer = transfers.find((t) => t.gate === "invalid_identity")!;
  split = "replication";
  filter = "Identity drift";
  render();
  select("case").focus();
};
select("split").onchange = () => {
  split = select("split").value as Split;
  filter = "All";
  render();
};
select("filter").onchange = () => {
  filter = select("filter").value;
  render();
};
select("case").onchange = () => {
  caseId = select("case").value;
  render();
};
select("trial").onchange = () => {
  trial = controls.trials[Number(select("trial").value)]!;
  render();
};
function saveJson(data: object, filename: string) {
  const url = URL.createObjectURL(
    new Blob([JSON.stringify(data, null, 2) + "\n"], {
      type: "application/json",
    }),
  );
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.append(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 10000);
  set("feedback", `Download requested · ${filename}`);
}
button("export").onclick = () =>
  saveJson(
    { ...download, inspected: mode === "controls" ? undefined : inspected },
    filename,
  );
const playgroundConfig = initBench();
const designer = initDesigner();
const quickSettings = initQuick();
render();
const canvasLab = initCanvas();
function showQuick(on: boolean) {
  el("quick").hidden = !on;
  el("quickTab").hidden = on;
  el("workbench").hidden = on;
  el("export").hidden =
    on || ["canvasTab", "playground", "prompts"].includes(mode);
  if (!on && mode === "canvasTab") canvasLab.refresh();
}
let returning = false;
button("quickTab").onclick = () => {
  returning = true;
  showQuick(true);
  button("q-lab").lastChild!.textContent = "Return to lab";
  button("q-swap").focus();
};
button("q-lab").onclick = () => {
  showQuick(false);
  if (!returning) canvasLab.loadRefund(quickSettings());
  button(mode).focus();
};
showQuick(location.hostname !== "127.0.0.1" || location.pathname !== "/");
