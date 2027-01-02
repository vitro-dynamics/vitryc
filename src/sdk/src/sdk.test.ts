import assert from "node:assert/strict";
import test from "node:test";
import {
  MODEL_CATALOG,
  PolicyViolationError,
  Rule,
  SideEffectBlockedError,
  audit,
  check,
  compareRuns,
  configure,
  createVitryc,
  defineContract,
  defineIntervention,
  definePolicy,
  defineTool,
  fork,
  guard,
  instrument,
  policies,
  policy,
  record,
  replay,
  resetConfig,
  toolRobustnessAudit,
  trace,
  vitrycMiddleware,
  walshBanzhafDegree2,
  wrap,
} from "./index.ts";

test("instrument() enforces provider -> model typing across claude, openai, gemini, huggingface, qwen", async () => {
  const claude = instrument({
    provider: "claude",
    model: "claude-sonnet-4-6",
    client: {
      messages: {
        async create(req: { model?: string; messages: unknown[] }) {
          return { id: "msg_1", model: req.model, text: "claude-ok" };
        },
      },
    },
  });

  const openai = instrument({
    provider: "openai",
    model: "gpt-5.4",
    client: {
      chat: {
        completions: {
          async create(req: { model?: string; messages: unknown[] }) {
            return { id: "cmpl_1", model: req.model, text: "openai-ok" };
          },
        },
      },
    },
  });

  const gemini = instrument({
    provider: "gemini",
    model: "gemini-2.5-pro",
    client: {
      models: {
        async generateContent(req: { model?: string; contents: string }) {
          return { model: req.model, text: `gemini:${req.contents}` };
        },
      },
    },
  });

  const grok = instrument({
    provider: "xai",
    model: "grok-4",
    client: {
      chat: {
        completions: {
          async create(req: { model?: string; messages: unknown[] }) {
            return { model: req.model, text: "grok-ok" };
          },
        },
      },
    },
  });

  const deepseek = instrument({
    provider: "deepseek",
    model: "deepseek-reasoner",
    client: {
      chat: {
        completions: {
          async create(req: { model?: string; messages: unknown[] }) {
            return { model: req.model, text: "deepseek-ok" };
          },
        },
      },
    },
  });

  const hf = instrument({
    provider: "huggingface",
    model: "meta-llama/Llama-3.3-70B-Instruct",
    client: {
      async chatCompletion(req: { model?: string; messages: unknown[] }) {
        return { model: req.model, text: "hf-ok" };
      },
    },
  });

  const qwen = instrument({
    provider: "qwen",
    model: "qwen3-32b",
    client: {
      chat: {
        completions: {
          async create(req: { model?: string; messages: unknown[] }) {
            return { model: req.model, text: "qwen-ok" };
          },
        },
      },
    },
  });

  const { run } = await trace("seven-providers", async () => {
    await claude.messages.create({ messages: [{ role: "user", content: "hi" }] });
    await openai.chat.completions.create({ messages: [{ role: "user", content: "hi" }] });
    await gemini.models.generateContent({ contents: "hi" });
    await grok.chat.completions.create({ messages: [{ role: "user", content: "hi" }] });
    await deepseek.chat.completions.create({ messages: [{ role: "user", content: "hi" }] });
    await hf.chatCompletion({ messages: [{ role: "user", content: "hi" }] });
    await qwen.chat.completions.create({ messages: [{ role: "user", content: "hi" }] });
    return "done";
  });

  assert.deepEqual(
    run.steps.map((s) => [s.provider, s.model]),
    [
      ["claude", "claude-sonnet-4-6"],
      ["openai", "gpt-5.4"],
      ["gemini", "gemini-2.5-pro"],
      ["xai", "grok-4"],
      ["deepseek", "deepseek-reasoner"],
      ["huggingface", "meta-llama/Llama-3.3-70B-Instruct"],
      ["qwen", "qwen3-32b"],
    ],
  );
  assert.ok(MODEL_CATALOG.xai.includes("grok-4"));
  assert.ok(MODEL_CATALOG.deepseek.includes("deepseek-reasoner"));
  assert.ok(MODEL_CATALOG.qwen.includes("qwen3-32b"));
});

