// Same two-input cue experiment as lab.neural.canvas._simulate. No model downloads or I/O.
type CueConfig = { cue: string; weights: number[] };
function cueAnswers(
  model: CueConfig,
  inputs: string[],
  gain: number,
  fresh: boolean,
  swap: (i: number) => boolean,
) {
  const bits = inputs.map((input) => Number(input.includes(model.cue)));
  return [0, 1].map((side) => {
    const signal = model.weights.reduce(
      (sum, w, i) => sum + w * bits[side ^ Number(swap(i))]!,
      0,
    );
    return gain * signal < (fresh ? 0.47 : 0.44) ? "A" : "B";
  });
}

function offlineExperiment(graph: LabGraph): LabResult {
  const branches = graph.nodes.filter((n) => n.kind === "intervention");
  if (!branches.length || branches.length > 4)
    throw Error("Connect one to four interventions.");
  const run = (step: LabNode): Branch => {
    function source(kind: LabKind) {
      const input = graph.nodes.find(
        (n) =>
          n.kind === kind &&
          graph.edges.some(([a, b]) => a === n.id && b === step.id),
      );
      if (!input) throw Error(`Connect ${kind} to ${step.id}.`);
      return input.config;
    }
    const model = source("model"),
      controls = source("controls"),
      prompts = source("prompts");
    if (model.pin !== "synthetic")
      throw Error("Use the local Python runner for checkpoints.");
    if (!String(model.cue).trim() || [...String(model.cue)].length > 80)
      throw Error("Use a cue of 1–80 characters.");
    const [lo, hi] = (step.config.window ?? [3, 3]) as [number, number];
    if (lo < 0 || lo > hi || hi > 7) throw Error("Choose channels 0–7.");
    const site = `blocks-${lo}-${hi}`;
    const pairs = (key: Split) => [
      ...(prompts[key] as LabPanel[Split]),
      ...(controls[key] as LabPanel[Split]),
    ];
    const panel = {
      contrast: String(prompts.contrast),
      discovery: pairs("discovery"),
      replication: pairs("replication"),
    };
    const issue = designer.check(panel).errors[0];
    if (issue) throw Error(issue.text);
    function measure(split: Split) {
      let native_correct = 0,
        brokenBaseline = false,
        missed = false,
        exchanged_directions = 0,
        planned_directions = 0;
      const failed_controls: string[] = [],
        complement_changes: string[] = [];
      const rows = panel[split].map(
        ({ id, role, left, right, pattern, expected }) => {
          const pair = (mask: (i: number) => boolean) =>
            cueAnswers(
              model as CueConfig,
              [left, right],
              role === "control" ? Number(controls.gain) : 1,
              split === "replication",
              mask,
            );
          const native = pair(() => false),
            full = pair(() => true),
            selected = pair((i) => i >= lo && i <= hi),
            other = pair((i) => i < lo || i > hi);
          native_correct += native.filter((v) => v === expected).length;
          if (other.join() !== native.join()) complement_changes.push(id);
          if (role === "control") {
            if (native.join() !== pattern.join()) brokenBaseline = true;
            if ([...native, ...selected, ...other].some((v) => v !== expected))
              failed_controls.push(id);
          } else {
            planned_directions += 2;
            if (native.join() !== pattern.join()) missed = true;
            else
              exchanged_directions += selected.filter(
                (v, i) => v === full[i],
              ).length;
          }
          return {
            id,
            role,
            expected,
            pattern,
            decisions: {
              native,
              identity: native,
              full,
              [site]: selected,
              ["except-" + site]: other,
            },
          };
        },
      );
      const finding = {
        exchanged_directions,
        planned_directions,
        failed_controls,
        complement_changes,
      };
      return {
        rows,
        finding,
        baseline: { native_correct, native_total: 2 * rows.length },
        brokenBaseline,
        missed,
      };
    }
    const a = measure("discovery"),
      b = measure("replication"),
      both = [a, b];
    const outcome = both.some((p) => p.missed)
      ? "baseline_pattern_incomplete"
      : both.some((p) => p.brokenBaseline)
        ? "baseline_controls_failed"
        : both.some(
              ({ finding: f }) =>
                f.failed_controls.length ||
                f.exchanged_directions !== f.planned_directions,
            )
          ? "unresolved"
          : both.some((p) => p.finding.complement_changes.length)
            ? "multiple_paths_possible"
            : "replicated_exchange";
    const baseline = both.every(
      (p) => p.baseline.native_correct === p.baseline.native_total,
    )
      ? "baseline_correct"
      : "baseline_errors";
    const evaluations = Object.fromEntries(
      graph.edges
        .filter(([k]) => k === step.id)
        .map(([, id]) => [
          id,
          graph.nodes.find((n) => n.id === id)!.config.rule === "baseline"
            ? baseline
            : outcome,
        ]),
    );
    return {
      id: step.id,
      model: "synthetic-cue",
      revision: "1",
      contrast: panel.contrast,
      site,
      evaluations,
      rows: { discovery: a.rows, replication: b.rows },
      baseline: { discovery: a.baseline, replication: b.baseline },
      finding: { discovery: a.finding, replication: b.finding },
    };
  };
  return { branches: branches.map(run) };
}
