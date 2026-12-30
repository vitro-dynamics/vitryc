import { Activity, Database, Plug, ShieldCheck } from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";
import { UiBadge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { CodeBlock } from "@/components/ui/code-block";
import { Input } from "@/components/ui/input";
import {
  Tabs,
  TabsContent,
  TabsList,
  TabsTrigger,
} from "@/components/ui/tabs";
import { Notice } from "../shared/ui";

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

type PresetId =
  | "docker-local"
  | "neon"
  | "supabase"
  | "northflank"
  | "rds"
  | "lightweight";

const PRESETS: Array<{
  id: PresetId;
  shortLabel: string;
  title: string;
  badge: string;
  summary: string;
  envSnippet: string;
  pythonSnippet: string;
}> = [
  {
    id: "docker-local",
    shortLabel: "Docker Local",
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
    shortLabel: "Neon",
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
    shortLabel: "Supabase",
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
    shortLabel: "Northflank",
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
    shortLabel: "AWS / Azure",
    title: "AWS RDS / Azure Flexible Server / Cloud SQL",
    badge: "Private VPC",
    summary:
      "Bring any existing PostgreSQL 15–17 instance or deploy via infra/opentofu/{aws,azure}. Set wal_level=logical to enable live Electric Sync.",
    envSnippet: `export VITRYC_STUDIO_DSN="postgresql://vitryc:pass@vitryc.cluster-xyz.us-east-1.rds.amazonaws.com:5432/vitryc?sslmode=require"
export VITRYC_LOCAL_MODE=0
docker compose up -d gateway studio electric`,
    pythonSnippet: `import os, vitryc

store = vitryc.ExecutionStore(os.environ["VITRYC_STUDIO_DSN"])`,
  },
  {
    id: "lightweight",
    shortLabel: "CI Fallback",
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
  const json = (await res.json()) as {
    data?: T;
    errors?: Array<{ message: string }>;
  };
  if (json.errors?.length)
    throw new Error(json.errors[0]?.message || "Database request failed");
  return json.data ?? null;
}

export function DatabaseView() {
  const [status, setStatus] = useState<DatabaseStatus | null>(null);
  const [activeTab, setActiveTab] = useState("status");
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
      setProbeError(
        err instanceof Error ? err.message : "Connection test failed",
      );
    } finally {
      setTesting(false);
    }
  }

  return (
    <div className="space-y-5">
      <div className="head">
        <div>
          <p className="label">Storage &amp; Sync</p>
          <h1>Database</h1>
        </div>
        <UiBadge variant={status?.preferred ? "clear" : "default"}>
          {status
            ? status.preferred
              ? "PostgreSQL 17 · Preferred"
              : `${status.backend} · Fallback`
            : "PostgreSQL 17"}
        </UiBadge>
      </div>

      <Tabs
        value={activeTab}
        onValueChange={setActiveTab}
        className="w-full gap-5"
      >
        <TabsList
          variant="line"
          aria-label="Database sections"
          className="h-auto w-full justify-start overflow-x-auto border-b border-border pb-0"
        >
          <TabsTrigger value="status">
            <Database size={14} aria-hidden="true" />
            Storage &amp; Sync
          </TabsTrigger>
          <TabsTrigger value="providers">
            <Plug size={14} aria-hidden="true" />
            Connect Provider
          </TabsTrigger>
          <TabsTrigger value="probe">
            <Activity size={14} aria-hidden="true" />
            Test Connection
          </TabsTrigger>
        </TabsList>

        <TabsContent value="status">
          <div className="connect-single">
            <section className="panel" aria-label="Active database status">
              <header>
                <div>
                  <h2>Active storage</h2>
                  <p className="minor">
                    PostgreSQL 17 is the single unified database for Vitryc
                    traces, forks, Better Auth organizations/API keys, and live
                    Electric Sync.
                  </p>
                </div>
                <UiBadge variant={status?.electricEnabled ? "clear" : "default"}>
                  {status?.electricEnabled ? "Electric Live" : "Postgres Core"}
                </UiBadge>
              </header>

              <div className="space-y-4 p-5">
                {status ? (
                  <div className="overflow-x-auto border border-border">
                    <table className="w-full border-collapse text-left text-xs">
                      <tbody className="divide-y divide-border bg-card">
                        <tr>
                          <th className="w-48 bg-muted/60 px-4 py-3 font-mono font-semibold text-muted-foreground">
                            Engine
                          </th>
                          <td className="px-4 py-3 text-foreground">
                            <b>
                              {status.backend === "postgres"
                                ? "PostgreSQL"
                                : "SQLite (fallback)"}
                            </b>{" "}
                            <span className="text-muted-foreground">
                              (schema v{status.schemaVersion})
                            </span>
                          </td>
                        </tr>
                        <tr>
                          <th className="bg-muted/60 px-4 py-3 font-mono font-semibold text-muted-foreground">
                            Connection
                          </th>
                          <td className="px-4 py-3">
                            <code className="font-mono text-xs">
                              {status.targetRedacted}
                            </code>
                          </td>
                        </tr>
                        <tr>
                          <th className="bg-muted/60 px-4 py-3 font-mono font-semibold text-muted-foreground">
                            Recorded runs &amp; forks
                          </th>
                          <td className="px-4 py-3 font-mono font-semibold text-primary">
                            {status.runCount}
                          </td>
                        </tr>
                        <tr>
                          <th className="bg-muted/60 px-4 py-3 font-mono font-semibold text-muted-foreground">
                            Auth &amp; orgs store
                          </th>
                          <td className="px-4 py-3">
                            {status.authBackend === "postgres"
                              ? "PostgreSQL (Better Auth)"
                              : "SQLite"}
                          </td>
                        </tr>
                        <tr>
                          <th className="bg-muted/60 px-4 py-3 font-mono font-semibold text-muted-foreground">
                            Electric live sync
                          </th>
                          <td className="px-4 py-3">
                            {status.electricEnabled ? (
                              <>
                                <b>Connected</b> ·{" "}
                                <code className="font-mono text-xs">
                                  {status.syncedTables.join(", ")}
                                </code>
                              </>
                            ) : (
                              <span className="text-muted-foreground">
                                Disabled (enable PostgreSQL + Electric)
                              </span>
                            )}
                          </td>
                        </tr>
                      </tbody>
                    </table>
                  </div>
                ) : (
                  <p className="text-sm text-muted-foreground">
                    Run <code>make up</code> to connect Studio directly to local
                    Docker Postgres 17 + Electric Sync, or set{" "}
                    <code>VITRYC_STUDIO_DSN</code> to any deployed Postgres URL.
                  </p>
                )}
              </div>
            </section>

            <section className="panel" aria-label="Recommended storage modes">
              <header>
                <div>
                  <h2>
                    <ShieldCheck size={15} aria-hidden="true" /> Recommended
                    topologies
                  </h2>
                </div>
              </header>
              <dl className="terms">
                <dt>Local development</dt>
                <dd>
                  <b>Docker Postgres 17 + Electric</b> via <code>make up</code>.
                  Fully contained on your machine, zero SQLite drift, instant
                  live updates.
                </dd>
                <dt>Teams &amp; production</dt>
                <dd>
                  <b>Any managed Postgres</b> (Neon, Supabase, Northflank, AWS
                  RDS, Azure Flexible Server) with one{" "}
                  <code>VITRYC_STUDIO_DSN</code> env var.
                </dd>
                <dt>CI &amp; offline unit tests</dt>
                <dd>
                  <b>In-memory fallback</b> (
                  <code>ExecutionStore(":memory:")</code>) keeps{" "}
                  <code>vitryc</code> core zero-dependency when running quick
                  tests without Docker.
                </dd>
              </dl>
            </section>
          </div>
        </TabsContent>

        <TabsContent value="providers">
          <div className="connect-single">
            <section className="panel" aria-label="Database deployment options">
              <header>
                <div>
                  <h2>Connect a database</h2>
                  <p className="minor">
                    Pick a standalone local container or any managed Postgres
                    provider. Vitryc creates <code>vitryc_sync.runs</code> and{" "}
                    <code>vitryc_sync.spans</code> automatically on first
                    connect.
                  </p>
                </div>
                <UiBadge variant="default">PostgreSQL 17</UiBadge>
              </header>

              <div className="space-y-5 p-5">
                <Tabs
                  value={selected}
                  onValueChange={(v) => setSelected(v as PresetId)}
                  className="w-full gap-4"
                >
                  <TabsList
                    variant="line"
                    aria-label="Database providers"
                    className="h-auto w-full justify-start overflow-x-auto border-b border-border pb-0"
                  >
                    {PRESETS.map((item) => (
                      <TabsTrigger key={item.id} value={item.id}>
                        {item.shortLabel}
                      </TabsTrigger>
                    ))}
                  </TabsList>

                  {PRESETS.map((item) => (
                    <TabsContent
                      key={item.id}
                      value={item.id}
                      className="space-y-4 pt-1"
                    >
                      <div className="flex flex-wrap items-start justify-between gap-3 border border-border bg-background p-4">
                        <div className="min-w-0 space-y-1">
                          <h3 className="text-sm font-semibold text-foreground">
                            {item.title}
                          </h3>
                          <p className="text-xs leading-relaxed text-muted-foreground">
                            {item.summary}
                          </p>
                        </div>
                        <UiBadge variant="default">{item.badge}</UiBadge>
                      </div>

                      <CodeBlock
                        code={item.envSnippet}
                        lang="bash"
                        filename="Docker / Environment"
                        label="Environment config"
                      />
                      <CodeBlock
                        code={item.pythonSnippet}
                        lang="python"
                        filename="Python SDK"
                        label="Python snippet"
                      />
                    </TabsContent>
                  ))}
                </Tabs>
              </div>
            </section>
          </div>
        </TabsContent>

        <TabsContent value="probe">
          <div className="connect-single">
            <section
              className="panel"
              aria-label="Test deployed Postgres connection"
            >
              <header>
                <div>
                  <h2>Test a Postgres URL</h2>
                  <p className="minor">
                    Verify connectivity, server version, latency, and Electric{" "}
                    <code>wal_level=logical</code> support for any deployed
                    Postgres. Credentials are never saved or logged.
                  </p>
                </div>
                <UiBadge variant="default">Read-only probe</UiBadge>
              </header>

              <div className="space-y-4 p-5">
                <form onSubmit={(e) => void runProbe(e)} className="space-y-3">
                  <label
                    htmlFor="pg-dsn-input"
                    className="block space-y-1.5 text-xs font-medium text-foreground"
                  >
                    <span>PostgreSQL connection URL</span>
                    <Input
                      id="pg-dsn-input"
                      type="password"
                      placeholder="postgresql://user:pass@host:5432/vitryc?sslmode=require"
                      value={dsn}
                      disabled={testing}
                      autoComplete="off"
                      spellCheck={false}
                      onChange={(e) => setDsn(e.target.value)}
                    />
                  </label>
                  <Button
                    type="submit"
                    variant="default"
                    disabled={testing || !dsn.trim()}
                  >
                    {testing ? "Testing…" : "Test connection"}
                  </Button>
                </form>

                {probeError && <Notice tone="bad">{probeError}</Notice>}
                {probe && (
                  <Notice tone={probe.electricReady ? "good" : "warn"}>
                    Connected to <code>{probe.targetRedacted}</code> (
                    {probe.database}) in <b>{probe.latencyMs} ms</b> — Postgres{" "}
                    {probe.serverVersion}, <code>wal_level={probe.walLevel}</code>{" "}
                    {probe.electricReady
                      ? "(Electric Sync ready)"
                      : "(set wal_level=logical for Electric Sync)"}
                    .
                  </Notice>
                )}
              </div>
            </section>
          </div>
        </TabsContent>
      </Tabs>
    </div>
  );
}
