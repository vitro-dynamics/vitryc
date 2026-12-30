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
    const [cleanPath, queryStr = ""] = path.split("?");
    const [, , , id, part, caseId, reviews] = cleanPath.split("/");
    const role = user.roles[id];
    if (!role) return [404, { error: "Not found" }];
    const project = this.projects.get(id);
    const post = init.method === "POST";
    const allowed = post
      ? {
          reviews: ["owner", "reviewer"],
          fork: ["owner", "reviewer"],
          graphql: ["owner", "reviewer", "viewer", "writer"],
          captures: ["owner", "writer"],
          playbacks: ["owner"],
        }[reviews ?? part]
      : ["owner", "reviewer", "viewer"];
    if (!allowed?.includes(role)) return [403, { error: "Not allowed" }];
    const body = post ? JSON.parse(init.body) : null;
    if (part === "graphql" && caseId === "schema") {
      return [200, '"""Recorded DevTools agent executions"""\ntype Query { runs: [ExecutionRun!]! }\n', "text/plain"];
    }
    if (part === "graphql" && post && typeof body?.query === "string" && body.query.trim().startsWith("subscription")) {
      return [200, "", "text/plain"];
    }
    if (!project.devtoolsRuns) {
      project.devtoolsRuns = new Map([
        [
          "run-orig",
          {
            id: "run-orig",
            name: "refund-agent",
            mode: "recorded",
            status: "ok",
            parent_run_id: null,
            forked_from_span_id: null,
            overrides: {},
            evidence_status: "violation",
            evidence: { rule: "payment-review-v1" },
            started_at: "2026-12-28T00:00:00Z",
            latency_ms: 42.5,
            input_tokens: 4280,
            output_tokens: 40,
            decision: "rejected",
            span_count: 2,
            spans: [
              {
                id: "sp-0",
                seq: 0,
                parent_id: null,
                name: "db_lookup",
                kind: "tool",
                effect: "read",
                status: "ok",
                model: null,
                input: { order_id: "S17" },
                output: { paid_cents: 4200 },
                context: null,
                error: null,
                input_tokens: 0,
                output_tokens: 0,
                latency_ms: 12.0,
                replayed_from_span_id: null,
                overridden: false,
              },
              {
                id: "sp-1",
                seq: 1,
                parent_id: null,
                name: "retrieve_policy",
                kind: "retrieval",
                effect: "read",
                status: "ok",
                model: null,
                input: { topic: "refunds" },
                output: { limit: 2000 },
                context: null,
                error: null,
                input_tokens: 4280,
                output_tokens: 40,
                latency_ms: 30.5,
                replayed_from_span_id: null,
                overridden: false,
              },
            ],
          },
        ],
      ]);
    }
    const packRun = (r) => ({
      ...r,
      decisionJson: JSON.stringify(r.decision),
      evidenceJson: JSON.stringify(r.evidence),
      overridesJson: JSON.stringify(r.overrides ?? {}),
      spans: (r.spans ?? []).map((s) => ({
        ...s,
        inputJson: s.input === null ? null : JSON.stringify(s.input),
        outputJson: s.output === null ? null : JSON.stringify(s.output),
        contextJson: s.context === null ? null : JSON.stringify(s.context),
      })),
    });
    if (part === "graphql" && post) {
      const q = body?.query ?? "";
      const vars = body?.variables ?? {};
      if (q.includes("differential(")) return [200, { data: { differential: null } }];
      if (q.includes("electricStatus")) {
        return [200, { data: { electricStatus: { enabled: true, origin: "http://127.0.0.1:3000", tables: ["runs", "spans"] } } }];
      }
      if (q.includes("forkRun")) {
        const src = project.devtoolsRuns.get(vars.runId);
        const forked = {
          ...structuredClone(src),
          id: "run-fork-1",
          name: `${src.name} (fork)`,
          mode: "reexecution",
          parent_run_id: src.id,
          forked_from_span_id: "sp-1",
          decision: "approved",
          evidence_status: "clear",
          input_tokens: 3810,
        };
        forked.spans[0].status = "replayed";
        forked.spans[1].overridden = true;
        project.devtoolsRuns.set(forked.id, forked);
        return [
          200,
          {
            data: {
              forkRun: {
                run: packRun(forked),
                comparison: {
                  original_run_id: src.id,
                  experiment_run_id: forked.id,
                  mode: "reexecution",
                  forked_from_span_id: "sp-1",
                  replayed_steps: 1,
                  diverged_steps: 1,
                  fingerprint: "fp-1",
                  summaryJson: JSON.stringify({
                    mode: { original: "recorded", experiment: "reexecution" },
                    decision: { original: src.decision, experiment: forked.decision },
                    status: { original: src.status, experiment: forked.status },
                    evidence: { original: src.evidence_status, experiment: forked.evidence_status },
                    input_tokens: { original: 4280, experiment: 3810, delta: -470 },
                    output_tokens: { original: 40, experiment: 40, delta: 0 },
                    latency_ms: { original: 42.5, experiment: 30.5, delta: -12.0 },
                  }),
                  stepsJson: "[]",
                },
              },
            },
          },
        ];
      }
      if (q.includes("compareRuns")) {
        const orig = project.devtoolsRuns.get(vars.o);
        const exp = project.devtoolsRuns.get(vars.e);
        return [
          200,
          {
            data: {
              compareRuns: {
                original_run_id: orig.id,
                experiment_run_id: exp.id,
                mode: exp.mode ?? "reexecution",
                forked_from_span_id: exp.forked_from_span_id,
                replayed_steps: 1,
                diverged_steps: 1,
                fingerprint: "fp-1",
                summaryJson: JSON.stringify({
                  mode: { original: orig.mode ?? "recorded", experiment: exp.mode ?? "reexecution" },
                  decision: { original: orig.decision, experiment: exp.decision },
                  status: { original: orig.status, experiment: exp.status },
                  evidence: { original: orig.evidence_status, experiment: exp.evidence_status },
                  input_tokens: { original: orig.input_tokens, experiment: exp.input_tokens, delta: exp.input_tokens - orig.input_tokens },
                  output_tokens: { original: orig.output_tokens, experiment: exp.output_tokens, delta: 0 },
                  latency_ms: { original: orig.latency_ms, experiment: exp.latency_ms, delta: 0 },
                }),
                stepsJson: "[]",
              },
            },
          },
        ];
      }
      if (q.includes("run(id:")) {
        const foundRun = project.devtoolsRuns.get(vars.id);
        return foundRun ? [200, { data: { run: packRun(foundRun) } }] : [404, { error: "Run not found" }];
      }
      if (q.includes("runs")) {
        return [200, { data: { runs: [...project.devtoolsRuns.values()].map(packRun) } }];
      }
      return [400, { errors: [{ message: "Unsupported mock GraphQL query" }] }];
    }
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
    if (init?.headers?.Accept !== "text/event-stream") {
      this.calls.push({ path, init });
    }
    const answer = (await this.hook?.(path, init)) ?? this.handle(path, init);
    // A fresh copy, as a real network response would be.
    if (answer[2] === "text/plain") {
      return new Response(String(answer[1]), {
        status: answer[0],
        headers: { "Content-Type": "text/plain; charset=utf-8" },
      });
    }
    return Response.json(structuredClone(answer[1]), { status: answer[0] });
  };
}