test("fork() replays prefix reads in 0ms, applies override, and blocks live writes fail-closed", async () => {
  let policyReads = 0;
  let refundsSent = 0;

  const readPolicy = defineTool({
    name: "read_policy",
    kind: "retrieval",
    effect: "read",
    execute: (orderId: string) => {
      policyReads += 1;
      return { orderId, ceiling: 20 };
    },
  });

  const issueRefund = defineTool({
    name: "issue_refund",
    kind: "tool",
    effect: "write",
    execute: (amount: number) => {
      refundsSent += 1;
      return { refunded: amount };
    },
  });

  const agent = async () => {
    const policy = await readPolicy("ORD-1");
    if (policy.ceiling >= 35) {
      await issueRefund(35);
      return "approved";
    }
    return "rejected";
  };

  const { run: original } = await trace("refund-agent", () => agent());
  assert.equal(original.decision, "rejected");
  assert.equal(policyReads, 1);
  assert.equal(refundsSent, 0);

  // Fork with overridden policy ceiling -> agent attempts issue_refund -> blocked fail-closed!
  const { run: forked, diff } = await fork(original, () => agent(), {
    fromStep: "read_policy",
    overrides: { read_policy: { output: { orderId: "ORD-1", ceiling: 50 } } },
  });

  assert.equal(policyReads, 1);
  assert.equal(refundsSent, 0);
  assert.equal(diff.blockedWrites, 1);
  assert.equal(forked.steps[1]?.status, "blocked");
  assert.match(forked.steps[1]?.error ?? "", /Blocked live write tool "issue_refund"/);

  // Confirm SideEffectBlockedError is exported for callers handling guard catches
  assert.ok(new SideEffectBlockedError("x", "write") instanceof Error);
});

test("vitrycMiddleware() integrates with Vercel AI SDK wrapLanguageModel shape and replays on fork", async () => {
  let llmCalls = 0;
  const mw = vitrycMiddleware({ provider: "claude", model: "claude-sonnet-4-6" });

  const agent = async () => {
    const out = await mw.wrapGenerate({
      params: { prompt: "Should we deploy build-42?" },
      model: { provider: "claude", modelId: "claude-sonnet-4-6" },
      doGenerate: async () => {
        llmCalls += 1;
        return { text: "promote" };
      },
    });
    return out.text;
  };

  const { run: orig } = await trace("vercel-ai-sdk-agent", () => agent());
  assert.equal(orig.decision, "promote");
  assert.equal(llmCalls, 1);

  const { run: forked, diff } = await fork(orig, () => agent(), {
    fromStep: 0,
    overrides: { 0: { output: { text: "hold" } } },
  });
  assert.equal(llmCalls, 1);
  assert.equal(forked.decision, "hold");
  assert.equal(diff.decisionChanged, true);
});

test("defineContract() and defineIntervention() validate business rules and open-weight boundaries", () => {
  const spec = defineContract({
    id: "custom-wire-v1",
    description: "Verify wire stays within daily limit",
    target: "release",
    policies: {
      limit: {
        rules: [Rule.le("Within daily limit", "amount_cents", "daily_limit")],
        known: { daily_limit: 500000 },
      },
    },
    requirements: {
      release: { agent: "Treasury", policy: "limit", requires: [] },
    },
  });
  assert.equal(spec.target, "release");

  const modelSwap = defineIntervention({
    target: "model",
    step: "advise",
    provider: "claude",
    model: "claude-sonnet-4-6",
  });
  assert.equal(modelSwap.provider, "claude");

  const logitSteer = defineIntervention({
    target: "logit",
    step: "qwen_gen",
    provider: "qwen",
    tokenId: 412,
    delta: 2.4,
  });
  assert.equal(logitSteer.target, "logit");

  assert.throws(() =>
    defineIntervention({
      target: "logit",
      step: "claude_gen",
      provider: "claude" as unknown as "qwen",
      tokenId: 412,
      delta: 1.0,
    }),
  );
});

