/**
 * Bounded subprocess JSON-RPC client for the zero-dep Vitryc Python engine worker.
 * Uses spawn without a shell so user inputs can never inject commands.
 */
import { spawn } from "node:child_process";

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

export class PythonEngineWorker {
  readonly #pythonBin: string;
  readonly #pythonPath: string | undefined;
  readonly #cwd: string | undefined;
  readonly #timeoutMs: number;

  constructor(opts: WorkerOptions = {}) {
    this.#pythonBin = opts.pythonBin ?? process.env.VITRYC_PYTHON ?? "python3";
    this.#pythonPath = opts.pythonPath ?? process.env.PYTHONPATH;
    this.#cwd = opts.cwd;
    this.#timeoutMs = opts.timeoutMs ?? 15_000;
  }

  async call<T>(payload: Record<string, unknown>): Promise<T> {
    return new Promise<T>((resolve, reject) => {
      const env = { ...process.env };
      if (this.#pythonPath) env.PYTHONPATH = this.#pythonPath;
      const child = spawn(this.#pythonBin, ["-B", "-m", "vitryc.worker"], {
        cwd: this.#cwd,
        env,
        stdio: ["pipe", "pipe", "pipe"],
      });

      let stdout = "";
      let stderr = "";
      let settled = false;
      const maxBytes = 8 * 1024 * 1024;

      const timer = setTimeout(() => {
        if (!settled) {
          settled = true;
          child.kill("SIGKILL");
          reject(new Error(`Vitryc Python worker timed out after ${this.#timeoutMs}ms`));
        }
      }, this.#timeoutMs);

      child.stdout.on("data", (chunk: Buffer) => {
        stdout += chunk.toString("utf8");
        if (stdout.length > maxBytes && !settled) {
          settled = true;
          clearTimeout(timer);
          child.kill("SIGKILL");
          reject(new Error("Vitryc Python worker exceeded output size limit"));
        }
      });
      child.stderr.on("data", (chunk: Buffer) => {
        if (stderr.length < 65_536) {
          stderr += chunk.toString("utf8");
        }
      });
      child.on("error", (err) => {
        if (!settled) {
          settled = true;
          clearTimeout(timer);
          reject(err);
        }
      });
      child.on("close", () => {
        if (settled) return;
        settled = true;
        clearTimeout(timer);
        const line = stdout.trim().split("\n").at(-1) ?? "";
        try {
          const parsed = JSON.parse(line) as { ok?: boolean; result?: T; error?: string };
          if (parsed.ok) {
            resolve(parsed.result as T);
          } else {
            reject(new Error(parsed.error || stderr.trim() || "Vitryc engine worker error"));
          }
        } catch {
          reject(new Error(`Invalid JSON from Vitryc worker: ${stderr.trim() || stdout.slice(0, 200)}`));
        }
      });

      child.stdin.end(JSON.stringify(payload));
    });
  }
}
