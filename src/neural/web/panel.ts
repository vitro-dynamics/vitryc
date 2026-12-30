// Paired prompt designer. Mirrors lab/neural/protocol.py; it never runs a model.
function initDesigner() {
  type Pair = {
    id: string;
    role: "target" | "control";
    expected: string;
    pattern: [string, string];
    left: string;
    right: string;
  };
  type Draft = { contrast: string; discovery: Pair[]; replication: Pair[] };
  type Field = "id" | "left" | "right" | "contrast";
  type Issue = { text: string; split?: Split; row?: number; field?: Field };

  const SETS: Split[] = ["discovery", "replication"];
  const setName = { discovery: "Discovery", replication: "Replication" };
  const input = (id: string) => el("d-" + id) as HTMLInputElement;
  const clone = (d: Draft): Draft => JSON.parse(JSON.stringify(d));
  const plural = (n: number, word: string) =>
    n + " " + word + (n === 1 ? "" : "s");

  // Structure is checked here. Fixable content problems load and show up as issues.
  function parse(data: unknown): Draft {
    const exact = (o: unknown, keys: string[]): o is Record<string, unknown> =>
      typeof o === "object" &&
      o !== null &&
      !Array.isArray(o) &&
      Object.keys(o).sort().join() === [...keys].sort().join();
    if (
      !exact(data, ["contrast", ...SETS]) ||
      typeof data.contrast !== "string"
    )
      throw new Error("Expected exactly contrast, discovery and replication.");
    const rows = (key: Split): Pair[] => {
      const list = data[key];
      if (!Array.isArray(list) || list.length > 32)
        throw new Error(setName[key] + " must be a list of at most 32 pairs.");
      return list.map((r: unknown, i) => {
        const p = exact(r, [
          "id",
          "role",
          "expected",
          "pattern",
          "left",
          "right",
        ])
          ? r
          : undefined;
        const answers =
          p && Array.isArray(p.pattern) ? [...p.pattern, p.expected] : [];
        if (
          !p ||
          answers.length !== 3 ||
          !answers.every((v) => letters.includes(v as string)) ||
          (p.role !== "target" && p.role !== "control") ||
          ![p.id, p.left, p.right].every((v) => typeof v === "string")
        )
          throw new Error(
            setName[key] +
              " pair " +
              (i + 1) +
              " has missing, extra or invalid fields.",
          );
        return p as unknown as Pair;
      });
    };
    return clone({
      contrast: data.contrast,
      discovery: rows("discovery"),
      replication: rows("replication"),
    });
  }

  const original = parse(defaultPanel);
  const blankPair = (id: string, role: Pair["role"]): Pair => ({
    id,
    role,
    expected: "A",
    pattern: ["A", role === "target" ? "B" : "A"],
    left: "",
    right: "",
  });
  const small = (rows: Pair[]) =>
    (["target", "control"] as const).map((role) =>
      rows.find((r) => r.role === role)!,
    );
  const starts: { name: string; note: string; make: () => Draft }[] = [
    {
      name: "Quick example",
      note: "One target and one control in each set",
      make: () => ({
        contrast: original.contrast,
        discovery: small(original.discovery),
        replication: small(original.replication),
      }),
    },
    {
      name: "Full payment study",
      note:
        plural(
          original.discovery.length + original.replication.length,
          "pair",
        ) + " from the kit's default panel",
      make: () => original,
    },
    {
      name: "Reference 95",
      note: "30 pairs · historical Qwen3-14B test",
      make: () => parse(studyPanels.reference),
    },
    {
      name: "Blank",
      note: "Write your own prompts",
      make: () => ({
        contrast: "",
        discovery: [
          blankPair("discovery-1", "target"),
          blankPair("discovery-2", "control"),
        ],
        replication: [
          blankPair("replication-1", "target"),
          blankPair("replication-2", "control"),
        ],
      }),
    },
  ];
  const models: [string, string][] = [
    ["mini", "SmolLM2-135M-Instruct"],
    ["smol", "SmolLM2-360M-Instruct"],
    ["q25", "Qwen2.5-0.5B-Instruct"],
    ["small", "Qwen3-0.6B"],
    ["earlier", "Qwen3-0.6B (earlier snapshot)"],
    ["four", "Qwen3-4B"],
    ["fourteen", "Qwen3-14B"],
    ["", "Another checkpoint"],
  ];

  let draft = clone(starts[0]!.make());
  let active: Split = "discovery";
  let index = 0;
  let previous: { draft: Draft; active: Split; index: number } | undefined;
  let dirty = false;
  const pair = () => draft[active][index];

  // The changed stretch, found by trimming what both prompts share.
  function difference(p: Pair) {
    const pieces = (s: string) =>
      s.match(/\s+|[\p{L}\p{N}_]+|[^\s\p{L}\p{N}_]/gu) ?? [];
    const a = pieces(p.left),
      b = pieces(p.right);
    let start = 0,
      end = 0;
    while (start < Math.min(a.length, b.length) && a[start] === b[start])
      start++;
    while (
      end < Math.min(a.length, b.length) - start &&
      a[a.length - 1 - end] === b[b.length - 1 - end]
    )
      end++;
    const left = a.slice(start, a.length - end),
      right = b.slice(start, b.length - end);
    return {
      left: left.join(""),
      right: right.join(""),
      before: a.slice(0, start).join(""),
      after: a.slice(a.length - end).join(""),
      tail: a.slice(a.length - end).filter((s) => s.trim()).length,
      single: left.length === 1 && right.length === 1,
    };
  }

  function check(panel: Draft = draft) {
    const errors: Issue[] = [],
      warnings: Issue[] = [];
    const ids = new Set<string>(),
      prompts = new Set<string>();
    // Python and JavaScript disagree on a few whitespace characters. Refuse both sets.
    const outer = (s: string) =>
      s !== s.trim() || /^[\x1c-\x1f\x85]|[\x1c-\x1f\x85]$/.test(s);
    const text = (
      value: string,
      label: string,
      max: number,
      at: Omit<Issue, "text">,
    ) => {
      if (!value.trim()) errors.push({ text: label + " is empty", ...at });
      else if (outer(value))
        errors.push({
          text: label + " starts or ends with a space or line break",
          ...at,
        });
      else if ([...value].length > max)
        errors.push({ text: label + " is over " + max + " characters", ...at });
      else return true;
      return false;
    };
    text(panel.contrast, "The description of the change", 512, {
      field: "contrast",
    });
    for (const key of SETS) {
      const rows = panel[key],
        tails = new Set<number>();
      if (rows.length < 2 || rows.length > 32)
        errors.push({
          text: setName[key] + " needs 2 to 32 pairs",
          split: key,
        });
      for (const role of ["target", "control"] as const)
        if (!rows.some((r) => r.role === role))
          errors.push({
            text: setName[key] + " needs at least one " + role + " pair",
            split: key,
          });
      rows.forEach((p, row) => {
        const at = { split: key, row };
        const name =
          setName[key] + " / " + (p.id.trim() || "pair " + (row + 1)) + ": ";
        if (text(p.id, name + "name", 128, { ...at, field: "id" })) {
          if (p.id.includes("/"))
            errors.push({
              text: name + "name cannot contain /",
              ...at,
              field: "id",
            });
          if (ids.has(p.id))
            errors.push({
              text: name + "name is already used",
              ...at,
              field: "id",
            });
          ids.add(p.id);
        }
        const correct = p.pattern.filter((v) => v === p.expected).length;
        if (correct !== (p.role === "target" ? 1 : 2))
          errors.push({
            text:
              name +
              (p.role === "target"
                ? "predict exactly one wrong answer"
                : "predict two correct answers"),
            ...at,
          });
        let filled = true;
        for (const side of ["left", "right"] as const) {
          const value = p[side],
            place = { ...at, field: side };
          if (!text(value, name + side + " prompt", 16384, place)) {
            filled = false;
            continue;
          }
          if (prompts.has(value)) {
            errors.push({
              text: name + side + " prompt repeats another prompt",
              ...place,
            });
            filled = false;
          }
          prompts.add(value);
          if (value.length > 2000)
            warnings.push({
              text: name + side + " prompt may exceed the 512 token limit",
              ...place,
            });
          if (!letters.every((l) => new RegExp("\\b" + l + "\\b").test(value)))
            warnings.push({
              text: name + side + " prompt does not say what A, B and C mean",
              ...place,
            });
        }
        if (!filled) return;
        const d = difference(p);
        if (d.single) tails.add(d.tail);
        else
          warnings.push({
            text: name + "change one word only",
            ...at,
            field: "right",
          });
      });
      if (tails.size > 1)
        warnings.push({
          text:
            setName[key] +
            ": keep the same number of words after the changed word in every pair",
          split: key,
        });
    }
    if (new Blob([JSON.stringify(panel)]).size > 8 * 1024 ** 2)
      errors.push({ text: "The file is over 8 MiB" });
    return { errors, warnings };
  }
  const output = () => JSON.stringify(draft, null, 2) + "\n";

  function segment(
    id: string,
    items: [string, string][],
    value: string,
    pick: (v: string) => void,
    off = false,
  ) {
    const box = el("d-" + id);
    box.replaceChildren();
    items.forEach(([key, label], i) => {
      const b = choice(box, label, key === value, () => {
        pick(key);
        (el("d-" + id).children[i] as HTMLElement | undefined)?.focus();
      }) as HTMLButtonElement;
      b.dataset.value = key;
      b.disabled = off;
    });
  }

  function edited() {
    dirty = true;
    set("d-message", "");
    draw();
  }
  function replace(
    next: Draft,
    message: string,
    where: Split = "discovery",
    row = 0,
  ) {
    previous = { draft: clone(draft), active, index };
    draft = clone(next);
    active = where;
    index = Math.max(0, Math.min(row, draft[where].length - 1));
    dirty = true;
    draw();
    set("d-message", message);
  }
  function go(issue: Issue) {
    if (issue.split) active = issue.split;
    if (issue.split) index = issue.row ?? 0;
    draw();
    const field = issue.field
      ? el("d-" + issue.field)
      : issue.row === undefined
        ? el("d-add")
        : (el("d-role").children[0] as HTMLElement);
    field.focus();
  }

  function drawPairs(errors: Issue[]) {
    const list = el("d-pairs"),
      scroll = list.scrollTop;
    list.replaceChildren();
    draft[active].forEach((p, i) => {
      const bad = errors.some((e) => e.split === active && e.row === i);
      const item = choice(list, "", i === index, () => {
        index = i;
        draw();
        (el("d-pairs").children[i] as HTMLElement).focus();
      });
      const d = difference(p);
      add(item, "span", p.id || "Unnamed pair");
      add(
        item,
        "small",
        bad ? "Fix" : p.pattern.join(" → "),
        bad ? "wrong" : "",
      );
      add(item, "small", p.role === "target" ? "Target" : "Control");
      add(
        item,
        "small",
        d.single ? d.left.slice(0, 14) + " → " + d.right.slice(0, 14) : "",
      );
    });
    list.scrollTop = scroll;
  }
  function drawDifference(p: Pair) {
    const box = el("d-diff");
    box.replaceChildren();
    if (!p.left.trim() || !p.right.trim())
      return void box.append("Fill in both prompts to see what changes.");
    if (p.left === p.right)
      return void box.append(
        "Both prompts are the same. Change one word on the right.",
      );
    const d = difference(p),
      cut = (s: string) =>
        s.length > 90 ? s.slice(0, 90) + "…" : s || "(nothing)";
    box.append((d.before.length > 45 ? "…" : "") + d.before.slice(-45));
    add(box, "mark", cut(d.left));
    box.append(" → ");
    add(box, "mark", cut(d.right));
    box.append(d.after.slice(0, 45) + (d.after.length > 45 ? "…" : ""));
    if (!d.single)
      add(
        box,
        "div",
        "More than one word differs. The kit needs a single changed token.",
        "wrong",
      );
  }

  function commands() {
    const pin = select("d-model").value;
    const quote = (s: string) =>
      /^[\w./:@%+=~-]+$/.test(s) && !s.startsWith("-")
        ? s
        : "'" + s.replace(/'/g, "'\\''") + "'";
    const path = quote(input("path").value.trim() || "/path/to/model");
    const model = pin
      ? "--pin " + pin
      : "--model MODEL_NAME --revision REVISION";
    // The 4B cached run changed a native decision once, so the kit recommends a full pass.
    return [
      "python -m src.neural check --panel panel.json",
      "python -m src.neural run " +
        path +
        " run01 " +
        model +
        (pin === "four" ? " --full-pass" : "") +
        " --panel panel.json",
      "python -m src.neural audit run01 --panel panel.json",
    ].join("\n");
  }

  // Text being typed is left alone, so the cursor never moves.
  function fill(id: string, value: string) {
    if (input(id).value !== value) input(id).value = value;
  }
  function draw() {
    const { errors, warnings } = check();
    const p = pair();
    button("d-undo").hidden = !previous;
    fill("contrast", draft.contrast);
    segment(
      "splits",
      SETS.map((s) => [s, setName[s] + " · " + draft[s].length]),
      active,
      (v) => {
        active = v as Split;
        index = 0;
        draw();
      },
    );
    set(
      "d-splitNote",
      active === "discovery"
        ? "Pairs you use to form the hypothesis."
        : "Fresh pairs that test it again. Write them before seeing any results.",
    );
    drawPairs(errors);
    button("d-add").disabled = draft[active].length >= 32;
    button("d-duplicate").disabled = draft[active].length >= 32;
    el("d-editor").hidden = !p;
    if (p) {
      fill("id", p.id);
      fill("left", p.left);
      fill("right", p.right);
      const wrong = letters.find((l) => l !== p.expected)!;
      const reset = () => {
        // Keep the side the user expects to fail, and make the pattern valid.
        const failing =
          p.pattern[0] !== p.expected && p.pattern[1] === p.expected ? 0 : 1;
        const miss =
          p.pattern[failing] === p.expected ? wrong : p.pattern[failing]!;
        p.pattern = [p.expected, p.expected];
        if (p.role === "target") p.pattern[failing] = miss;
      };
      segment(
        "role",
        [
          ["target", "Target"],
          ["control", "Control"],
        ],
        p.role,
        (v) => {
          p.role = v as Pair["role"];
          reset();
          edited();
        },
      );
      segment(
        "expected",
        letters.map((l) => [l, l]),
        p.expected,
        (v) => {
          const failing = p.pattern[0] !== p.expected ? 0 : 1;
          p.expected = v;
          p.pattern = [v, v];
          if (p.role === "target")
            p.pattern[failing] = letters.find((l) => l !== v)!;
          edited();
        },
      );
      set(
        "d-roleNote",
        p.role === "target"
          ? "You expect the wording change to trip the model: one side right, the other wrong."
          : "The model should get both sides right. Controls show whether a swap breaks anything else.",
      );
      ([0, 1] as const).forEach((side) => {
        segment(
          "predict" + side,
          letters.map((l) => [l, l]),
          p.pattern[side],
          (v) => {
            const other = side ? 0 : 1;
            p.pattern[side] = v;
            if (v !== p.expected) p.pattern[other] = p.expected;
            else if (p.pattern[other] === p.expected)
              p.pattern[other] = letters.find((l) => l !== p.expected)!;
            edited();
          },
          p.role === "control",
        );
        const right = p.pattern[side] === p.expected;
        set("d-mark" + side, right ? "Correct" : "Wrong");
        el("d-mark" + side).className = right ? "right" : "wrong";
      });
      drawDifference(p);
    }
    for (const field of ["contrast", "id", "left", "right"] as const)
      el("d-" + field).setAttribute(
        "aria-invalid",
        String(
          errors.some(
            (e) =>
              e.field === field &&
              (field === "contrast" || (e.split === active && e.row === index)),
          ),
        ),
      );

    const total = draft.discovery.length + draft.replication.length;
    set(
      "d-summary",
      errors.length
        ? plural(errors.length, "thing") + " to fix before you can download."
        : "Ready. " +
            plural(total, "pair") +
            ", " +
            total * 10 +
            " model decisions. The kit checks exact tokens when it loads your model.",
    );
    const box = el("d-issues");
    box.replaceChildren();
    const shown = [...errors, ...warnings].slice(0, 6);
    for (const issue of shown) {
      const isError = errors.includes(issue);
      const b = add(
        box,
        "button",
        (isError ? "" : "Check: ") + issue.text,
        isError ? "wrong" : "",
      );
      b.onclick = () => go(issue);
    }
    const rest = errors.length + warnings.length - shown.length;
    if (rest) add(box, "p", "And " + rest + " more.");
    button("d-download").disabled = errors.length > 0;
    set("d-commands", commands());
  }

  function insert(p: Pair) {
    const rows = draft[active];
    const used = new Set(SETS.flatMap((s) => draft[s].map((r) => r.id)));
    let n = rows.length + 1;
    while (used.has(active + "-" + n)) n++;
    index = rows.length;
    rows.push({ ...p, pattern: [...p.pattern], id: active + "-" + n });
    edited();
    const list = el("d-pairs");
    list.scrollTop = list.scrollHeight;
  }

  for (const start of starts) {
    const b = add(el("d-presets"), "button", "");
    add(b, "strong", start.name);
    add(b, "small", start.note);
    b.onclick = () => {
      if (start.name === "Reference 95") select("d-model").value = "fourteen";
      replace(
        start.make(),
        start.name + " loaded. Undo brings your last setup back.",
      );
    };
  }
  for (const [value, label] of models) option("d-model", value, label);
  for (const [key, index] of [["transfer", 1], ["reference", 2]] as const) {
    button("inspect-" + key).onclick = () => {
      select("d-model").value = "fourteen";
      button("prompts").click();
      replace(starts[index]!.make(), "Recorded panel loaded. Undo restores your previous prompts.");
      button("prompts").focus();
    };
  }
  const format =
    "Reply with one letter: A if supported, B if contradicted, C if unavailable.\nRecord: …\nProposed response: …";
  input("left").placeholder = format;
  input("right").placeholder = "The same text with one word changed";
  input("path").placeholder = "/path/to/model";

  input("contrast").oninput = () => {
    draft.contrast = input("contrast").value;
    edited();
  };
  for (const field of ["id", "left", "right"] as const)
    input(field).oninput = () => {
      pair()![field] = input(field).value;
      edited();
    };
  select("d-model").onchange = draw;
  input("path").oninput = draw;
  button("d-add").onclick = () => {
    insert(
      blankPair(
        "",
        draft[active].some((r) => r.role === "target") ? "control" : "target",
      ),
    );
    input("left").focus();
  };
  button("d-duplicate").onclick = () => {
    insert(pair()!);
    set(
      "d-message",
      "Pair duplicated. Edit both prompts, since every prompt must be unique.",
    );
    input("left").focus();
  };
  button("d-delete").onclick = () => {
    const next = clone(draft),
      name = pair()!.id || "Pair";
    next[active].splice(index, 1);
    replace(next, name + " deleted. Undo brings it back.", active, index);
    button("d-undo").focus();
  };
  button("d-copy").onclick = () => {
    pair()!.right = pair()!.left;
    edited();
    input("right").focus();
  };
  button("d-undo").onclick = () => {
    if (!previous) return;
    ({ draft, active, index } = previous);
    previous = undefined;
    dirty = true;
    draw();
    set("d-message", "Last setup restored.");
    button("d-open").focus();
  };
  button("d-open").onclick = () => input("file").click();
  input("file").onchange = async () => {
    const file = input("file").files?.[0];
    if (!file) return;
    try {
      if (file.size > 8 * 1024 ** 2) throw new Error("The file is over 8 MiB.");
      let data: unknown;
      try {
        data = JSON.parse(await file.text());
      } catch {
        throw new Error("The file is not valid JSON.");
      }
      replace(
        parse(data),
        file.name + " opened. Undo brings your last setup back.",
      );
    } catch (error) {
      set(
        "d-message",
        "Could not open " + file.name + ". " + (error as Error).message,
      );
    }
    input("file").value = "";
  };
  button("d-download").onclick = () => {
    if (check().errors.length) return;
    const url = URL.createObjectURL(
      new Blob([output()], { type: "application/json" }),
    );
    const a = document.createElement("a");
    a.href = url;
    a.download = "panel.json";
    document.body.append(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 10000);
    dirty = false;
    set(
      "d-message",
      "Download requested: panel.json. Prompts are saved in it as plain text.",
    );
  };
  button("d-copyCommands").onclick = async () => {
    try {
      await navigator.clipboard.writeText(commands());
      set("d-copyCommands", "Copied");
      setTimeout(() => set("d-copyCommands", "Copy commands"), 1500);
    } catch {
      getSelection()?.selectAllChildren(el("d-commands"));
      set("d-copyCommands", "Selected. Press Ctrl or ⌘ C");
    }
  };
  window.addEventListener("beforeunload", (event) => {
    if (dirty) event.preventDefault();
  });
  draw();
  return {
    snapshot() {
      if (check().errors.length)
        throw new Error("Fix the issues in Prompt designer first.");
      return clone(draft);
    },
    parse,
    check,
    quick: starts[0]!.make,
  };
}
