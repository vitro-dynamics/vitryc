/**
 * Persistent warm NDJSON stdio client for the zero-dep Vitryc Python engine worker.
 *
 * Uses spawn without a shell so user inputs can never inject commands. Keeps a
 * single warm `python3 -B -m vitryc.worker --serve` process alive across GraphQL
 * queries to eliminate ~200ms per-request Python cold-start latency, with automatic
 * respawn on crash or timeout.
 */
import { spawn, type ChildProcessWithoutNullStreams } from "node:child_process";

export interface EngineSpan {
  id: string;
  seq: number;
  parent_id: string | null;
  name: string;
  kind: string;
  effect: string;
  status: string;
  model: string | null;
  error: string | null;
  input_tokens: number;
  output_tokens: number;
  latency_ms: number;
  replayed_from_span_id: string | null;
  overridden: boolean;
  inputJson: string | null;
  outputJson: string | null;
  contextJson: string | null;
}

export interface EnginePreventionFinding {
  status: string;
  case: string;
  arm: string;
  change: string;
  cases: number;
  trials: number;
}

export interface EngineRecordReview {
  state: string;
  origin: string | null;
  source: string | null;
  field: string | null;
  op: string | null;
  witness: string | null;
  corroboration: string | null;
  prevention: EnginePreventionFinding | null;
  revision: string | null;
  coverage: string | null;
  claim: string | null;
  fact: string | null;
  reason: string | null;
  reference: string | null;
  verdict: string | null;
  at: string | null;
  known: string | null;
  canonical: string | null;
}

export interface EngineRun {
  id: string;
  name: string;
  mode: string;
  status: string;
  parent_run_id: string | null;
  forked_from_span_id: string | null;
  evidence_status: string | null;
  started_at: string;
  finished_at: string | null;
  latency_ms: number;
  input_tokens: number;
  output_tokens: number;
  span_count: number;
  decisionJson: string | null;
  evidenceJson: string | null;
  overridesJson: string | null;
  recordReview?: EngineRecordReview | null;
  spans: EngineSpan[];
}

export interface EngineComparison {
  original_run_id: string;
  experiment_run_id: string;
  mode: string;
  forked_from_span_id: string | null;
  replayed_steps: number;
  diverged_steps: number;
  fingerprint: string;
  summaryJson: string;
  stepsJson: string;
}

export interface WorkerOptions {
  pythonBin?: string;
  pythonPath?: string;
  cwd?: string;
  timeoutMs?: number;
}

interface PendingCall {
  resolve: (value: unknown) => void;
  reject: (err: Error) => void;
  timer: ReturnType<typeof setTimeout>;
}

const MAX_LINE_BYTES = 8 * 1024 * 1024;

export class PythonEngineWorker {
  readonly #pythonBin: string;
  readonly #pythonPath: string | undefined;
  readonly #cwd: string | undefined;
  readonly #timeoutMs: number;
  #child: ChildProcessWithoutNullStreams | null = null;
  #stdoutBuf = "";
  #stderrBuf = "";
  #inflight: PendingCall | null = null;
  #queue: Promise<void> = Promise.resolve();
  #closed = false;

  constructor(opts: WorkerOptions = {}) {
    this.#pythonBin = opts.pythonBin ?? process.env.VITRYC_PYTHON ?? "python3";
    this.#pythonPath = opts.pythonPath ?? process.env.PYTHONPATH;
    this.#cwd = opts.cwd;
    this.#timeoutMs = opts.timeoutMs ?? 15_000;
  }

  #ensureChild(): ChildProcessWithoutNullStreams {
    if (this.#closed) {
      throw new Error("Vitryc Python worker has been closed");
    }
    if (this.#child && this.#child.exitCode === null && !this.#child.killed) {
      return this.#child;
    }
    const env = { ...process.env };
    if (this.#pythonPath) env.PYTHONPATH = this.#pythonPath;
    const child = spawn(this.#pythonBin, ["-B", "-m", "vitryc.worker", "--serve"], {
      cwd: this.#cwd,
      env,
      stdio: ["pipe", "pipe", "pipe"],
    });
    this.#child = child;
    this.#stdoutBuf = "";
    this.#stderrBuf = "";

    child.stdout.on("data", (chunk: Buffer) => {
      if (this.#child !== child) return;
      this.#stdoutBuf += chunk.toString("utf8");
      if (this.#stdoutBuf.length > MAX_LINE_BYTES) {
        const pending = this.#inflight;
        this.#inflight = null;
        this.#killChild(child);
        if (pending) {
          clearTimeout(pending.timer);
          pending.reject(new Error("Vitryc Python worker exceeded output size limit"));
        }
        return;
      }
      const nl = this.#stdoutBuf.indexOf("\n");
      if (nl === -1) return;
      const line = this.#stdoutBuf.slice(0, nl).trim();
      this.#stdoutBuf = this.#stdoutBuf.slice(nl + 1);
      const pending = this.#inflight;
      this.#inflight = null;
      if (!pending) return;
      clearTimeout(pending.timer);
      try {
        const parsed = JSON.parse(line) as { ok?: boolean; result?: unknown; error?: string };
        if (parsed.ok) {
          pending.resolve(parsed.result);
        } else {
          pending.reject(new Error(parsed.error || this.#stderrBuf.trim() || "Vitryc engine worker error"));
        }
      } catch {
        pending.reject(
          new Error(`Invalid JSON from Vitryc worker: ${this.#stderrBuf.trim() || line.slice(0, 200)}`),
        );
      }
    });

    child.stderr.on("data", (chunk: Buffer) => {
      if (this.#stderrBuf.length < 65_536) {
        this.#stderrBuf += chunk.toString("utf8");
      }
    });

    const handleExit = (err?: Error) => {
      if (this.#child === child) this.#child = null;
      const pending = this.#inflight;
      if (pending) {
        this.#inflight = null;
        clearTimeout(pending.timer);
        pending.reject(
          err ?? new Error(this.#stderrBuf.trim() || "Vitryc Python worker exited unexpectedly"),
        );
      }
    };
    child.on("error", (err) => handleExit(err));
    child.on("close", () => handleExit());
    return child;
  }

  #killChild(child: ChildProcessWithoutNullStreams | null): void {
    if (!child) return;
    if (this.#child === child) this.#child = null;
    try {
      child.stdin.end();
    } catch {
      // Ignore broken stdin when tearing down.
    }
    if (child.exitCode === null && !child.killed) {
      child.kill("SIGKILL");
    }
  }

  async call<T>(payload: Record<string, unknown>): Promise<T> {
    let release!: () => void;
    const prev = this.#queue;
    this.#queue = new Promise<void>((r) => {
      release = r;
    });
    await prev;
    try {
      return await new Promise<T>((resolve, reject) => {
        const child = this.#ensureChild();
        this.#stderrBuf = "";
        const timer = setTimeout(() => {
          if (this.#inflight?.timer === timer) {
            this.#inflight = null;
            this.#killChild(child);
            reject(new Error(`Vitryc Python worker timed out after ${this.#timeoutMs}ms`));
          }
        }, this.#timeoutMs);
        this.#inflight = {
          resolve: (v) => resolve(v as T),
          reject,
          timer,
        };
        child.stdin.write(JSON.stringify(payload) + "\n");
      });
    } finally {
      release();
    }
  }

  close(): void {
    this.#closed = true;
    const pending = this.#inflight;
    this.#inflight = null;
    if (pending) {
      clearTimeout(pending.timer);
      pending.reject(new Error("Vitryc Python worker closed"));
    }
    this.#killChild(this.#child);
  }
}