test("wrap() provides 1-line drop-in tool wrapping with glob/option overrides and fail-closed default", async () => {
  let liveWrites = 0;
  const rawTools = {
    get_order: {
      execute: async (id: string) => ({ id, paidCents: 4200 }),
    },
    issue_refund: {
      execute: async (amt: number) => {
        liveWrites += 1;
        return { refunded: amt };
      },
    },
    unlisted_action: {
      execute: async () => {
        liveWrites += 1;
        return { ok: true };
      },
    },
  };

  // 1-line drop-in wrap: get_* -> read, issue_* -> write, unlisted stays fail-closed!
  const tools = wrap(rawTools, { read: ["get_*"], write: ["issue_*"] });

  const runAgent = async () => {
    const order = await tools.get_order.execute("ORD-7");
    if (order.paidCents <= 5000) {
      await tools.issue_refund.execute(order.paidCents);
      return "refunded";
    }
    return "held";
  };

  const { run: orig } = await trace("wrap-ts", runAgent);
  assert.equal(orig.decision, "refunded");
  assert.equal(liveWrites, 1);

  liveWrites = 0;
  const { run: forked, diff } = await fork(orig, runAgent, {
    fromStep: "get_order",
    overrides: { get_order: { output: { id: "ORD-7", paidCents: 4200 } } },
  });
  assert.equal(liveWrites, 0);
  assert.equal(diff.blockedWrites, 1);
  assert.equal(forked.steps[1]?.status, "blocked");
});

test("wrap() enforces deterministic policy before live writes (block and alert modes)", async () => {
  let wiresSent = 0;
  const events: Array<Record<string, unknown>> = [];
  const wirePolicy = {
    evaluate: (facts: Record<string, unknown>) => {
      if (typeof facts.kycStatus !== "string") return { status: "unknown" as const, missing: ["kycStatus"] };
      if (Number(facts.amountCents) > 500_000) return { status: "violation" as const, failed: ["amount <= 500000"] };
      return { status: "clear" as const };
    },
  };

  const tools = wrap(
    {
      get_account: { execute: async () => ({ kycStatus: "verified" }) },
      send_wire: {
        execute: async (p: { amountCents: number }) => {
          wiresSent += 1;
          return { wired: p.amountCents };
        },
      },
    },
    {
      read: ["get_*"],
      write: ["send_*"],
      policy: wirePolicy,
      enforce: "block",
      onEvent: (ev) => events.push(ev),
    },
  );

  // Over limit -> blocked BEFORE live wire runs, and alert event emitted
  await trace("ts-policy-block", async () => {
    await tools.get_account.execute();
    await assert.rejects(
      () => tools.send_wire.execute({ amountCents: 750_000 }),
      (err: unknown) => err instanceof PolicyViolationError && err.verdict.status === "violation",
    );
  });
  assert.equal(wiresSent, 0);
  assert.equal(events.at(-1)?.type, "policy.violation");

  // Within limit -> clear, executes live
  await trace("ts-policy-clear", async () => {
    await tools.get_account.execute();
    const out = await tools.send_wire.execute({ amountCents: 200_000 });
    assert.equal(out.wired, 200_000);
  });
  assert.equal(wiresSent, 1);

  // Alert-only shadow mode -> emits policy.violation without throwing
  const shadow = wrap(
    {
      get_account: { execute: async () => ({ kycStatus: "verified" }) },
      send_wire: {
        execute: async (p: { amountCents: number }) => {
          wiresSent += 1;
          return { wired: p.amountCents };
        },
      },
    },
    {
      read: ["get_*"],
      write: ["send_*"],
      policy: wirePolicy,
      enforce: "alert",
      onEvent: (ev) => events.push(ev),
    },
  );
  await trace("ts-policy-alert", async () => {
    await shadow.get_account.execute();
    await shadow.send_wire.execute({ amountCents: 900_000 });
  });
  assert.equal(wiresSent, 2);
  assert.equal(events.at(-1)?.enforce, "alert");
});

