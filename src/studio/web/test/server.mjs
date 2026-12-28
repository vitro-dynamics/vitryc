// In-memory stand-in for the 129 HTTP contract. Test use only; never bundled.
import { createHash, randomUUID } from "node:crypto";
import { readFileSync } from "node:fs";

export const refund = JSON.parse(
  readFileSync(new URL("refund.json", import.meta.url), "utf8"),
);
const stamp = () => new Date().toISOString();
const canonical = (v) =>
  Array.isArray(v)
    ? `[${v.map(canonical).join()}]`
    : v && typeof v === "object"
      ? `{${Object.keys(v)
          .sort()
          .map((k) => `${JSON.stringify(k)}:${canonical(v[k])}`)
          .join()}}`
      : JSON.stringify(v);
const pin = (v) => createHash("sha256").update(canonical(v)).digest("hex");

export class Server {
  calls = [];
  projects = new Map();
  tokens = new Map();
  /** Set to a function to intercept a request: return a response, throw, or undefined to continue. */
  hook = null;

  project(name, organization = "Northwind") {
    const id = randomUUID();
    this.projects.set(id, {
      id,
      name,
      organization,
      revision: 0,
      cases: new Map(),
      events: [],
      submissions: new Map(),
    });
    return id;
  }
  token(value, actor, roles) {
    this.tokens.set(value, { actor, roles });
  }
  add(projectId, actor, title, source, payload) {
    const project = this.projects.get(projectId);
    const id = randomUUID();
    const playback = payload.format === "vitryc-playback-1";
    const item = {
      id,
      title,
      run: payload.run,
      source,
      kind: playback ? "playback" : "capture",
      status: playback ? payload.frames.at(-1).status : payload.status,
      disposition: "open",
      version: 0,
      created: stamp(),
      updated: stamp(),
    };
    project.cases.set(id, { item, pin: pin(payload), payload, reviews: [] });
    this.log(project, actor, "imported", item);
    return { id, pin: pin(payload) };
  }
  log(project, actor, action, item) {
    project.revision++;
    project.events.unshift({
      revision: project.revision,
      created: stamp(),
      actor,
      action,
      case_id: item.id,
      title: item.title,
    });
  }
  review(projectId, caseId, actor, body) {
    const project = this.projects.get(projectId);
    const entry = project.cases.get(caseId);
    const prior = project.submissions.get(body.submission);
    if (prior)
      return prior.raw === canonical(body)
        ? [200, { version: prior.version }]
        : [409, { error: "Submission already used" }];
    if (body.expected_version !== entry.item.version || body.pin !== entry.pin)
      return [409, { error: "Case changed" }];
    const version = ++entry.item.version;
    entry.item.disposition = body.disposition;
    entry.item.updated = stamp();
    const { disposition, note, before, after } = body;
    entry.reviews.push({
      version,
      actor,
      created: stamp(),
      disposition,
      note,
      before,
      after,
    });
    project.submissions.set(body.submission, { raw: canonical(body), version });
    this.log(project, actor, "review_added", entry.item);
    return [200, { version }];
  }

  handle(path, init) {
    const user = this.tokens.get(
      /^Bearer (.+)$/.exec(init.headers.Authorization)?.[1],
    );
    if (!user) return [401, { error: "Unauthorized" }];
    if (path === "/api/me")
      return [
        200,
        {
          actor: user.actor,
          settings: {
            starters: ["refund-dispute", "publish", "payment-review", "cold-chain"],
            pollMs: 5000,
            requestTimeoutMs: 30000,
          },
          projects: Object.entries(user.roles).map(([id, role]) => {
            const { name, organization } = this.projects.get(id);
            return { id, name, organization, role };
          }),
        },
      ];
    const [, , , id, part, caseId, reviews] = path.split("/");
    const role = user.roles[id];
    if (!role) return [404, { error: "Not found" }];
    const project = this.projects.get(id);
    const post = init.method === "POST";
    const allowed = post
      ? {
          reviews: ["owner", "reviewer"],
          captures: ["owner", "writer"],
          playbacks: ["owner"],
        }[reviews ?? part]
      : ["owner", "reviewer", "viewer"];
    if (!allowed?.includes(role)) return [403, { error: "Not allowed" }];
    const body = post ? JSON.parse(init.body) : null;
    if (post && reviews) return this.review(id, caseId, user.actor, body);
    if (part === "captures")
      return [200, this.add(id, user.actor, body.run, body.source, body)];
    if (part === "playbacks")
      return [
        200,
        this.add(id, user.actor, "Refund dispute", "import", refund.playback),
      ];
    const cases = [...project.cases.values()];
    if (part === "overview")
      return [
        200,
        {
          revision: project.revision,
          items: cases.map((c) => c.item).reverse(),
        },
      ];
    if (part === "revision") return [200, { revision: project.revision }];
    if (part === "activity") return [200, { events: project.events }];
    if (part === "report") return [200, { kind: { playback: 1, capture: 1 } }];
    if (part === "template")
      return [
        200,
        { starter: "refund-dispute", trace: refund.trace, at: 10, known: 15 },
      ];
    const found = project.cases.get(caseId);
    return found ? [200, found] : [404, { error: "Case not found" }];
  }

  fetch = async (path, init) => {
    this.calls.push({ path, init });
    const answer = (await this.hook?.(path, init)) ?? this.handle(path, init);
    // A fresh copy, as a real network response would be.
    return Response.json(structuredClone(answer[1]), { status: answer[0] });
  };
}
