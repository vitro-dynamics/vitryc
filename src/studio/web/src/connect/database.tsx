import { useEffect, useState, type FormEvent } from "react";
import { Copy, Notice } from "../shared/ui";

type DatabaseStatus = {
  backend: string;
  targetRedacted: string;
  schemaVersion: number;
  runCount: number;
  electricEnabled: boolean;
  electricOrigin: string | null;
  syncedTables: string[];
  authBackend: string;
  preferred: boolean;
};

type ProbeResult = {
  ok: boolean;
  backend: string;
  targetRedacted: string;
  database: string;
  serverVersion: string;
  walLevel: string;
  electricReady: boolean;
  latencyMs: number;
};

type PresetId = "docker-local" | "neon" | "supabase" | "northflank" | "rds" | "lightweight";

const PRESETS: Array<{
  id: PresetId;
  title: string;
  badge: string;
  summary: string;
  envSnippet: string;
  pythonSnippet: string;
}> = [
  {
    id: "docker-local",
    title: "Standalone Local (Docker Postgres 17 + Electric)",
    badge: "Preferred · Local",
    summary:
      "All-contained local Postgres 17 + Electric Sync + Studio in one command. Zero config, identical engine to production, zero SQLite files.",
    envSnippet: `# Starts Postgres 17 + Electric Sync + Better Auth + Studio on :8129
make up`,
    pythonSnippet: `import vitryc

# Picks up VITRYC_STUDIO_DSN / DATABASE_URL automatically (Postgres 17)
store = vitryc.ExecutionStore.from_env()`,
  },
  {
    id: "neon",
    title: "Neon Serverless Postgres",
    badge: "Preferred · Cloud",
    summary:
      "Point Vitryc at any Neon branch URL. Supports logical replication for Electric Sync and instant branching for staging.",
    envSnippet: `export VITRYC_STUDIO_DSN="postgresql://user:pass@ep-example.us-east-2.aws.neon.tech/vitryc?sslmode=require"
export VITRYC_LOCAL_MODE=0
docker compose up -d gateway studio electric`,
    pythonSnippet: `import os, vitryc

store = vitryc.ExecutionStore(os.environ["VITRYC_STUDIO_DSN"])`,
  },
  {
    id: "supabase",
    title: "Supabase Postgres",
    badge: "Managed Postgres",
    summary:
      "Use the direct Postgres connection string (port 5432, session mode) so Vitryc tables and Electric logical replication run natively.",
    envSnippet: `export VITRYC_STUDIO_DSN="postgresql://postgres:pass@db.<project-ref>.supabase.co:5432/postgres?sslmode=require"
export VITRYC_LOCAL_MODE=0
docker compose up -d gateway studio electric`,
    pythonSnippet: `import os, vitryc

store = vitryc.ExecutionStore(os.environ["VITRYC_STUDIO_DSN"])`,
  },
  {
    id: "northflank",
    title: "Northflank Managed Postgres (VPC)",
    badge: "Preferred · Self-Host",
    summary:
      "Private VPC deployment using the included infra/northflank manifests. Runs Studio, Better Auth, and Electric against one managed Postgres addon.",
    envSnippet: `# Bind Northflank Postgres addon connection string to VITRYC_STUDIO_DSN
export VITRYC_STUDIO_DSN="postgresql://vitryc:pass@p01--postgres--internal:5432/vitryc?sslmode=require"
export VITRYC_LOCAL_MODE=0`,
    pythonSnippet: `import os, vitryc

store = vitryc.ExecutionStore(os.environ["VITRYC_STUDIO_DSN"])`,
  },
  {
    id: "rds",
    title: "AWS RDS / Cloud SQL / Standalone Postgres",
    badge: "Enterprise VPC",
    summary:
      "Bring any existing PostgreSQL 15+ instance. Set rds.logical_replication=1 (wal_level=logical) to enable live Electric Sync.",
    envSnippet: `export VITRYC_STUDIO_DSN="postgresql://vitryc:pass@vitryc.cluster-xyz.us-east-1.rds.amazonaws.com:5432/vitryc?sslmode=require"
export VITRYC_LOCAL_MODE=0
docker compose up -d gateway studio electric`,
    pythonSnippet: `import os, vitryc

store = vitryc.ExecutionStore(os.environ["VITRYC_STUDIO_DSN"])`,
  },
  {
    id: "lightweight",
    title: "Lightweight Zero-Dep Fallback (CI / Unit Tests)",
    badge: "Fallback · Offline",
    summary:
      "In-memory or single-file fallback for offline pytest/unittest CI when you do not want to start Postgres. Use Postgres for Studio and production.",
    envSnippet: `# Zero external dependencies inside CI or local unit tests
make test-core`,
    pythonSnippet: `import vitryc

# Zero dependencies, in-memory only (ideal for pytest / GitHub Actions)
store = vitryc.ExecutionStore(":memory:")`,
  },
];

