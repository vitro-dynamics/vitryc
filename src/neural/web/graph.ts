type GraphHandlers = {
  select: (id: string) => void;
  move: (id: string, x: number, y: number) => void;
  connect: (from: string, to: string) => void;
  disconnect: (from: string, to: string) => void;
  message: (msg: string) => void;
};

// Logical units are CSS pixels. x and y are a node's top-left corner.
// A function, not a const, so concatenation order never matters.
function graphSize() {
  return { width: 720, height: 556, nodeW: 168, nodeH: 88, edge: 6 };
}
function graphTier(kind: LabKind) {
  return kind === "evaluation" ? 0 : kind === "intervention" ? 1 : 2;
}
function graphWidth(nodes: LabNode[]) {
  const { width, nodeW, edge } = graphSize();
  const counts = [0, 1, 2].map(
    (tier) => nodes.filter((n) => graphTier(n.kind) === tier).length,
  );
  return Math.max(
    width,
    Math.max(...counts) * 180,
    ...nodes.map((n) => n.x + nodeW + edge),
  );
}

function layoutGraph(nodes: LabNode[]): void {
  const { width, nodeW } = graphSize();
  const order: LabKind[] = ["model", "prompts", "controls"];
  const tiers = [0, 1, 2].map((tier) =>
    nodes
      .filter((n) => graphTier(n.kind) === tier)
      .sort((a, b) => order.indexOf(a.kind) - order.indexOf(b.kind)),
  );
  const full = Math.max(width, ...tiers.map((row) => row.length * 180));
  tiers.forEach((row, tier) => {
    const pitch = row.length > 3 ? 180 : 240;
    const left = (full - (row.length - 1) * pitch - nodeW) / 2;
    row.forEach((node, i) => {
      node.x = left + i * pitch;
      node.y = 32 + tier * 198;
    });
  });
}