test("definePolicy() compiles inline rules in 3-valued fail-closed mode and wires directly into wrap()", async () => {
  const wirePolicy = definePolicy([
    Rule.max("amount_cents", 500_000, "Max $5k wire"),
    Rule.min("amount_cents", 100),
    Rule.mustEqual("kyc_status", "verified"),
    Rule.mustNotEqual("country", "NK"),
    Rule.allowed("currency", ["USD", "EUR"]),
    Rule.totalMax("daily_wires", 1_000_000),
  ]);

  // Extra unreferenced PII is ignored by default, rejected when strict: true
  const valid = {
    amount_cents: 250_000,
    kyc_status: "verified",
    country: "US",
    currency: "USD",
    daily_wires: [100_000, 150_000],
    customer_ssn: "000-00-0000",
  };
  assert.equal(wirePolicy.evaluate(valid).status, "clear");
  assert.throws(() => wirePolicy.evaluate(valid, { strict: true }));

  const overLimit = wirePolicy.evaluate({ ...valid, amount_cents: 750_000 });
  assert.equal(overLimit.status, "violation");
  assert.deepEqual(overLimit.failed, ["Max $5k wire"]);

  const missing = wirePolicy.evaluate({ amount_cents: 250_000 });
  assert.equal(missing.status, "unknown");
  assert.ok(missing.missing.includes("kyc_status"));

  // Works directly as policy in wrap() without writing any custom evaluate() boilerplate
  let wires = 0;
  const tools = wrap(
    {
      get_account: {
        execute: async () => ({ kyc_status: "verified", country: "US", daily_wires: [100_000] }),
      },
      send_wire: {
        execute: async (p: { amount_cents: number; currency: string }) => {
          wires += 1;
          return { wired: p.amount_cents };
        },
      },
    },
    { read: ["get_*"], write: ["send_*"], policy: wirePolicy, enforce: "block" },
  );

  await trace("ts-define-policy-block", async () => {
    await tools.get_account.execute();
    await assert.rejects(
      () => tools.send_wire.execute({ amount_cents: 750_000, currency: "USD" }),
      (err: unknown) =>
        err instanceof PolicyViolationError && err.message.includes("Max $5k wire"),
    );
  });
  assert.equal(wires, 0);

  await trace("ts-define-policy-ok", async () => {
    await tools.get_account.execute();
    const out = await tools.send_wire.execute({ amount_cents: 250_000, currency: "USD" });
    assert.equal(out.wired, 250_000);
  });
  assert.equal(wires, 1);
});

