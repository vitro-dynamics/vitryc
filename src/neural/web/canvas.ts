type LabKind = "model" | "prompts" | "controls" | "intervention" | "evaluation";
type LabNode = {
  id: string;
  kind: LabKind;
  x: number;
  y: number;
  config: Record<string, unknown>;
};
type LabGraph = { nodes: LabNode[]; edges: [string, string][] };
type LabPanel = ReturnType<typeof designer.snapshot>;
type Branch = {
  id: string;
  model: string;
  revision: string;
  contrast: string;
  site: string;
  evaluations: Record<string, string>;
  baseline: Record<Split, { native_correct: number; native_total: number }>;
  rows: Record<
    Split,
    {
      id: string;
      role: string;
      expected: string;
      decisions: Record<string, string[]>;
    }[]
  >;
  finding: Record<
    Split,
    {
      exchanged_directions: number;
      planned_directions: number;
      failed_controls: string[];
      complement_changes: string[];
    }
  >;
};
type LabResult = { digest?: string; branches: Branch[] };
function wireAllowed(a: LabKind, b: LabKind) {
  return b === "intervention"
    ? ["model", "prompts", "controls"].includes(a)
    : b === "evaluation" && a === "intervention";
}
function nodeSummary(n: LabNode): string {
  const c = n.config;
  switch (n.kind) {
    case "model":
      return c.pin === "synthetic" ? "Cue network · 8" : String(c.pin);
    case "evaluation":
      return c.rule === "selective" ? "Selective exchange" : "Native accuracy";
    case "intervention":
      return Array.isArray(c.window)
        ? `Swap ${c.window.join("–")}`
        : "Middle fifth";
    default:
      return `${(c.discovery as unknown[]).length} initial · ${(c.replication as unknown[]).length} fresh`;
  }
}
function initCanvas() {
  const kinds: LabKind[] = [
    "model",
    "prompts",
    "controls",
    "intervention",
    "evaluation",
  ];
  const splits: Split[] = ["discovery", "replication"];
  const label = (kind: string) => kind[0]!.toUpperCase() + kind.slice(1);
  const message = (s: string) => set("wireMessage", s);
  const clone = <T>(x: T): T => JSON.parse(JSON.stringify(x));
  const inputs = (p: LabPanel, control: boolean) => {
    const rows = (split: Split) =>
      p[split].filter((r) => r.role === (control ? "control" : "target"));
    return {
      discovery: rows("discovery"),
      replication: rows("replication"),
      ...(control ? { gain: 0 } : { contrast: p.contrast }),
    };
  };
  const defaults = {
    model: {
      pin: "synthetic",
      weights: [0, 0, 0, 1, 0, 0, 0, 0],
      cue: "denial",
    },
    prompts: inputs(designer.quick(), false),
    controls: inputs(designer.quick(), true),
    intervention: { window: null, fullPass: true },
    evaluation: { rule: "selective" },
  };
  let counter = 0;
  const create = (kind: LabKind): LabNode => ({
    kind,
    id: `${kind}-${++counter}`,
    x: 0,
    y: 0,
    config: clone(defaults[kind]),
  });
  let graph: LabGraph = {
    nodes: kinds.map(create),
    edges: [
      ["model-1", "intervention-4"],
      ["prompts-2", "intervention-4"],
      ["controls-3", "intervention-4"],
      ["intervention-4", "evaluation-5"],
    ],
  };
  let localRun = 0;
  let selected = "model-1",
    busy = false,
    online = false,
    pins: string[] = [];
  const undo: LabGraph[] = [];
  const find = (id: string) => graph.nodes.find((n) => n.id === id)!;
  const remember = () => {
    undo.unshift(clone(graph));
    undo.length = Math.min(undo.length, 25);
    button("undoGraph").disabled = false;
  };
  const paint = initGraph({
    message,
    select(id) {
      selected = id;
      draw();
    },
    move(id, x, y) {
      remember();
      Object.assign(find(id), { x, y });
      draw(false);
    },
    connect(a, b) {
      const kind = find(a).kind;
      if (!wireAllowed(kind, find(b).kind))
        return message("Incompatible ports.");
      if (
        graph.edges.some(([src, dst]) => dst === b && find(src).kind === kind)
      )
        return message(`Remove the existing ${kind} wire first.`);
      remember();
      graph.edges.push([a, b]);
      selected = b;
      draw();
    },
    disconnect(a, b) {
      remember();
      graph.edges = graph.edges.filter(([src, dst]) => src !== a || dst !== b);
      draw();
    },
  });
  function warning() {
    if (
      graph.nodes.some(
        (n) =>
          n.kind === "model" &&
          n.config.pin === "synthetic" &&
          String(n.config.cue).trim() !== n.config.cue,
      )
    )
      return "Remove outer whitespace from the cue.";
    if (!graph.nodes.length)
      return "Add a model, prompts, controls, intervention and evaluation.";
    for (const n of graph.nodes) {
      const c = n.config;
      if (
        n.kind === "model" &&
        c.pin !== "synthetic" &&
        !pins.includes(String(c.pin))
      )
        return `Register ${c.pin} on the local runner.`;
      if (n.kind === "model" && !(c.cue as string).trim())
        return `Enter a cue for ${n.id}.`;
      const missing = kinds.filter(
        (k) =>
          wireAllowed(k, n.kind) &&
          !graph.edges.some(([a, b]) => b === n.id && find(a).kind === k),
      );
      if (missing.length) return `${n.id} needs: ${missing.join(", ")}.`;
      if (n.kind !== "evaluation" && !graph.edges.some(([a]) => a === n.id))
        return `Connect the output of ${n.id}.`;
      if (Array.isArray(c.window)) {
        const [lo, hi] = c.window;
        const model = graph.edges.find(
          ([a, b]) => b === n.id && find(a).kind === "model",
        );
        const max =
          model && find(model[0]).config.pin === "synthetic" ? 7 : 511;
        if (
          !Number.isInteger(lo) ||
          !Number.isInteger(hi) ||
          lo < 0 ||
          hi < lo ||
          hi > max
        )
          return `Use an ordered window between 0 and ${max}.`;
      }
    }
    return "";
  }
  function draw(inspect = true) {
    paint(graph, selected);
    const issue = warning();
    message(issue || "All ports connected · select a node to configure it.");
    set(
      "graphCount",
      `${graph.nodes.length} nodes · ${graph.edges.length} links`,
    );
    const models = graph.nodes.filter((node) => node.kind === "model");
    const synthetic = models.filter((node) => node.config.pin === "synthetic");
    set(
      "canvasSource",
      !models.length
        ? "No model"
        : synthetic.length === models.length
          ? "Simulation"
          : synthetic.length
            ? "Mixed models"
            : "Open weights",
    );
    button("runGraph").disabled = busy || !!issue;
    if (inspect) inspector();
  }
  function inspector() {
    const box = el("fields"),
      links = el("inputs");
    box.replaceChildren();
    links.replaceChildren();
    const node = find(selected);
    button("deleteNode").disabled = !node;
    if (!node) {
      add(box, "p", "Add a node to begin.");
      return;
    }
    const c = node.config;
    add(box, "h2", label(node.kind));
    add(box, "small", node.id, "label");
    const note = (s: string) => add(box, "p", s);
    function dropdown(title: string, key: string, values: string[][]) {
      const l = add(box, "label", title),
        s = add(l, "select", "") as HTMLSelectElement;
      for (const [v, t] of values) {
        const opt = add(s, "option", t!) as HTMLOptionElement;
        opt.value = v!;
      }
      s.value = String(c[key]);
      s.id = "lab-" + key;
      s.onchange = () => {
        remember();
        c[key] = key === "fullPass" ? s.value === "true" : s.value;
        draw();
      };
    }
    function field(
      name: string,
      title: string,
      type: string,
      value: string,
      change: (s: string) => void,
    ) {
      const l = add(box, "label", title),
        input = add(l, "input", "") as HTMLInputElement;
      input.type = type;
      input.id = "lab-" + name;
      input.value = value;
      if (type === "number") {
        input.min = "0";
        input.max = "511";
        input.step = "1";
      }
      if (type === "range") {
        input.min = "0";
        input.max = "1";
        input.step = "0.01";
        input.value = value;
      }
      input.maxLength = 80;
      const out = type === "range" ? add(l, "output", value) : null;
      let edited = false;
      input.oninput = () => {
        if (!edited) remember();
        edited = true;
        if (out) out.textContent = input.value;
        change(input.value);
        draw(false);
      };
      input.onblur = () => {
        edited = false;
      };
    }
    function action(text: string, fn: () => void) {
      const b = add(box, "button", text);
      b.onclick = fn;
      return b;
    }
    if (node.kind === "model") {
      dropdown("Backend", "pin", [
        ["synthetic", "Synthetic cue network"],
        ...Array.from(
          new Set([...pins, ...(c.pin === "synthetic" ? [] : [String(c.pin)])]),
        ).map((pin) => [pin, pin]),
      ]);
      if (c.pin === "synthetic") {
        note(
          "Simulation only. An exact cue match turns on the weighted channels. A sum of 0.44 or more predicts B (0.47 on replication).",
        );
        field(
          "cue",
          "Case-sensitive cue",
          "text",
          String(c.cue),
          (v) => (c.cue = v),
        );
        const weights = c.weights as number[];
        const row = add(box, "div", "", "weight-pads");
        weights.forEach((w, i) => {
          const b = add(row, "button", String(i));
          b.title = `Channel ${i} · ${w}`;
          b.setAttribute("aria-pressed", String(w > 0));
          b.onclick = () => {
            remember();
            weights[i] = w ? 0 : 1;
            draw();
          };
        });
        note("Toggle channels or import precise weights from Playground.");
        action("Use Playground weights", () => {
          remember();
          c.weights = playgroundConfig().weights;
          draw();
        });
        if (!pins.length && online)
          note("Register a checkpoint at startup to add real models.");
      } else
        note(
          "CPU inference using the checkpoint registered under this pin. Verification runs before inference. No model downloads.",
        );
    } else if (node.kind === "prompts" || node.kind === "controls") {
      const control = node.kind === "controls";
      note(
        control
          ? "Control pairs must stay correct after a swap."
          : "Target pairs predict one wrong answer. Both variants share a reference.",
      );
      for (const s of splits) {
        const d = add(box, "details", "");
        const rows = c[s] as LabPanel["discovery"];
        add(d, "summary", `${label(s)} · ${rows.length} pairs`);
        for (const r of rows) {
          add(
            d,
            "p",
            `${r.id} · expected ${r.expected} · predicted ${r.pattern.join(" / ")}`,
          );
          add(d, "pre", r.left + "\n\n" + r.right);
        }
      }
      action("Open Prompt designer", () => button("prompts").click());
      action("Use designer " + (control ? "controls" : "targets"), () => {
        try {
          const next = inputs(designer.snapshot(), control);
          remember();
          Object.assign(c, next, control ? { gain: c.gain } : {});
          draw();
          message("Updated " + node.id + " from the designer.");
        } catch (err) {
          message((err as Error).message);
        }
      });
      if (control) {
        field(
          "gain",
          "Synthetic sensitivity",
          "range",
          String(c.gain),
          (v) => (c.gain = Number(v)),
        );
        note(
          "Only affects the cue network. Zero shields controls; one applies the full signal.",
        );
      }
    } else if (node.kind === "intervention") {
      note(
        "Exchange the selected blocks between each pair. The runner also tests native, identity, full and outside swaps.",
      );
      const range = c.window as number[] | null;
      action(range ? "Use middle fifth" : "Set a custom range", () => {
        remember();
        c.window = range ? null : [3, 3];
        draw();
      });
      if (range)
        ["First block", "Last block"].forEach((t, i) =>
          field(
            String(i),
            t,
            "number",
            String(range[i]),
            (v) => (range[i] = v === "" ? -1 : Number(v)),
          ),
        );
      note(
        "Inclusive, starting at 0. The eight-channel network defaults to channel 3.",
      );
      if (pins.length)
        dropdown("Local language model replay", "fullPass", [
          ["true", "Full pass"],
          ["false", "Cached prefix"],
        ]);
    } else {
      dropdown("Evaluation", "rule", [
        ["selective", "Selective exchange"],
        ["baseline", "Native accuracy"],
      ]);
      note(
        c.rule === "selective"
          ? "Require the predicted target pattern, two-way exchange, intact controls and no outside changes on both panels."
          : "Compare native answers to their references before any swaps. This does not establish selectivity.",
      );
    }
    for (const [a, b] of graph.edges) {
      if (a !== node.id && b !== node.id) continue;
      const target = a === node.id ? b : a;
      const go = add(
        links,
        "button",
        (a === node.id ? "To " : "From ") + target,
        "link",
      );
      go.onclick = () => {
        selected = target;
        draw();
      };
    }
  }
  for (const kind of kinds) option("newKind", kind, label(kind));
  button("sendPanel").onclick = () => {
    const targets = graph.nodes.filter((n) => n.kind === "prompts");
    const controls = graph.nodes.filter((n) => n.kind === "controls");
    if (targets.length !== 1 || controls.length !== 1) {
      set(
        "d-message",
        "Select each input on Canvas and use its inspector to import from this designer.",
      );
      return;
    }
    try {
      const p = designer.snapshot();
      remember();
      targets[0]!.config = inputs(p, false);
      controls[0]!.config = {
        ...inputs(p, true),
        gain: controls[0]!.config.gain,
      };
      selected = targets[0]!.id;
      button("canvasTab").click();
      draw();
      button("canvasTab").focus();
      message(
        warning() ||
          "Targets and controls updated. The previous graph is available under Undo.",
      );
    } catch (err) {
      set("d-message", (err as Error).message);
      el("d-issues").scrollIntoView({ block: "center" });
    }
  };
  button("arrange").onclick = () => {
    remember();
    layoutGraph(graph.nodes);
    draw();
  };
  button("undoGraph").onclick = () => {
    if (!undo.length) return;
    graph = undo.shift()!;
    if (!find(selected)) selected = graph.nodes[0]?.id ?? "";
    button("undoGraph").disabled = !undo.length;
    draw();
  };
  button("deleteNode").onclick = () => {
    remember();
    graph.nodes = graph.nodes.filter((n) => n.id !== selected);
    graph.edges = graph.edges.filter((e) => !e.includes(selected));
    selected = graph.nodes[0]?.id ?? "";
    draw();
  };
  function append(kind: LabKind) {
    let n = create(kind);
    while (find(n.id)) n = create(kind);
    graph.nodes.push(n);
    selected = n.id;
    return n;
  }
  button("addNode").onclick = () => {
    const k = select("newKind").value as LabKind;
    if (
      graph.nodes.length >= 24 ||
      (k === "intervention" &&
        graph.nodes.filter((n) => n.kind === k).length >= 4)
    )
      return message("Limit: 24 nodes, four interventions.");
    remember();
    append(k);
    layoutGraph(graph.nodes);
    draw();
  };
  button("compareBranch").onclick = () => {
    const branches = graph.nodes.filter((n) => n.kind === "intervention");
    if (branches.length >= 4 || graph.nodes.length > 22)
      return message("Limit: 24 nodes, four interventions.");
    const base = branches.find((n) => n.id === selected) ?? branches[0];
    if (!base) return message("Add an intervention first.");
    remember();
    const next = append("intervention"),
      check = append("evaluation");
    next.config = clone(base.config);
    next.config.window =
      JSON.stringify(base.config.window) === "[0,0]" ? null : [0, 0];
    for (const [a] of graph.edges.filter(([, b]) => b === base.id))
      graph.edges.push([a, next.id]);
    graph.edges.push([next.id, check.id]);
    selected = next.id;
    layoutGraph(graph.nodes);
    draw();
  };
  button("saveGraph").onclick = () => saveJson(graph, "graph.json");
  const file = el("graphFile") as HTMLInputElement;
  button("openGraph").onclick = () => file.click();
  file.onchange = async () => {
    const f = file.files?.[0];
    if (!f) return;
    try {
      if (f.size > 2097152) throw Error();
      const loaded = JSON.parse(await f.text());
      validateGraph(loaded);
      remember();
      graph = loaded;
      selected = graph.nodes[0]?.id ?? "";
      draw();
    } catch {
      message("Cannot open this file. Choose a saved graph.json up to 2 MiB.");
    } finally {
      file.value = "";
    }
  };
  function validateGraph(g: LabGraph) {
    if (
      !Array.isArray(g.nodes) ||
      !Array.isArray(g.edges) ||
      g.nodes.length > 24 ||
      g.edges.length > 40
    )
      throw Error();
    const ids = new Map<string, LabKind>();
    for (const { id, kind, x, y, config: c } of g.nodes) {
      if (
        typeof id !== "string" ||
        !/^[a-z][a-z0-9-]{0,39}$/.test(id) ||
        ids.has(id) ||
        !kinds.includes(kind) ||
        !Number.isFinite(x) ||
        !Number.isFinite(y) ||
        x < 0 ||
        x > 10000 ||
        y < 0 ||
        y > graphSize().height - graphSize().nodeH ||
        !c
      )
        throw Error();
      ids.set(id, kind);
      if (
        kind === "model" &&
        (!Array.isArray(c.weights) ||
          c.weights.length !== 8 ||
          c.weights.some((w) => typeof w !== "number" || w < 0 || w > 1) ||
          typeof c.pin !== "string" ||
          typeof c.cue !== "string")
      )
        throw Error();
      if (
        kind === "intervention" &&
        c.window !== null &&
        (!Array.isArray(c.window) ||
          c.window.length !== 2 ||
          !c.window.every(Number.isInteger))
      )
        throw Error();
      if (
        kind === "evaluation" &&
        c.rule !== "baseline" &&
        c.rule !== "selective"
      )
        throw Error();
      if (kind === "intervention" && typeof c.fullPass !== "boolean")
        throw Error();
      if (
        kind === "controls" &&
        (typeof c.gain !== "number" || c.gain < 0 || c.gain > 1)
      )
        throw Error();
      if (kind === "prompts" && typeof c.contrast !== "string") throw Error();
      if (kind === "prompts" || kind === "controls") {
        const parsed = designer.parse({
          contrast: "input",
          discovery: c.discovery,
          replication: c.replication,
        });
        const role = kind === "prompts" ? "target" : "control";
        if (
          splits.some(
            (s) =>
              !parsed[s].length || parsed[s].some((row) => row.role !== role),
          )
        )
          throw Error();
      }
      if (
        Object.keys(c).sort().join() !==
        Object.keys(defaults[kind]).sort().join()
      )
        throw Error();
    }
    const ports = new Set();
    for (const edge of g.edges) {
      const [a, b] = edge;
      const key = b + ":" + ids.get(a);
      if (
        !Array.isArray(edge) ||
        edge.length !== 2 ||
        !ids.has(a) ||
        !ids.has(b) ||
        !wireAllowed(ids.get(a)!, ids.get(b)!) ||
        ports.has(key)
      )
        throw Error();
      ports.add(key);
    }
  }
  async function api(path: string, body?: string) {
    const reply = await fetch("/api/" + path, {
      headers: { "X-Vitryc": "canvas", "Content-Type": "application/json" },
      method: body ? "POST" : "GET",
      body,
      cache: "no-store",
      credentials: "omit",
      redirect: "error",
      signal: AbortSignal.timeout(15000),
    });
    const value = await reply.json();
    if (!reply.ok) throw Error(value.error || "Runner unavailable");
    return value;
  }
  const history: { id: string; graph: LabGraph; result: LabResult }[] = [];
  // Compare the immutable run snapshot, not the editable graph on screen.
  function compareWindows(
    box: HTMLElement,
    snapshot: LabGraph,
    branches: Branch[],
  ) {
    const settings = new Set(
      branches.map(({ id }) => {
        const inputs = snapshot.edges
          .filter(([, to]) => to === id)
          .map(([from]) => from)
          .sort();
        const intervention = snapshot.nodes.find((n) => n.id === id)!;
        return JSON.stringify([inputs, intervention.config.fullPass]);
      }),
    );
    const comparison = add(box, "div", "", "comparison");
    add(comparison, "h3", "Compare interventions");
    add(
      comparison,
      "p",
      settings.size === 1
        ? "Shared model, prompts, controls and execution mode. Compare the windows on both panels."
        : "Inputs or execution modes differ. Do not attribute a difference to the block window alone.",
    );
    add(
      comparison,
      "p",
      "Target exchanges count decisions matching the donor when the original pattern held. A flip alone does not establish selectivity.",
    );
    const table = add(comparison, "table", "");
    const head = add(table, "tr", "");
    for (const name of [
      "Branch",
      "Window",
      "Panel",
      "Native correct",
      "Target exchanges",
      "Failed controls",
      "Outside changes",
    ])
      add(head, "th", name);
    for (const branch of branches) {
      for (const split of splits) {
        const row = add(table, "tr", "");
        const f = branch.finding[split],
          b = branch.baseline[split];
        add(row, "th", branch.id);
        for (const item of [
          branch.site,
          label(split),
          `${b.native_correct}/${b.native_total}`,
          `${f.exchanged_directions}/${f.planned_directions}`,
          f.failed_controls.length,
          f.complement_changes.length,
        ])
          add(row, "td", String(item));
      }
    }
  }
  function report(saved: (typeof history)[number]) {
    el("canvasResults").hidden = false;
    el("noResults").hidden = true;
    el("runCount").hidden = false;
    set("runCount", String(history.length));
    const list = el("runHistory");
    list.replaceChildren();
    for (const h of history)
      choice(list, h.id.slice(0, 8), h === saved, () => {
        report(h);
        list.querySelector<HTMLButtonElement>('[aria-pressed="true"]')?.focus();
      });
    button("restoreGraph").onclick = () => {
      remember();
      graph = clone(saved.graph);
      selected = graph.nodes[0]!.id;
      button("canvasTab").click();
      button("canvasTab").focus();
      draw();
    };
    button("exportRun").onclick = () =>
      saveJson(saved, `experiment-${saved.id}.json`);
    const box = el("branchResults");
    box.replaceChildren();
    const branches = saved.result.branches;
    if (branches.length > 1) compareWindows(box, saved.graph, branches);
    for (const branch of branches) {
      const template = el("branchTemplate") as HTMLTemplateElement;
      const block = template.content.firstElementChild!.cloneNode(
        true,
      ) as HTMLElement;
      box.append(block);
      const part = (cls: string) =>
        block.querySelector<HTMLElement>("." + cls)!;
      const simulated = branch.model === "synthetic-cue";
      const outcomes = Object.values(branch.evaluations);
      const baselineOnly =
        outcomes.length > 0 &&
        outcomes.every(
          (s) => s === "baseline_correct" || s === "baseline_errors",
        );
      const replicated =
        outcomes.includes("replicated_exchange") &&
        splits.every((split) => {
          const f = branch.finding[split];
          return (
            f.planned_directions > 0 &&
            f.exchanged_directions === f.planned_directions &&
            !f.failed_controls.length &&
            !f.complement_changes.length
          );
        });
      part("source").textContent = simulated ? "Simulation" : "Open weights";
      part("contrast").textContent = branch.contrast;
      part("site").textContent = branch.id + " · " + branch.site;
      part("verdict").textContent = baselineOnly
        ? "Baseline only"
        : !replicated
          ? "Inconclusive"
          : simulated
            ? "Exchange replicated in simulation"
            : "Validated · replicated exchange";
      if (replicated && !simulated) block.classList.add("validated");
      if (!replicated && !baselineOnly) block.classList.add("inconclusive");
      part("provenance").textContent =
        saved.id +
        " · " +
        (simulated
          ? "Synthetic cue network · No language model ran."
          : branch.model +
            " · Revision " +
            branch.revision +
            " · Capture replay checked");
      const study = part("export-study");
      study.onclick = () =>
        saveJson(
          {
            format: "vitryc-exchange-v1",
            model: branch.model,
            revision: branch.revision,
            contrast: branch.contrast,
            sites: [branch.site],
            ...branch.rows,
          },
          `study-${branch.id}.json`,
        );
      const explanation: Record<string, string> = {
        replicated_exchange:
          "Both answers switched on every target pair. Controls held and swapping outside the selected range changed nothing.",
        baseline_pattern_incomplete:
          "The starting answers did not match the prediction. Keep this result separate from any new experiment.",
        baseline_controls_failed:
          "A control was already wrong before the swap. Fix the starting behavior first.",
        multiple_paths_possible:
          "Other channels can move the answers too. This test cannot isolate a single path.",
        unresolved:
          "The selected swap did not pass every check. Inspect both directions and the controls.",
        baseline_correct: "All starting answers matched their references.",
        baseline_errors:
          "Some starting answers were wrong. Expand the rows to see which ones.",
      };
      for (const [sink, status] of Object.entries(branch.evaluations)) {
        const notes = part("evaluations");
        add(notes, "p", explanation[status] ?? "Inspect the decisions below.");
        add(notes, "small", sink + " · " + status.replaceAll("_", " "));
      }
      for (const split of splits) {
        const f = branch.finding[split],
          b = branch.baseline[split];
        const panel = add(part("measures"), "div", "", "measure");
        add(panel, "h3", label(split));
        const metric = (name: string, value: string, issue = false) => {
          const row = add(panel, "div", "", "top");
          add(row, "span", name);
          add(row, "b", value, issue ? "wrong" : "");
        };
        metric(
          "Target exchanges",
          f.exchanged_directions + " / " + f.planned_directions,
          f.exchanged_directions !== f.planned_directions,
        );
        const bar = add(panel, "progress", "") as HTMLProgressElement;
        bar.setAttribute("aria-label", label(split) + " target exchanges");
        bar.max = f.planned_directions;
        bar.value = f.exchanged_directions;
        metric(
          "Failed controls",
          String(f.failed_controls.length),
          !!f.failed_controls.length,
        );
        metric(
          "Outside changes",
          String(f.complement_changes.length),
          !!f.complement_changes.length,
        );
        metric("Native correct", b.native_correct + " / " + b.native_total);
        const d = add(part("decisions"), "details", "");
        add(
          d,
          "summary",
          label(split) + " decisions · " + branch.rows[split].length + " pairs",
        );
        const table = add(d, "table", "");
        const tr = add(table, "tr", "");
        const keys = [
          "native",
          "identity",
          branch.site,
          "except-" + branch.site,
          "full",
        ];
        for (const title of [
          "Pair",
          "Reference",
          "Native",
          "Identity",
          "Swap",
          "Outside",
          "Full",
        ])
          add(tr, "th", title);
        for (const row of branch.rows[split]) {
          const line = add(table, "tr", "");
          add(line, "th", row.id + " · " + row.role);
          add(line, "td", row.expected);
          for (const k of keys) add(line, "td", row.decisions[k]!.join(" / "));
        }
      }
    }
  }
  function complete(id: string, graph: LabGraph, result: LabResult) {
    const saved = { id, graph, result };
    history.unshift(saved);
    history.length = Math.min(20, history.length);
    report(saved);
    set("jobState", "Completed · " + id + " · See Results");
    if (!el("workbench").hidden && !el("canvasPage").hidden) {
      button("resultsTab").click();
      button("resultsTab").focus();
    }
  }
  button("runGraph").onclick = async () => {
    if (busy || warning()) return;
    const snapshot = clone(graph);
    busy = true;
    draw(false);
    set("jobState", "Submitting graph…");
    let id = "";
    try {
      validateGraph(snapshot);
      if (!online) {
        const result = offlineExperiment(snapshot);
        complete("Test " + ++localRun, snapshot, result);
        return;
      }
      id = (await api("runs", JSON.stringify(snapshot))).id;
      while (true) {
        const job = await api("runs/" + id);
        if (job.state === "failed") throw Error(job.error);
        if (job.state === "completed") {
          complete(id, snapshot, job.result);
          break;
        }
        set("jobState", `${id.slice(0, 8)} · ${job.progress}`);
        await new Promise((resolve) => setTimeout(resolve, 750));
      }
    } catch (err) {
      set(
        "jobState",
        `${id ? id + " · " : ""}${(err as Error).message || "Check the graph settings and rerun."}`,
      );
      if (!el("workbench").hidden && !el("canvasPage").hidden)
        el("jobState").scrollIntoView({ block: "nearest" });
    } finally {
      busy = false;
      draw(false);
    }
  };
  layoutGraph(graph.nodes);
  draw();
  const offline = () => {
    set(
      "jobState",
      "Synthetic graphs run in this tab. Save your graph and results before closing.",
    );
    set("runnerState", "Runs offline");
  };
  if (location.hostname === "127.0.0.1" && location.pathname === "/") {
    busy = true;
    draw(false);
    set("jobState", "Connecting to the local runner…");
    api("info")
      .then((info) => {
        if (!Array.isArray(info.pins)) throw Error();
        pins = info.pins;
        online = true;
        set("localStatus", "Local runner");
        el("localStatus").classList.add("connected");
        set("runnerState", "Local runner connected");
        set(
          "jobState",
          "Runs on this computer. Graphs and prompts are saved in the run directory.",
        );
        draw();
      })
      .catch(() => {
        set("localStatus", "Disconnected");
        set("runnerState", "Runner unavailable");
        set(
          "jobState",
          "No experiment was submitted. Restart the runner and reload, or open the offline page for synthetic tests.",
        );
      })
      .finally(() => {
        // Never silently substitute browser simulation for a requested runner job.
        busy = !online;
        draw(false);
      });
  } else offline();
  function loadRefund({ active, weights }: ReturnType<typeof quickSettings>) {
    remember();
    const trials = (amount: number): LabPanel["discovery"] => [
      {
        id: "refund-" + amount,
        role: "target",
        expected: "A",
        pattern: ["A", "B"],
        left: "$" + amount + " order",
        right: "$" + amount + " gift",
      },
      {
        id: "check-" + amount,
        role: "control",
        expected: "A",
        pattern: ["A", "A"],
        left: "$" + amount + " item",
        right: "$" + amount + " goods",
      },
    ];
    const p = {
      contrast: "Refund note: order versus gift. A = pass, B = review.",
      discovery: trials(42),
      replication: trials(68),
    };
    Object.assign(find("model-1").config, { weights, cue: "gift" });
    find("prompts-2").config = inputs(p, false);
    find("controls-3").config = inputs(p, true);
    selected = "intervention-4";
    find(selected).config.window = [active, active];
    draw();
    set(
      "jobState",
      "Refund test loaded. A means pass, B means review. Run graph to check both amounts and controls.",
    );
  }
  return { refresh: () => draw(false), loadRefund };
}