function initGraph(
  handlers: GraphHandlers,
): (graph: LabGraph, selected: string) => void {
  type Side = "in" | "out";
  type End = { id: string; side: Side };
  type Point = { x: number; y: number };
  type NodeView = {
    box: HTMLElement;
    body: HTMLButtonElement;
    name: HTMLElement;
    summary: HTMLElement;
    ports: Partial<Record<Side, HTMLButtonElement>>;
  };
  type EdgeView = {
    line: SVGPathElement;
    hit: SVGPathElement;
    cut: HTMLButtonElement;
  };
  const names: Record<LabKind, string> = {
    model: "Model",
    prompts: "Prompts",
    controls: "Controls",
    intervention: "Intervention",
    evaluation: "Evaluation",
  };
  const kinds = Object.keys(names) as LabKind[];
  const { height, nodeW, nodeH, edge } = graphSize();
  const root = el("graph");
  const nodeViews = new Map<string, NodeView>();
  const edgeViews = new Map<string, EdgeView>();
  let graph: LabGraph = { nodes: [], edges: [] };
  let selected = "";
  let pending: End | undefined;
  let cursor: Point | undefined;
  let gesture:
    | { id: string; side?: Side; start: Point; grab: Point; active: boolean }
    | undefined;
  let dragged: (Point & { id: string }) | undefined;
  let swallowClick = false;
  let centred = false;

  function make(tag: string, cls: string, parent: Element): HTMLElement {
    const node = document.createElement(tag);
    node.className = cls;
    parent.append(node);
    return node;
  }
  function makeButton(cls: string, parent: Element) {
    const node = document.createElement("button");
    node.type = "button";
    node.className = cls;
    parent.append(node);
    return node;
  }
  function makePath(cls: string) {
    const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
    path.setAttribute("class", cls);
    svg.append(path);
    return path;
  }

  root.classList.add("g-root");
  root.replaceChildren();
  const scroller = make("div", "g-scroll", root);
  const canvas = make("div", "g-canvas", scroller);
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("aria-hidden", "true");
  canvas.append(svg);
  const preview = makePath("g-preview");
  const empty = make("div", "g-empty", canvas);
  empty.textContent = "Empty canvas. Add a node to begin.";
  const hint = make("div", "g-hint", root);
  hint.id = "graph-hint";

  const find = (id: string) => graph.nodes.find((n) => n.id === id);
  const place = (node: LabNode): Point =>
    dragged?.id === node.id ? dragged : node;
  const wired = (from: string, to: string) =>
    graph.edges.some(([a, b]) => a === from && b === to);
  function label(node: LabNode) {
    const same = graph.nodes.filter((n) => n.kind === node.kind);
    return same.length > 1
      ? `${names[node.kind]} ${same.indexOf(node) + 1}`
      : names[node.kind];
  }
  function port(node: LabNode, side: Side): Point {
    const { x, y } = place(node);
    return { x: x + nodeW / 2, y: side === "out" ? y : y + nodeH };
  }
  function pair(end: End, id: string): [string, string] {
    return end.side === "out" ? [end.id, id] : [id, end.id];
  }
  function allowed(end: End, id: string) {
    const [from, to] = pair(end, id).map(find);
    return !!from && !!to && wireAllowed(from.kind, to.kind);
  }
  const ready = (end: End, id: string) =>
    allowed(end, id) && !wired(...pair(end, id));

  // Curves leave an output upward and arrive at an input from below.
  function controls(a: Point, b: Point): [Point, Point, Point, Point] {
    const bend = Math.max(44, Math.abs(a.y - b.y) / 2);
    return [a, { x: a.x, y: a.y - bend }, { x: b.x, y: b.y + bend }, b];
  }
  function curve(a: Point, b: Point) {
    const [p, q, r, s] = controls(a, b);
    return `M${p.x} ${p.y}C${q.x} ${q.y} ${r.x} ${r.y} ${s.x} ${s.y}`;
  }
  function along(a: Point, b: Point, t: number): Point {
    const [p, q, r, s] = controls(a, b);
    const u = 1 - t;
    const mix = (k: "x" | "y") =>
      u ** 3 * p[k] +
      3 * u * u * t * q[k] +
      3 * u * t * t * r[k] +
      t ** 3 * s[k];
    return { x: mix("x"), y: mix("y") };
  }
  function toCanvas(event: MouseEvent): Point {
    const box = canvas.getBoundingClientRect();
    return { x: event.clientX - box.left, y: event.clientY - box.top };
  }
  function clamp(x: number, y: number): Point {
    const limit = (value: number, max: number) =>
      Math.round(Math.max(edge, Math.min(max, value)));
    return {
      x: limit(x, canvas.offsetWidth - nodeW - edge),
      y: limit(y, canvas.offsetHeight - nodeH - edge),
    };
  }

  function arm(end: End) {
    const node = find(end.id);
    if (!node) return;
    pending = end;
    cursor = undefined;
    const open = graph.nodes.some((n) => ready(end, n.id));
    if (!open) {
      pending = undefined;
      handlers.message(`${label(node)} has nothing left to connect to.`);
    } else
      handlers.message(
        `Wiring ${label(node)}. Choose a highlighted connector, or press Escape.`,
      );
    draw();
  }
  function disarm() {
    pending = undefined;
    cursor = undefined;
    draw();
  }
  function finish(id: string) {
    const end = pending;
    if (!end) return;
    disarm();
    if (id === end.id) return;
    const [from, to] = pair(end, id);
    if (ready(end, id)) handlers.connect(from, to);
    else if (wired(from, to)) handlers.message("Those nodes are already connected.");
    else
      handlers.message(
        "Not a valid wire. Inputs feed an Intervention; an Intervention feeds an Evaluation.",
      );
  }
  function cutEdge(from: string, to: string) {
    const view = edgeViews.get(JSON.stringify([from, to]));
    const focused = document.activeElement === view?.cut;
    handlers.disconnect(from, to);
    if (focused && !view?.cut.isConnected)
      nodeViews.get(from)?.ports.out?.focus({ preventScroll: true });
  }

  function beginGesture(event: PointerEvent, id: string, side?: Side) {
    swallowClick = false;
    if (event.button !== 0 || !event.isPrimary) return;
    const target = event.target as Element;
    // On touch, only the grip drags; the rest of a node still pans the canvas.
    if (!side && event.pointerType === "touch" && !target.closest(".g-grip"))
      return;
    const node = find(id);
    if (!node) return;
    const at = toCanvas(event);
    gesture = {
      id,
      side,
      start: { x: event.clientX, y: event.clientY },
      grab: { x: at.x - node.x, y: at.y - node.y },
      active: false,
    };
    (event.currentTarget as Element).setPointerCapture(event.pointerId);
  }
  function moveGesture(event: PointerEvent) {
    if (!gesture) return;
    if (!gesture.active) {
      const far = Math.hypot(
        event.clientX - gesture.start.x,
        event.clientY - gesture.start.y,
      );
      if (far < 5) return;
      gesture.active = true;
      swallowClick = true;
      if (gesture.side) {
        arm({ id: gesture.id, side: gesture.side });
        if (!pending) {
          gesture = undefined;
          return;
        }
      }
    }
    const view = scroller.getBoundingClientRect();
    const travel = event.clientX - gesture.start.x;
    if (travel < -20 && event.clientX < view.left + 32)
      scroller.scrollLeft -= 10;
    else if (travel > 20 && event.clientX > view.right - 32)
      scroller.scrollLeft += 10;
    const at = toCanvas(event);
    if (gesture.side) cursor = at;
    else
      dragged = {
        id: gesture.id,
        ...clamp(at.x - gesture.grab.x, at.y - gesture.grab.y),
      };
    draw();
  }
  function endGesture(event: PointerEvent) {
    const done = gesture;
    gesture = undefined;
    if (!done?.active) return;
    if (done.side) {
      const target = document
        .elementFromPoint(event.clientX, event.clientY)
        ?.closest<HTMLElement>("#graph [data-node]");
      if (target?.dataset.node) finish(target.dataset.node);
      else disarm();
    } else if (dragged) {
      const { id, x, y } = dragged;
      dragged = undefined;
      handlers.move(id, x, y);
      draw();
    }
  }
  function cancelGesture() {
    gesture = undefined;
    dragged = undefined;
    disarm();
  }
  function wireGesture(target: HTMLElement, id: string, side?: Side) {
    target.addEventListener("pointerdown", (e) => beginGesture(e, id, side));
    target.addEventListener("pointermove", moveGesture);
    target.addEventListener("pointerup", endGesture);
    target.addEventListener("pointercancel", cancelGesture);
  }
  // A drag ends with a click we must ignore. Keyboard clicks have detail 0.
  function realClick(event: MouseEvent) {
    const skip = swallowClick && event.detail > 0;
    swallowClick = false;
    return !skip;
  }

  function glyph(name: string) {
    return el("glyph-" + name).firstElementChild!.cloneNode(true);
  }
  function createNode(node: LabNode): NodeView {
    const { id, kind } = node;
    const box = make("div", `g-node g-${kind}`, canvas);
    box.dataset.node = id;
    const body = makeButton("g-body", box);
    body.setAttribute("aria-describedby", hint.id);
    const head = make("span", "g-head", body);
    head.append(glyph(kind));
    const name = make("span", "g-name", head);
    make("span", "g-grip", head).append(glyph("grip"));
    const summary = make("span", "g-summary", body);
    wireGesture(body, id);
    body.addEventListener("click", (event) => {
      if (!realClick(event)) return;
      if (pending && allowed(pending, id)) finish(id);
      else {
        if (pending) disarm();
        handlers.select(id);
      }
    });
    body.addEventListener("keydown", (event) => {
      const step = event.shiftKey ? 40 : 10;
      const by = {
        ArrowLeft: [-step, 0],
        ArrowRight: [step, 0],
        ArrowUp: [0, -step],
        ArrowDown: [0, step],
      }[event.key];
      const now = find(id);
      if (!by || !now) return;
      event.preventDefault();
      const to = clamp(now.x + by[0]!, now.y + by[1]!);
      handlers.move(id, to.x, to.y);
    });

    const ports: NodeView["ports"] = {};
    const sides: Side[] = [];
    if (kinds.some((k) => wireAllowed(kind, k))) sides.push("out");
    if (kinds.some((k) => wireAllowed(k, kind))) sides.push("in");
    for (const side of sides) {
      const dot = makeButton(`g-port g-${side}`, box);
      dot.dataset.port = side;
      ports[side] = dot;
      wireGesture(dot, id, side);
      dot.addEventListener("click", (event) => {
        if (!realClick(event)) return;
        if (!pending) arm({ id, side });
        else if (pending.id === id && pending.side === side) disarm();
        else if (pending.side === side) arm({ id, side });
        else finish(id);
      });
      dot.addEventListener("keydown", (event) => {
        if (!pending || !event.key.startsWith("Arrow")) return;
        event.preventDefault();
        const end = pending;
        const far: Side = end.side === "out" ? "in" : "out";
        const targets = graph.nodes
          .filter((n) => ready(end, n.id))
          .map((n) => nodeViews.get(n.id)?.ports[far])
          .filter((p): p is HTMLButtonElement => !!p);
        const back = event.key === "ArrowLeft" || event.key === "ArrowUp";
        const at = targets.indexOf(dot);
        const next = back ? (at < 1 ? targets.length : at) - 1 : at + 1;
        targets[next % targets.length]?.focus();
      });
    }
    return { box, body, name, summary, ports };
  }
  function createEdge(from: string, to: string): EdgeView {
    const line = makePath("g-line");
    const hit = makePath("g-hit");
    const cut = makeButton("g-cut", canvas);
    cut.dataset.from = from;
    cut.dataset.to = to;
    cut.append(glyph("cut"));
    cut.addEventListener("click", () => cutEdge(from, to));
    cut.addEventListener("keydown", (event) => {
      if (event.key !== "Delete" && event.key !== "Backspace") return;
      event.preventDefault();
      cutEdge(from, to);
    });
    for (const target of [hit, cut]) {
      target.addEventListener("pointerenter", () => line.classList.add("g-hot"));
      target.addEventListener("pointerleave", () =>
        line.classList.remove("g-hot"),
      );
    }
    hit.addEventListener("click", () => cut.focus({ preventScroll: true }));
    return { line, hit, cut };
  }

  function draw() {
    canvas.style.width = `${graphWidth(graph.nodes)}px`;
    canvas.style.height = `${Math.max(height, ...graph.nodes.map((n) => n.y + nodeH + edge))}px`;
    canvas.classList.toggle("g-wiring", !!pending);
    empty.hidden = graph.nodes.length > 0;

    for (const node of graph.nodes) {
      const view = nodeViews.get(node.id);
      if (!view) continue;
      const { x, y } = place(node);
      const title = label(node);
      const text = nodeSummary(node);
      view.box.style.transform = `translate(${x}px, ${y}px)`;
      view.box.classList.toggle("g-selected", node.id === selected);
      view.box.classList.toggle("g-dragging", dragged?.id === node.id);
      view.box.classList.toggle(
        "g-target",
        !!pending && ready(pending, node.id),
      );
      view.box.classList.toggle("g-source", pending?.id === node.id);
      view.name.textContent = title;
      view.summary.textContent = text;
      view.body.title = text;
      view.body.setAttribute("aria-label", `${title}: ${text}`);
      view.body.setAttribute("aria-pressed", String(node.id === selected));
      for (const side of ["out", "in"] as const) {
        const dot = view.ports[side];
        if (!dot) continue;
        const count = graph.edges.filter(
          ([from, to]) => (side === "out" ? from : to) === node.id,
        ).length;
        dot.classList.toggle("g-wired", count > 0);
        dot.classList.toggle(
          "g-ready",
          !!pending && pending.side !== side && ready(pending, node.id),
        );
        dot.setAttribute(
          "aria-pressed",
          String(pending?.id === node.id && pending.side === side),
        );
        const what = side === "out" ? "output" : "input";
        dot.title = `${title} ${what}: drag or click to wire`;
        dot.setAttribute(
          "aria-label",
          `${title} ${what}, ${count} connected. Press to wire.`,
        );
      }
    }

    const taken: Point[] = [];
    const samples = graph.edges.map(([from, to]) => {
      const a = find(from);
      const b = find(to);
      if (!a || !b) return [];
      const [start, end] = [port(a, "out"), port(b, "in")];
      return Array.from({ length: 25 }, (_, i) => along(start, end, i / 24));
    });
    for (const [index, [from, to]] of graph.edges.entries()) {
      const view = edgeViews.get(JSON.stringify([from, to]));
      const a = find(from);
      const b = find(to);
      if (!view || !a || !b) continue;
      const start = port(a, "out");
      const end = port(b, "in");
      const d = curve(start, end);
      view.line.setAttribute("d", d);
      view.hit.setAttribute("d", d);
      view.line.classList.toggle(
        "g-active",
        from === selected || to === selected,
      );
      // Slide each button off crossings, other buttons and nodes.
      const spots = [0.5, 0.36, 0.64, 0.43, 0.57, 0.28, 0.72].map((t) =>
        along(start, end, t),
      );
      const free = spots.filter(
          (s) =>
            taken.every((p) => Math.hypot(p.x - s.x, p.y - s.y) > 29) &&
            graph.nodes.every((n) => {
              const at = place(n);
              return (
                s.x < at.x - 14 ||
                s.x > at.x + nodeW + 14 ||
                s.y < at.y - 14 ||
                s.y > at.y + nodeH + 14
              );
            }),
        );
      const spot =
        free.find((s) =>
          samples.every(
            (line, other) =>
              other === index ||
              line.every((p) => Math.hypot(p.x - s.x, p.y - s.y) > 15),
          ),
        ) ??
        free[0] ??
        spots[0]!;
      taken.push(spot);
      view.cut.style.transform = `translate(${spot.x}px, ${spot.y}px)`;
      const text = `Disconnect ${label(a)} from ${label(b)}`;
      view.cut.title = text;
      view.cut.setAttribute("aria-label", text);
    }

    const source = pending && find(pending.id);
    if (pending && source && cursor) {
      const fixed = port(source, pending.side);
      preview.setAttribute(
        "d",
        pending.side === "out" ? curve(fixed, cursor) : curve(cursor, fixed),
      );
    } else preview.removeAttribute("d");
    hint.textContent = source
      ? `Wiring ${label(source)} · Choose a highlighted node · Arrow keys cycle · Esc cancels`
      : "Flow ↑ · Drag or click connectors to wire · × disconnects · Drag nodes or use arrow keys to move";
  }

  canvas.addEventListener("pointermove", (event) => {
    if (!pending || gesture || event.pointerType === "touch") return;
    cursor = toCanvas(event);
    draw();
  });
  canvas.addEventListener("click", (event) => {
    if (pending && (event.target === canvas || event.target === svg)) disarm();
  });
  root.addEventListener("keydown", (event) => {
    if (event.key !== "Escape" || (!pending && !gesture)) return;
    event.preventDefault();
    const end = pending;
    cancelGesture();
    if (end) nodeViews.get(end.id)?.ports[end.side]?.focus();
    handlers.message("Cancelled.");
  });

  return (next, chosen) => {
    graph = next;
    selected = chosen;
    // Reuse elements so focus and an active drag survive a render.
    for (const [id, view] of nodeViews)
      if (!find(id)) {
        view.box.remove();
        nodeViews.delete(id);
      }
    for (const node of graph.nodes)
      if (!nodeViews.has(node.id)) nodeViews.set(node.id, createNode(node));
    const keys = new Set(graph.edges.map((e) => JSON.stringify(e)));
    for (const [key, view] of edgeViews)
      if (!keys.has(key)) {
        view.line.remove();
        view.hit.remove();
        view.cut.remove();
        edgeViews.delete(key);
      }
    for (const [from, to] of graph.edges) {
      const key = JSON.stringify([from, to]);
      if (!edgeViews.has(key)) edgeViews.set(key, createEdge(from, to));
    }
    if (pending && !find(pending.id)) pending = undefined;
    if (gesture && !find(gesture.id)) gesture = dragged = undefined;
    draw();
    if (!centred && scroller.clientWidth) {
      centred = true;
      scroller.scrollLeft = (scroller.scrollWidth - scroller.clientWidth) / 2;
    }
  };
}