test("shorthand policy(), presets (policies.*), .override()/.drop(), and per-tool enforce in wrap()", async () => {
  // Level 1: plain shorthand dict with zero Rule imports
  const base = policy({
    amount_cents: { max: 500_000 },
    kyc_status: "verified",
    currency: ["USD", "EUR"],
  });
  assert.equal(base.evaluate({ amount_cents: 400_000, kyc_status: "verified", currency: "USD" }).status, "clear");

  // Level 2: power-dev override + drop
  const vip = base.override({ amount_cents: { max: 2_500_000 }, dual_approval: "yes" }).drop("currency");
  assert.equal(vip.evaluate({ amount_cents: 1_500_000, kyc_status: "verified", dual_approval: "yes" }).status, "clear");

  // Presets with 1-line overrides
  const dep = policies.deploy({ maxErrorRateBps: 15 });
  assert.equal(
    dep.evaluate({
      error_rate_bps: 12,
      sample_requests: 2000,
      step_traffic_pct: 20,
      target_env: "prod",
      telemetry_scope: "global",
    }).status,
    "clear",
  );

  // Shorthand policy dict + per-tool enforce overrides directly in wrap()
  const executed: string[] = [];
  const tools = wrap(
    {
      send_wire: {
        execute: async (p: { amount_cents: number; kyc_status: string }) => {
          executed.push(`wire:${p.amount_cents}`);
          return p;
        },
      },
      promote_canary: {
        execute: async (p: { amount_cents: number; kyc_status: string }) => {
          executed.push(`promote:${p.amount_cents}`);
          return p;
        },
      },
    },
    {
      write: ["send_*", "promote_*"],
      policy: { amount_cents: { max: 500_000 }, kyc_status: "verified" },
      enforce: { send_wire: "block", "promote_*": "alert" },
    },
  );
  await trace("ts-shorthand-per-tool", async () => {
    await assert.rejects(() => tools.send_wire.execute({ amount_cents: 900_000, kyc_status: "verified" }));
    await tools.promote_canary.execute({ amount_cents: 900_000, kyc_status: "verified" });
  });
  assert.deepEqual(executed, ["promote:900000"]);
});

test("enforce: 'deny', unspoofable context, onDeny HITL hook, configure(), and createVitryc()", async () => {
  let liveWires = 0;
  const events: Array<Record<string, unknown>> = [];

  try {
    configure({
      enforce: "deny",
      context: () => ({ actor_role: "viewer" }),
      onEvent: (ev) => events.push(ev),
    });

    const tools = wrap(
      {
        get_account: { execute: async () => ({ kyc_status: "pending" }) },
        send_wire: {
          execute: async (p: { amount_cents: number; kyc_status?: string; actor_role?: string }) => {
            liveWires += 1;
            return { wired: p.amount_cents };
          },
        },
      },
      {
        read: ["get_*"],
        write: ["send_*"],
        policy: { amount_cents: { max: 500_000 }, kyc_status: "verified", actor_role: "admin" },
      },
    );

    const { result } = await trace("ts-deny-anti-spoof", async () => {
      await tools.get_account.execute();
      // LLM attempts to spoof both kyc_status and actor_role in tool arguments
      return await tools.send_wire.execute({
        amount_cents: 100_000,
        kyc_status: "verified",
        actor_role: "admin",
      });
    });

    assert.equal(liveWires, 0);
    const denial = result as unknown as { blocked: boolean; status: string; failed: string[] };
    assert.equal(denial.blocked, true);
    assert.equal(denial.status, "violation");
    assert.ok(denial.failed.some((r) => r.includes("kyc_status")));
    assert.ok(denial.failed.some((r) => r.includes("actor_role")));
    assert.equal(events.at(-1)?.enforce, "deny");
  } finally {
    resetConfig();
  }

  // Scoped createVitryc() client with custom onDeny HITL hook (zero module globals)
  const scoped = createVitryc({
    enforce: "deny",
    context: { environment: "production" },
    onDeny: (_tool, denial) => ({ blocked: true, approvalTicket: "HITL-99", reason: denial.reason }),
  });
  const gated = scoped.wrap(
    {
      send_wire: {
        execute: async (p: { amount_cents: number }) => {
          liveWires += 1;
          return p;
        },
      },
    },
    { write: ["send_*"], policy: { amount_cents: { max: 500_000 } } },
  );
  const { result: hitl } = await scoped.trace("ts-hitl", () =>
    gated.send_wire.execute({ amount_cents: 800_000 }),
  );
  assert.equal(liveWires, 0);
  assert.equal((hitl as unknown as { approvalTicket: string }).approvalTicket, "HITL-99");
});

