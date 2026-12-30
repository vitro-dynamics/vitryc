function initQuick() {
  const channels = Array.from({ length: 8 }, (_, i) => i);
  let active = 3,
    signal = 3,
    blind = false,
    swapped = false;
  const attempts = new Map<number, boolean>();
  const names: Record<string, string> = { A: "Pass", B: "Review" };
  function pair(mask: (index: number) => boolean, fresh = false) {
    const amount = fresh ? 68 : 42;
    return cueAnswers(
      { cue: "gift", weights: channels.map((i) => Number(i === signal)) },
      [`$${amount} order`, `$${amount} gift`],
      1,
      fresh,
      mask,
    );
  }
  function draw() {
    const original = pair(() => false);
    const answers = swapped ? pair((i) => i === active) : original;
    const hit = answers[0] !== original[0];
    set("q-phase", swapped ? `After swap · ${active}` : "Before swap");
    for (const [i, key] of ["left", "right"].entries()) {
      const verdict = names[answers[i]!]!;
      set("q-" + key, verdict);
      el("q-" + key).classList.toggle("q-review", verdict === "Review");
      set(
        "q-old-" + key,
        !swapped ? "" : hit ? "Was " + names[original[i]!] : "No change",
      );
    }
    for (const i of channels) {
      const b = button("q-c" + i);
      b.setAttribute("aria-pressed", String(i === active));
      b.setAttribute(
        "aria-label",
        `Channel ${i}` +
          (attempts.has(i)
            ? attempts.get(i)
              ? ", changed both decisions"
              : ", no change"
            : ""),
      );
      b.classList.toggle("q-tested", attempts.has(i));
      for (const wire of Array.from(
        el("quick").querySelectorAll(`[data-channel="${i}"]`),
      ))
        wire.classList.toggle("q-picked", active === i);
    }
    set(
      "q-step",
      blind ? "Blind test" : swapped ? "Test complete" : "Guided swap",
    );
    set(
      "q-title",
      blind && !attempts.size
        ? "Find the signal"
        : `${swapped ? "Tested" : "Try"} channel ${active}`,
    );
    set(
      "q-help",
      blind && !attempts.size
        ? "The signal moved. Pick any numbered channel and swap its values."
        : swapped
          ? "Compare both decisions with the original pair."
          : "Swap this channel’s values between refunds. The notes stay the same.",
    );
    set("q-action", swapped ? "Show original" : `Swap channel ${active}`);
    const result = el("q-result");
    result.replaceChildren();
    result.classList.remove("q-found");
    if (swapped) {
      const repeated =
        pair((i) => i === active, true).join() ===
        original.slice().reverse().join();
      const outside = [false, true].every(
        (fresh) => pair((i) => i !== active, fresh).join() === original.join(),
      );
      const found = hit && repeated && outside;
      add(
        result,
        "strong",
        found
          ? `Channel ${active} carried the signal.`
          : "The decisions stayed put.",
      );
      add(
        result,
        "p",
        found
          ? "The flag moved from B to A at $42 and $68. Swapping the other seven channels had no effect."
          : "The flag stayed with “gift”. Pick another numbered channel and swap again.",
      );
      result.classList.toggle("q-found", found);
    } else {
      add(result, "strong", "What to watch");
      add(
        result,
        "p",
        blind
          ? "Only one channel moves the flag. Try a number in the diagram."
          : "If the flag moves from B to A, this channel carries the signal.",
      );
    }
    el("q-trials").hidden = !attempts.size;
    const log = el("q-log");
    log.replaceChildren();
    log.scrollTop = 0;
    for (const [index, worked] of [...attempts].reverse()) {
      const item = choice(log, "", index === active && swapped, () => {
        active = index;
        swapped = true;
        draw();
        button("q-swap").focus();
      });
      add(item, "span", `Channel ${index}`);
      add(item, "b", worked ? "Flipped" : "No change");
    }
  }
  function pickChannel(i: number) {
    active = i;
    swapped = false;
    draw();
  }
  const ns = "http://www.w3.org/2000/svg";
  for (const side of ["up", "down"]) {
    const svg = document.createElementNS(ns, "svg");
    svg.setAttribute("viewBox", "0 0 800 100");
    svg.setAttribute("preserveAspectRatio", "none");
    svg.setAttribute("aria-hidden", "true");
    el("q-" + side).append(svg);
    for (const i of channels)
      for (const center of [195, 605]) {
        const x = i * 100 + 50;
        const path = document.createElementNS(ns, "path");
        path.setAttribute(
          "d",
          side === "up"
            ? `M${x} 100 C${x} 47 ${center} 68 ${center} 0`
            : `M${x} 0 C${x} 53 ${center} 32 ${center} 100`,
        );
        path.setAttribute("vector-effect", "non-scaling-stroke");
        path.dataset.channel = String(i);
        svg.append(path);
      }
  }
  channels.forEach((i) => {
    const b = choice(el("q-channels"), String(i), false, () => pickChannel(i));
    b.id = "q-c" + i;
    b.onkeydown = (event) => {
      if (!["ArrowLeft", "ArrowRight"].includes(event.key)) return;
      event.preventDefault();
      const next = (i + (event.key === "ArrowLeft" ? 7 : 1)) % 8;
      pickChannel(next);
      button("q-c" + next).focus();
    };
  });
  button("q-swap").onclick = () => {
    swapped = !swapped;
    if (swapped) {
      attempts.delete(active);
      attempts.set(
        active,
        pair((i) => i === active)[0] !== pair(() => false)[0],
      );
    }
    draw();
  };
  button("q-new").onclick = () => {
    signal = (signal + 1 + Math.floor(Math.random() * 7)) % 8;
    attempts.clear();
    blind = true;
    pickChannel(0);
    button("q-c0").focus();
  };
  button("q-reset").onclick = () => {
    signal = 3;
    attempts.clear();
    blind = false;
    pickChannel(3);
  };
  draw();
  return () => ({ active, weights: channels.map((i) => Number(i === signal)) });
}