async function dbGql<T>(
  query: string,
  variables?: Record<string, unknown>,
): Promise<T | null> {
  const res = await fetch("/api/auth/graphql", {
    method: "POST",
    headers: { "Content-Type": "application/json", Accept: "application/json" },
    credentials: "same-origin",
    cache: "no-store",
    body: JSON.stringify(variables ? { query, variables } : { query }),
  });
  if (!res.ok) return null;
  const json = (await res.json()) as { data?: T; errors?: Array<{ message: string }> };
  if (json.errors?.length) throw new Error(json.errors[0]?.message || "Database request failed");
  return json.data ?? null;
}

export function DatabaseView() {
  const [status, setStatus] = useState<DatabaseStatus | null>(null);
  const [selected, setSelected] = useState<PresetId>("docker-local");
  const [dsn, setDsn] = useState("");
  const [testing, setTesting] = useState(false);
  const [probe, setProbe] = useState<ProbeResult | null>(null);
  const [probeError, setProbeError] = useState("");

  useEffect(() => {
    let live = true;
    void (async () => {
      try {
        const data = await dbGql<{ databaseStatus: DatabaseStatus }>(
          `{ databaseStatus { backend targetRedacted schemaVersion runCount electricEnabled electricOrigin syncedTables authBackend preferred } }`,
        );
        if (live && data?.databaseStatus) {
          setStatus(data.databaseStatus);
        }
      } catch {
        // Standalone Studio without TypeScript gateway running.
      }
    })();
    return () => {
      live = false;
    };
  }, []);

  const preset = PRESETS.find((p) => p.id === selected) ?? PRESETS[0]!;

  async function runProbe(e: FormEvent) {
    e.preventDefault();
    if (!dsn.trim() || testing) return;
    setTesting(true);
    setProbe(null);
    setProbeError("");
    try {
      const data = await dbGql<{ testDatabaseConnection: ProbeResult }>(
        `mutation TestDb($dsn: String!) {
          testDatabaseConnection(dsn: $dsn) {
            ok backend targetRedacted database serverVersion walLevel electricReady latencyMs
          }
        }`,
        { dsn: dsn.trim() },
      );
      if (data?.testDatabaseConnection) {
        setProbe(data.testDatabaseConnection);
      } else {
        setProbeError("Database gateway unavailable in this mode.");
      }
    } catch (err) {
      setProbeError(err instanceof Error ? err.message : "Connection test failed");
    } finally {
      setTesting(false);
    }
  }

  return (
    <>
      <div className="head">
        <div>
          <p className="label">Storage &amp; Sync</p>
          <h1>Database</h1>
        </div>
      </div>

      <div className="columns">
        <div>
          <section className="panel" aria-label="Active database status">
            <header>
              <h2>Active storage</h2>
              <span className="mono">
                {status
                  ? status.preferred
                    ? "postgres · preferred"
                    : `${status.backend} · fallback`
                  : "postgres · docker"}
              </span>
            </header>
            <p className="minor">
              PostgreSQL 17 is the single unified database for Vitryc traces, forks, Better Auth
              organizations/API keys, and live Electric Sync.
            </p>
            {status ? (
              <dl className="inset">
                <dt>Engine</dt>
                <dd>
                  <b>{status.backend === "postgres" ? "PostgreSQL" : "SQLite (fallback)"}</b>{" "}
                  <span className="minor">(schema v{status.schemaVersion})</span>
                </dd>
                <dt>Connection</dt>
                <dd>
                  <code className="mono">{status.targetRedacted}</code>
                </dd>
                <dt>Recorded runs &amp; forks</dt>
                <dd>{status.runCount}</dd>
                <dt>Auth &amp; orgs store</dt>
                <dd>{status.authBackend === "postgres" ? "PostgreSQL (Better Auth)" : "SQLite"}</dd>
                <dt>Electric live sync</dt>
                <dd>
                  {status.electricEnabled ? (
                    <>
                      <b>Connected</b>{" "}
                      <code className="mono">{status.syncedTables.join(", ")}</code>
                    </>
                  ) : (
                    <span className="minor">Disabled (enable PostgreSQL + Electric)</span>
                  )}
                </dd>
              </dl>
            ) : (
              <p className="minor">
                Run <code>make up</code> to connect Studio directly to local Docker Postgres 17 +
                Electric Sync, or set <code>VITRYC_STUDIO_DSN</code> to any deployed Postgres URL.
              </p>
            )}
          </section>

          <section className="panel" aria-label="Database deployment options">
            <header>
              <h2>Connect a database</h2>
              <span className="mono">PostgreSQL preferred</span>
            </header>
            <p className="minor">
              Pick a standalone local container or any managed Postgres provider. Vitryc creates{" "}
              <code>vitryc_sync.runs</code> and <code>vitryc_sync.spans</code> automatically on
              first connect.
            </p>
            <div className="access-list">
              <div style={{ display: "flex", flexWrap: "wrap", gap: "0.5rem" }}>
                {PRESETS.map((item) => (
                  <button
                    key={item.id}
                    type="button"
                    className={item.id === selected ? "button primary small" : "button small"}
                    onClick={() => setSelected(item.id)}
                  >
                    {item.title.split(" (")[0]}
                  </button>
                ))}
              </div>
              <div className="inset">
                <div className="between">
                  <h3>{preset.title}</h3>
                  <span className="mono">{preset.badge}</span>
                </div>
                <p className="minor">{preset.summary}</p>
              </div>
              <div className="snippet">
                <div className="between">
                  <span className="mono">Docker / Environment</span>
                  <Copy value={preset.envSnippet} label="Environment config" />
                </div>
                <pre tabIndex={0}>
                  <code>{preset.envSnippet}</code>
                </pre>
              </div>
              <div className="snippet">
                <div className="between">
                  <span className="mono">Python SDK</span>
                  <Copy value={preset.pythonSnippet} label="Python snippet" />
                </div>
                <pre tabIndex={0}>
                  <code>{preset.pythonSnippet}</code>
                </pre>
              </div>
            </div>
          </section>
        </div>

        <div>
          <section className="panel" aria-label="Test deployed Postgres connection">
            <header>
              <h2>Test a Postgres URL</h2>
              <span className="mono">read-only</span>
            </header>
            <p className="minor">
              Verify connectivity, server version, latency, and Electric{" "}
              <code>wal_level=logical</code> support for any deployed Postgres (Neon, Supabase,
              Northflank, RDS, or local). Credentials are never saved or logged.
            </p>
            <form onSubmit={(e) => void runProbe(e)} className="access-list">
              <label htmlFor="pg-dsn-input">PostgreSQL connection URL</label>
              <input
                id="pg-dsn-input"
                type="password"
                placeholder="postgresql://user:pass@host:5432/vitryc?sslmode=require"
                value={dsn}
                disabled={testing}
                autoComplete="off"
                spellCheck={false}
                onChange={(e) => setDsn(e.target.value)}
              />
              <button className="button primary" disabled={testing || !dsn.trim()}>
                {testing ? "Testing…" : "Test connection"}
              </button>
            </form>
            {probeError && <Notice tone="bad">{probeError}</Notice>}
            {probe && (
              <Notice>
                Connected to <code>{probe.targetRedacted}</code> ({probe.database}) in{" "}
                <b>{probe.latencyMs} ms</b> — Postgres {probe.serverVersion},{" "}
                <code>wal_level={probe.walLevel}</code>{" "}
                {probe.electricReady
                  ? "(Electric Sync ready)"
                  : "(set wal_level=logical for Electric Sync)"}
                .
              </Notice>
            )}
          </section>

          <section className="panel" aria-label="What is preferred">
            <header>
              <h2>What’s preferred?</h2>
            </header>
            <dl className="terms">
              <dt>Local development</dt>
              <dd>
                <b>Docker Postgres 17 + Electric</b> via <code>make up</code>. Fully contained on
                your machine, zero SQLite drift, instant live updates.
              </dd>
              <dt>Teams &amp; production</dt>
              <dd>
                <b>Any managed Postgres</b> (Neon, Supabase, Northflank, RDS) with one{" "}
                <code>VITRYC_STUDIO_DSN</code> env var. One database powers traces, forks,
                Better Auth orgs/API keys, and Electric Sync.
              </dd>
              <dt>CI &amp; offline unit tests</dt>
              <dd>
                <b>In-memory fallback</b> (<code>ExecutionStore(":memory:")</code>) keeps{" "}
                <code>vitryc</code> core zero-dependency when running quick tests without Docker.
              </dd>
            </dl>
          </section>
        </div>
      </div>
    </>
  );
}