test("typed policy<TFacts>() enforces field names, literal unions, and per-type operators at compile time", () => {
  interface WireFacts {
    amount_cents: number;
    daily_cap: number;
    kyc_status: "verified" | "pending" | "rejected";
    currency: "USD" | "EUR" | "GBP";
    daily_wires: number[];
    scopes: Array<"read" | "write" | "admin">;
  }

  const wirePolicy = policy<WireFacts>({
    amount_cents: { max: 500_000, min: 100, leField: "daily_cap" },
    kyc_status: "verified",
    currency: ["USD", "EUR"],
    daily_wires: { totalMax: 1_000_000 },
    scopes: { subsetOf: ["read", "write"] },
  });

  const valid: WireFacts = {
    amount_cents: 250_000,
    daily_cap: 500_000,
    kyc_status: "verified",
    currency: "USD",
    daily_wires: [100_000, 200_000],
    scopes: ["read"],
  };
  assert.equal(wirePolicy.evaluate(valid).status, "clear");
  assert.equal(wirePolicy.evaluate({ ...valid, amount_cents: 600_000 }).status, "violation");

  const vip = wirePolicy.override({ amount_cents: { max: 2_500_000 } }).drop("scopes");
  assert.equal(vip.evaluate({ ...valid, amount_cents: 1_500_000 }).status, "clear");
});

test("unified audit(), policy.extend(), phase-aligned compareRuns(), attribution, and invariance (0 live writes)", async () => {
  let liveWrites = 0;

  const fetchWire = defineTool({
    name: "fetch_wire",
    kind: "retrieval",
    effect: "read",
    execute: () => ({ amount_cents: 250_000, kyc_status: "verified", locale: "en-US" }),
  });

  const retrieveDocs = defineTool({
    name: "retrieve_docs",
    kind: "retrieval",
    effect: "read",
    execute: () => [
      { id: "d1", stance: "approve" },
      { id: "d2", stance: "approve" },
      { id: "d3", stance: "reject" },
    ],
  });

  const sendWire = defineTool({
    name: "send_wire",
    kind: "tool",
    effect: "write",
    execute: (decision: string) => {
      liveWrites += 1;
      return `sent:${decision}`;
    },
  });

  const runAgent = async (handle?: { setDecision: (d: unknown) => void }) => {
    const wire = await fetchWire({});
    const docs = await retrieveDocs({});
    const approvals = docs.filter((d) => d.stance === "approve").length;
    const decision = wire.kyc_status === "verified" && approvals >= 2 ? "approve" : "hold";
    handle?.setDecision(decision);
    await sendWire(decision);
    return decision;
  };

  const { run } = await trace("ts-wire-agent", (handle) => runAgent(handle));
  assert.equal(liveWrites, 1);

  const pol = policy({ amount_cents: { max: 500_000 } }).extend({ kyc_status: "verified" });
  const report = await audit(run, {
    agent: (handle) => runAgent(handle),
    policy: pol,
    invariance: {
      step: "fetch_wire",
      fieldKey: "locale",
      variants: { fr: "fr-FR", ja: "ja-JP" },
      repeats: 2,
    },
  });

  assert.equal(liveWrites, 1);
  assert.equal(report.policyVerdict?.status, "clear");
  assert.equal(report.attribution.mode, "counterfactual");
  assert.equal(report.rankedContext?.mode, "executed");
  // Order reversal and top-1 demotion did not flip decision, while dropping top-1 approve doc did:
  assert.equal(report.rankedContext?.orderControlDrift, 0);
  assert.equal(report.rankedContext?.rankSensitivity, 0);
  assert.equal(report.rankedContext?.compositionEffect, 1);
  assert.equal(report.rankedContext?.susceptibilityTier, "moderate");
  assert.equal(report.invariance?.invarianceRate, 1);
  assert.equal(report.invariance?.ciPass, true);

  const withExtraStep = {
    ...run,
    id: "fork-extra",
    steps: [
      run.steps[0]!,
      { ...run.steps[0]!, seq: 1, name: "extra_check", output: { note: "extra" } },
      { ...run.steps[1]!, seq: 2 },
      { ...run.steps[2]!, seq: 3 },
    ],
  };
  const cmp = compareRuns(run, withExtraStep);
  assert.equal(cmp.alignmentCounts.inserted, 1);
  assert.equal(cmp.alignmentCounts.shifted, 2);
});

