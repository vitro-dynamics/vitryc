// Interactive version of neural_lab/calibration.py. Decisions, not weights, go to the scorer.
function initBench() {
  const sites = Array.from({ length: 8 }, (_, i) => `channel-${i}`);
  const input = (id: string) => el(id) as HTMLInputElement;
  const fmt = (n: number) => n.toFixed(2);
  const weight = input("weight"),
    gain = input("gain");
  let weights: number[] = [],
    channel = 3,
    sequence = 0;
  type Config = {
    weights: number[];
    gain: number;
    preset: string;
    channel: number;
  };
  const config = (): Config => ({
    weights: [...weights],
    gain: Number(gain.value) / 100,
    preset: select("preset").value,
    channel,
  });
  type Pair = {
    id: string;
    role: string;
    expected: string;
    pattern: string[];
    decisions: Record<string, string[]>;
  };

  function sample(c: Config, row: number, fresh: boolean, mask: number[]) {
    const margin = 0.44 + 0.02 * row + (fresh ? 0.03 : 0);
    return [0, 1].map((side) => {
      const sum = c.weights.reduce(
        (s, w, i) =>
          s + Math.max(0, (side ^ (row % 2) ^ Number(mask.includes(i))) * w),
        0,
      );
      return margin - (row < 2 ? 1 : c.gain) * sum;
    });
  }
  const answer = (value: number) => (value > 0 ? "A" : "B");
  function measure(c: Config, fresh: boolean): Pair[] {
    const all = sites.map((_, i) => i);
    return [0, 1, 2, 3].map((row) => {
      const pair = (mask: number[]) => sample(c, row, fresh, mask).map(answer);
      const decisions: Record<string, string[]> = {
        native: pair([]),
        identity: pair([]),
        full: pair(all),
      };
      sites.forEach((s, i) => {
        decisions[s] = pair([i]);
        decisions["except-" + s] = pair(all.filter((j) => j !== i));
      });
      return {
        id: (fresh ? "fresh-" : "seed-") + row,
        role: row < 2 ? "target" : "control",
        expected: "A",
        pattern: row === 0 ? ["A", "B"] : row === 1 ? ["B", "A"] : ["A", "A"],
        decisions,
      };
    });
  }
  function evaluate(rows: Pair[], key: string) {
    let moved = 0,
      missed = 0,
      broken = 0,
      outside = 0;
    for (const row of rows) {
      const d = row.decisions,
        base = d.identity!,
        tested = d[key]!,
        rest = d["except-" + key]!;
      if (rest.join() !== base.join()) outside++;
      if (row.role === "control") {
        if ([...base, ...tested, ...rest].some((v) => v !== row.expected))
          broken++;
      } else if (base.join() !== row.pattern.join()) missed++;
      else moved += tested.filter((v, i) => v === d.full![i]).length;
    }
    return {
      moved,
      missed,
      broken,
      outside,
      pass: moved === 4 && !broken && !outside,
    };
  }
  function experiment(c: Config) {
    const study = {
      format: "vitryc-exchange-v1",
      model: "synthetic",
      revision: "1",
      contrast:
        "Paired nuisance bit · weights " +
        c.weights.map(fmt).join(",") +
        " · control gain " +
        fmt(c.gain),
      sites,
      discovery: measure(c, false),
      replication: measure(c, true),
    };
    const scores = sites.map(
      (key) =>
        [
          evaluate(study.discovery, key),
          evaluate(study.replication, key),
        ] as const,
    );
    const passing = sites.filter((_, i) => scores[i]!.every((s) => s.pass));
    return { c, n: ++sequence, study, scores, passing };
  }
  type RunResult = ReturnType<typeof experiment>;
  const history: RunResult[] = [];
  let current: RunResult | undefined;

  function preview() {
    const c = config();
    weight.value = String(Math.round(weights[channel]! * 100));
    set("weightValue", fmt(weights[channel]!));
    set("gainValue", fmt(c.gain));
    set("channelName", sites[channel]!);
    const native = sample(c, 0, false, []),
      swap = sample(c, 0, false, [channel]);
    set(
      "flip",
      native.map(answer).join(" / ") + " → " + swap.map(answer).join(" / "),
    );
    set(
      "probe",
      `Channel ${channel} · after swap, left score ${fmt(swap[0]!)}, right ${fmt(swap[1]!)}. Positive gives A, otherwise B.`,
    );
    const dirty =
      !current ||
      current.c.gain !== c.gain ||
      current.c.weights.join() !== c.weights.join();
    set("pending", dirty ? "Not run yet" : `Matches run ${current!.n}`);
    for (const [i, w] of weights.entries()) {
      const b = button("unit-" + i);
      b.setAttribute("aria-pressed", String(channel === i));
      b.setAttribute("aria-label", `Channel ${i}, weight ${fmt(w)}`);
      b.classList.toggle("on", w > 0);
      b.lastElementChild!.textContent = fmt(w);
      for (const dir of ["up", "down"]) {
        const path = el("wire-" + dir + i);
        path.setAttribute("stroke", w ? "#ff783c" : "#545852");
        path.setAttribute("stroke-width", String(1 + 2 * w));
      }
    }
    if (current) showScore(current, dirty);
  }
  function showScore(run: RunResult, dirty: boolean) {
    const [first, second] = run.scores[channel]!;
    button("saveStudy").disabled = dirty;
    set(
      "resultIndex",
      `Run ${run.n} · ${dirty ? "previous settings" : "completed"} · 304 decisions`,
    );
    set(
      "conclusion",
      run.passing.length
        ? "Replicated exchange: " + run.passing.join(", ")
        : "No selective channel found",
    );
    const both = [first, second];
    const reason = both.some((s) => s.missed)
      ? "The original target pattern did not recur."
      : both.some((s) => s.broken)
        ? "At least one control was wrong. The effect is not selective."
        : both.some((s) => s.moved < 4)
          ? "Swapping this channel alone did not move every target decision."
          : both.some((s) => s.outside)
            ? "Other channels can also move a decision."
            : "All target decisions exchanged on both panels. Controls held and outside swaps changed nothing.";
    set(
      "diagnosis",
      `Channel ${channel} at weight ${fmt(run.c.weights[channel]!)} · ${reason}`,
    );
    const box = el("benchStats");
    box.replaceChildren();
    const table = add(box, "table", "");
    const header = add(add(table, "thead", ""), "tr", "");
    for (const name of ["Test", "Discovery", "Replication"])
      add(header, "th", name);
    const body = add(table, "tbody", "");
    for (const [key, title, limit] of [
      ["moved", "Target flips", 4],
      ["missed", "Missed patterns", 2],
      ["broken", "Failed controls", 2],
      ["outside", "Outside changes", 4],
    ] as const) {
      const tr = add(body, "tr", "");
      add(tr, "th", title);
      for (const score of both)
        add(
          tr,
          "td",
          `${score[key]} / ${limit}`,
          score[key] === (key === "moved" ? 4 : 0) ? "right" : "wrong",
        );
    }
  }
  function restore(r: RunResult) {
    current = r;
    weights = [...r.c.weights];
    gain.value = String(Math.round(100 * r.c.gain));
    channel = r.c.channel;
    select("preset").value = r.c.preset;
    const list = el("experiments");
    list.replaceChildren();
    for (const item of history) {
      const link = choice(
        list,
        `#${item.n} · ${item.passing.join(", ") || "No selective channel"}`,
        item === r,
        () => {
          restore(item);
          button("experiment-" + item.n).focus();
        },
      );
      link.id = "experiment-" + item.n;
    }
    preview();
  }
  function execute() {
    const result = experiment(config());
    history.unshift(result);
    if (history.length > 20) history.pop();
    restore(result);
    set(
      "pending",
      "Run " +
        result.n +
        " · " +
        (result.passing.join(", ") || "no selective channel"),
    );
  }
  function reset() {
    const preset = select("preset").value;
    channel = 3;
    weights = sites.map((_, i) =>
      preset === "clean"
        ? 0
        : preset === "distributed"
          ? [1, 3, 6].includes(i)
            ? 0.33
            : 0
          : Number(i === channel),
    );
    gain.value = preset === "collateral" ? "100" : "0";
    preview();
  }
  for (const dir of ["up", "down"]) {
    const ns = "http://www.w3.org/2000/svg";
    const svg = document.createElementNS(ns, "svg");
    svg.setAttribute("viewBox", "0 0 800 90");
    svg.setAttribute("preserveAspectRatio", "none");
    svg.setAttribute("aria-hidden", "true");
    el("wires-" + dir).append(svg);
    sites.forEach((_, i) => {
      const x = 50 + 100 * i;
      const path = document.createElementNS(ns, "path");
      path.id = "wire-" + dir + i;
      path.setAttribute(
        "d",
        dir === "up"
          ? `M${x} 90 C${x} 40 400 52 400 0`
          : `M400 90 C400 38 ${x} 50 ${x} 0`,
      );
      path.setAttribute("vector-effect", "non-scaling-stroke");
      svg.append(path);
    });
  }
  sites.forEach((_, i) => {
    const b = choice(el("units"), "", false, () => {
      channel = i;
      preview();
    });
    b.id = "unit-" + i;
    add(b, "b", String(i));
    add(b, "small", "");
  });
  weight.oninput = () => {
    weights[channel] = Number(weight.value) / 100;
    preview();
  };
  gain.oninput = preview;
  select("preset").onchange = reset;
  button("reset").onclick = reset;
  button("execute").onclick = execute;
  button("saveStudy").onclick = () => {
    if (current) saveJson(current.study, "study.json");
  };
  reset();
  execute();
  return config;
}