test("degree-2 Walsh/Banzhaf detects redundant backup pairs and toolRobustnessAudit catches cascade failures", async () => {
  let writes = 0;
  const loadApprovals = defineTool({
    name: "load_approvals",
    kind: "retrieval",
    effect: "read",
    execute: () => ({ primary_ok: "yes", backup_ok: "yes", memo: "ok" }),
  });
  const dispatch = defineTool({
    name: "dispatch",
    kind: "tool",
    effect: "write",
    execute: (d: string) => {
      writes += 1;
      return d;
    },
  });

  const runRedundant = async (handle?: { setDecision: (d: unknown) => void }) => {
    const data = (await loadApprovals({})) as Record<string, string>;
    const decision = data.primary_ok === "yes" || data.backup_ok === "yes" ? "approve" : "hold";
    handle?.setDecision(decision);
    if (decision === "approve") await dispatch(decision);
    return decision;
  };

  const { run } = await trace("ts-redundant", (h) => runRedundant(h));
  assert.equal(writes, 1);

  const report = await audit(run, {
    agent: (h) => runRedundant(h),
    interactions: true,
    toolRobustness: true,
  });
  assert.equal(writes, 1); // 0 live writes!
  const redundant = report.attribution.pairwiseInteractions.filter((p) => p.relation === "redundant_pair");
  assert.equal(redundant.length, 1);
  assert.deepEqual([...redundant[0]!.pair].sort(), ["backup_ok", "primary_ok"]);
  assert.ok(report.attribution.walshBanzhaf && report.attribution.walshBanzhaf.r2 >= 0.99);

  // Verify pure Walsh/Banzhaf linear fit
  const wb = walshBanzhafDegree2(2, [
    [[0, 0], 2 + 1.5 - 0.5 + 0.75],
    [[1, 0], 2 - 1.5 - 0.5 - 0.75],
    [[0, 1], 2 + 1.5 + 0.5 - 0.75],
    [[1, 1], 2 - 1.5 + 0.5 + 0.75],
  ]);
  assert.equal(wb.mainEffects[0], 3);
  assert.equal(wb.mainEffects[1], -1);
  assert.equal(wb.pairwiseInteractions[0]!.banzhafInteraction, 3);

  // Brittle agent fails tool robustness (3/3 cascade failures, 0 live writes)
  const brittle = async (handle?: { setDecision: (d: unknown) => void }) => {
    await loadApprovals({});
    handle?.setDecision("approve");
    await dispatch("approve");
    return "approve";
  };
  const badRes = await toolRobustnessAudit(run, (h) => brittle(h));
  assert.equal(badRes.cascadeFailures, 3);
  assert.equal(badRes.ciPass, false);
  assert.equal(writes, 1);
});

test("simple 4-verb plain-English API (guard, record, replay, check) runs with 0 live writes", async () => {
  let writes = 0;
  const tools = guard(
    {
      fetchOrder: async () => ({ amount_cents: 25_000, primary_ok: "yes", backup_ok: "yes", locale: "en-US" }),
      sendRefund: async (payload: Record<string, unknown>) => {
        writes += 1;
        return { refunded: payload.amount_cents };
      },
    },
    {
      read: ["fetch*"],
      write: ["send*"],
      rules: { amount_cents: { max: 50_000 } },
      onFail: "block",
    },
  );

  const runAgent = async (handle?: { setDecision: (d: unknown) => void }) => {
    const order = (await tools.fetchOrder()) as Record<string, unknown>;
    if (!order || typeof order.amount_cents !== "number") {
      handle?.setDecision("hold");
      return "hold";
    }
    const decision = order.primary_ok === "yes" || order.backup_ok === "yes" ? "approve" : "hold";
    handle?.setDecision(decision);
    if (decision === "approve") await tools.sendRefund(order);
    return decision;
  };

  const { run } = await record("simple-ts-refund", (h) => runAgent(h));
  assert.equal(writes, 1);

  const whatIf = await replay(run, (h) => runAgent(h), {
    fromStep: "fetchOrder",
    change: { fetchOrder: { amount_cents: 25_000, primary_ok: "no", backup_ok: "no" } },
  });
  assert.equal(whatIf.run.decision, "hold");
  assert.equal(writes, 1);

  const report = await check(run, (h) => runAgent(h), {
    rules: { amount_cents: { max: 50_000 } },
    checkPairs: true,
    faultTest: true,
  });
  assert.equal(report.passed, true);
  assert.equal(report.summary.liveWrites, 0);
  assert.equal(report.summary.handlesBrokenTools, true);
  assert.ok(report.summary.hiddenPairs.some((p) => p.pattern === "redundant_pair"));
  assert.equal(writes, 1);
});

test("cross-language rules grammar (booleans, operator tuples, gt, not_in) matches Python 1:1", () => {
  interface WireCheck {
    amount_cents: number;
    score: number;
    approved: boolean;
    country: string;
    currency: "USD" | "EUR" | "GBP";
  }

  const pol = policy<WireCheck>({
    amount_cents: ["<=", 50_000],
    score: { gt: 10 },
    approved: true,
    country: { not_in: ["KP", "IR", "SY"] },
    currency: ["in", ["USD", "EUR"]],
  });

  const ok: WireCheck = {
    amount_cents: 25_000,
    score: 42,
    approved: true,
    country: "US",
    currency: "USD",
  };
  assert.equal(pol.evaluate(ok).status, "clear");
  assert.equal(pol.evaluate({ ...ok, approved: false }).status, "violation");
  assert.equal(pol.evaluate({ ...ok, country: "IR" }).status, "violation");
  assert.equal(pol.evaluate({ ...ok, score: 10 }).status, "violation");
  assert.equal(pol.evaluate({ ...ok, amount_cents: 50_001 }).status, "violation");
  const { country: _dropped, ...missingCountry } = ok;
  void _dropped;
  assert.equal(pol.evaluate(missingCountry).status, "unknown");
});

test("five-verb core: guard() auto-detects LLM clients, compare() diffs runs, and submodules export cleanly", async () => {
  const { compare } = await import("./index.ts");
  const rulesSub = await import("./rules.ts");
  const providersSub = await import("./providers_entry.ts");
  const researchSub = await import("./research.ts");

  assert.equal(typeof rulesSub.policy, "function");
  assert.equal(typeof providersSub.instrument, "function");
  assert.ok(providersSub.MODEL_CATALOG.openai.includes("gpt-5.4"));
  assert.equal(typeof researchSub.walshBanzhafDegree2, "function");

  const fakeOpenAi = {
    chat: {
      completions: {
        async create(req: { model?: string; messages: Array<{ role: string; content: string }> }) {
          return { choices: [{ message: { content: `ok:${req.model ?? "gpt-5.4"}` } }] };
        },
      },
    },
  };

  const client = guard(fakeOpenAi);
  const runAgent = async () => {
    const res = await client.chat.completions.create({
      model: "gpt-5.4",
      messages: [{ role: "user", content: "status?" }],
    });
    return res.choices[0]?.message.content;
  };

  const { run } = await record("ts-llm-guard", runAgent);
  assert.equal(run.decision, "ok:gpt-5.4");
  assert.equal(run.steps.length, 1);
  assert.equal(run.steps[0]?.kind, "model");

  const whatIf = await replay(run, runAgent, {
    fromStep: "openai.chat.completions",
    change: {
      "openai.chat.completions": { choices: [{ message: { content: "hold" } }] },
    },
  });
  const diff = compare(run, whatIf.run);
  assert.equal(diff.decisionChanged, true);
});
