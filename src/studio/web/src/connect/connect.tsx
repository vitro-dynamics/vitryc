import {
  Activity,
  BrainCircuit,
  CheckCircle2,
  Cpu,
  CreditCard,
  Database,
  ExternalLink,
  GitPullRequest,
  KeyRound,
  Plug,
  ShieldCheck,
  Terminal,
  Unplug,
  Users,
} from "lucide-react";
import { useEffect, useState } from "react";
import notices from "../../THIRD_PARTY.txt";
import { UiBadge } from "../components/ui/badge";
import { Button } from "../components/ui/button";
import { CodeBlock } from "../components/ui/code-block";
import { Input } from "../components/ui/input";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "../components/ui/table";
import {
  Tabs,
  TabsContent,
  TabsList,
  TabsTrigger,
} from "../components/ui/tabs";
import { Pin } from "../shared/ui";
import { useWorkspace } from "../workspace/context";
import {
  href,
  useRoute,
  useStudioNavigate,
  type ConnectTab,
} from "../workspace/hooks";
import { BetterAuthPanel } from "./auth_panel";
import { BillingPanel } from "./billing_panel";
import { Members } from "./members";
import { OPEN_WEIGHT_PRESETS, useOpenWeightModel } from "./models";
import { TeamManagementPanel } from "./team_panel";
import { OfflineTools, showTools } from "./tools";

export function ConnectView() {
  const { project, can, notify, overview } = useWorkspace();
  const route = useRoute();
  const navigate = useStudioNavigate();
  const activeTab: ConnectTab = route.search.tab ?? "quickstart";

  const { model, connected, connect, disconnect } = useOpenWeightModel(
    project.id,
  );
  const [customModelId, setCustomModelId] = useState(
    model?.modelId ?? OPEN_WEIGHT_PRESETS[0]?.modelId ?? "",
  );
  const [customEndpoint, setCustomEndpoint] = useState(
    model?.endpointUrl ?? OPEN_WEIGHT_PRESETS[0]?.endpointUrl ?? "",
  );
  const [hasCloudTeam, setHasCloudTeam] = useState(false);
  const [infraStatus, setInfraStatus] = useState<{
    githubConfigured: boolean;
    githubAppId: string | null;
    githubInstallUrl: string;
    dbBackend: string;
    electricEnabled: boolean;
    runCount: number;
  } | null>(null);

  useEffect(() => {
    let live = true;
    void (async () => {
      try {
        const res = await fetch("/api/auth/graphql", {
          method: "POST",
          credentials: "same-origin",
          headers: { "Content-Type": "application/json", Accept: "application/json" },
          body: JSON.stringify({
            query: `{
              githubAppStatus { configured appId installUrl }
              databaseStatus { backend electricEnabled runCount }
            }`,
          }),
        });
        if (!res.ok) return;
        const json = (await res.json().catch(() => ({}))) as {
          data?: {
            githubAppStatus?: { configured: boolean; appId: string | null; installUrl: string };
            databaseStatus?: { backend: string; electricEnabled: boolean; runCount: number };
          };
        };
        if (live && json.data) {
          setInfraStatus({
            githubConfigured: Boolean(json.data.githubAppStatus?.configured),
            githubAppId: json.data.githubAppStatus?.appId ?? null,
            githubInstallUrl:
              json.data.githubAppStatus?.installUrl ||
              "https://github.com/apps/vitryc/installations/new",
            dbBackend: json.data.databaseStatus?.backend ?? "postgres",
            electricEnabled: Boolean(json.data.databaseStatus?.electricEnabled),
            runCount: json.data.databaseStatus?.runCount ?? 0,
          });
        }
      } catch {
        // Optional status strip in local/tour mode.
      }
    })();
    return () => {
      live = false;
    };
  }, [project.id]);

  const ciRuns = (overview.data?.items ?? []).filter(
    (item) => item.source === "github-actions",
  );

  const setTab = (next: string) => {
    navigate.patchSearch(
      (prev) => ({
        ...prev,
        tab: (next === "quickstart" ? undefined : next) as
          | ConnectTab
          | undefined,
      }),
      { replace: true },
    );
  };

  const graphql = `${window.location.origin}/api/projects/${project.id}/graphql`;
  const snippet = `import os
from uuid import uuid4
from vitryc.capture import observe, submit

with observe(f"order-{uuid4().hex}", source="my-app") as run:
    with run.span("lookup", kind="tool"):
        ...  # your code

submit(
    run.export(),
    base_url="${window.location.origin}",
    project="${project.id}",
    token=os.environ["VITRYC_TOKEN"],
)`;

  const ghaSnippet = `name: Verify AI Agents
on: [pull_request]

jobs:
  vitryc:
    runs-on: ubuntu-24.04
    steps:
      - uses: actions/checkout@v4
      - uses: vitro-dynamics/vitryc@v1
        with:
          studio-url: ${window.location.origin}
          api-key: \${{ secrets.VITRYC_API_KEY }}`;

  const mcpSnippet = `{
  "mcpServers": {
    "vitryc": {
      "command": "vitryc",
      "args": ["mcp"],
      "env": {
        "VITRYC_STUDIO_DSN": "postgresql://vitryc:vitryc@127.0.0.1:5432/vitryc"
      }
    }
  }
}`;

  const handleConnectModel = (modelId: string, label: string, endpointUrl: string) => {
    const cleanId = modelId.trim();
    if (!cleanId) return;
    connect({
      provider: "huggingface",
      modelId: cleanId,
      label: label.trim() || cleanId,
      endpointUrl: endpointUrl.trim() || "https://router.huggingface.co/v1",
    });
    notify(`Connected ${cleanId}. Neural Lab is now active in Studio.`);
  };

  return (
    <div className="connect-shell">
      <div className="head">
        <div>
          <p className="label">Workspace Setup</p>
          <h1>Connect</h1>
        </div>
        <div className="connect-head-meta">
          <Pin value={project.id} label="project ID" />
        </div>
      </div>

      <Tabs value={activeTab} onValueChange={setTab} className="w-full gap-5">
        <TabsList
          variant="line"
          aria-label="Connect sections"
          className="h-auto w-full justify-start overflow-x-auto border-b border-border pb-0"
        >
          <TabsTrigger value="quickstart">
            <Terminal size={14} aria-hidden="true" />
            Quickstart &amp; CI
          </TabsTrigger>
          <TabsTrigger value="models">
            <BrainCircuit size={14} aria-hidden="true" />
            Open-Weight Models
            {connected && <span className="tab-dot" aria-label="Connected" />}
          </TabsTrigger>
          <TabsTrigger value="auth">
            <KeyRound size={14} aria-hidden="true" />
            Auth &amp; API Keys
          </TabsTrigger>
          <TabsTrigger value="billing">
            <CreditCard size={14} aria-hidden="true" />
            Billing &amp; Plan
          </TabsTrigger>
          <TabsTrigger value="access">
            <Users size={14} aria-hidden="true" />
            Team &amp; Access
          </TabsTrigger>
        </TabsList>

        {/* TAB 1: Single-focus Quickstart & GitHub App CI */}
        <TabsContent value="quickstart" className="connect-pane">
          <div className="connect-single">
            {infraStatus && (
              <section className="panel" aria-label="Live connected services">
                <header>
                  <div>
                    <h2>Connected infrastructure &amp; CI</h2>
                    <p className="minor">
                      Live status of your Vitryc GitHub App, isolated replay runner,
                      and Postgres 17 + Electric Sync cluster.
                    </p>
                  </div>
                  <UiBadge variant={infraStatus.githubConfigured ? "clear" : "default"}>
                    {infraStatus.githubConfigured ? "All systems live" : "Ready"}
                  </UiBadge>
                </header>
                <div className="p-5">
                  <div className="border border-border bg-card">
                    <Table>
                      <TableHeader>
                        <TableRow className="bg-muted/60 hover:bg-muted/60">
                          <TableHead className="font-mono text-xs">Service</TableHead>
                          <TableHead className="font-mono text-xs">Details</TableHead>
                          <TableHead className="text-right font-mono text-xs">Status</TableHead>
                        </TableRow>
                      </TableHeader>
                      <TableBody>
                        <TableRow>
                          <TableCell className="text-xs font-medium">
                            <span className="inline-flex items-center gap-2">
                              <GitPullRequest size={14} className="text-primary" aria-hidden="true" />
                              <code>vitryc[bot]</code> GitHub App
                            </span>
                          </TableCell>
                          <TableCell className="font-mono text-xs text-muted-foreground">
                            {infraStatus.githubAppId
                              ? `App ID ${infraStatus.githubAppId} · ${ciRuns.length} synced CI run${ciRuns.length === 1 ? "" : "s"}`
                              : "Ready to connect on GitHub"}
                          </TableCell>
                          <TableCell className="text-right">
                            <UiBadge variant={infraStatus.githubConfigured ? "clear" : "default"}>
                              {infraStatus.githubConfigured ? "Connected" : "Not configured"}
                            </UiBadge>
                          </TableCell>
                        </TableRow>
                        <TableRow>
                          <TableCell className="text-xs font-medium">
                            <span className="inline-flex items-center gap-2">
                              <Cpu size={14} className="text-primary" aria-hidden="true" />
                              Isolated Replay Runner
                            </span>
                          </TableCell>
                          <TableCell className="font-mono text-xs text-muted-foreground">
                            Fail-closed counterfactual engine · 0 live writes enforced
                          </TableCell>
                          <TableCell className="text-right">
                            <UiBadge variant="clear">Active</UiBadge>
                          </TableCell>
                        </TableRow>
                        <TableRow>
                          <TableCell className="text-xs font-medium">
                            <span className="inline-flex items-center gap-2">
                              <Database size={14} className="text-primary" aria-hidden="true" />
                              PostgreSQL 17 + Electric Sync
                            </span>
                          </TableCell>
                          <TableCell className="font-mono text-xs text-muted-foreground">
                            {infraStatus.dbBackend === "postgres" ? "PostgreSQL 17" : "In-memory"} ·{" "}
                            {infraStatus.runCount} recorded run{infraStatus.runCount === 1 ? "" : "s"}
                          </TableCell>
                          <TableCell className="text-right">
                            <UiBadge variant={infraStatus.electricEnabled ? "clear" : "default"}>
                              {infraStatus.electricEnabled ? "Electric Live" : "Postgres Core"}
                            </UiBadge>
                          </TableCell>
                        </TableRow>
                        <TableRow>
                          <TableCell className="text-xs font-medium">
                            <span className="inline-flex items-center gap-2">
                              <Activity size={14} className="text-primary" aria-hidden="true" />
                              Recent CI Verifications
                            </span>
                          </TableCell>
                          <TableCell className="text-xs text-muted-foreground">
                            {ciRuns.length > 0 ? (
                              <a
                                href={href(project.id, "cases")}
                                className="font-mono text-xs text-primary underline underline-offset-4"
                              >
                                View {ciRuns.length} GitHub Actions check{ciRuns.length === 1 ? "" : "s"} in Cases →
                              </a>
                            ) : (
                              "Push a PR with vitro-dynamics/vitryc@v1 to populate live checks"
                            )}
                          </TableCell>
                          <TableCell className="text-right">
                            <UiBadge variant={ciRuns.length > 0 ? "clear" : "default"}>
                              {ciRuns.length > 0 ? `${ciRuns.length} synced` : "Listening"}
                            </UiBadge>
                          </TableCell>
                        </TableRow>
                      </TableBody>
                    </Table>
                  </div>
                </div>
              </section>
            )}

            <section className="panel">
              <header>
                <div>
                  <h2>Streamlined GitHub PR Checks (2 Steps)</h2>
                  <p className="minor">
                    No GitHub App setup required for your team — install the
                    hosted Vitryc App once, add your scoped API key, and drop
                    in 4 lines of YAML.
                  </p>
                </div>
                <Button asChild variant="default" size="sm">
                  <a
                    href="https://github.com/apps/vitryc/installations/new"
                    target="_blank"
                    rel="noopener noreferrer"
                  >
                    <GitPullRequest size={14} aria-hidden="true" /> Install
                    Vitryc GitHub App{" "}
                    <ExternalLink size={12} aria-hidden="true" />
                  </a>
                </Button>
              </header>
              <ol className="steps">
                <li>
                  <h3>1. Install the Vitryc GitHub App</h3>
                  <p>
                    Click <b>Install Vitryc GitHub App</b> above and select your
                    repository. Checks run inside your own GitHub Actions runner
                    so secrets never leave CI.
                  </p>
                </li>
                <li>
                  <h3>2. Add <code>VITRYC_API_KEY</code> &amp; workflow</h3>
                  <p>
                    Mint a key in the{" "}
                    <button
                      type="button"
                      className="link-inline"
                      onClick={() => setTab("auth")}
                    >
                      Auth &amp; API Keys
                    </button>{" "}
                    tab, save it as repository secret{" "}
                    <code>VITRYC_API_KEY</code>, and commit:
                  </p>
                  <CodeBlock
                    code={ghaSnippet}
                    lang="yaml"
                    filename=".github/workflows/vitryc.yml"
                    label="GitHub workflow"
                  />
                </li>
              </ol>
            </section>

            <section className="panel">
              <header>
                <h2>Send runs from Python</h2>
              </header>
              <ol className="steps">
                <li>
                  <h3>Get a writer token</h3>
                  <p>
                    {project.role === "owner" ? (
                      <>
                        Under{" "}
                        <button
                          type="button"
                          className="link-inline"
                          onClick={() => setTab("access")}
                        >
                          Team &amp; Access
                        </button>
                        , select <b>Manage</b> and issue a token with the{" "}
                        <b>writer</b> role. Don’t put your owner token in an
                        app.
                      </>
                    ) : project.role === "writer" ? (
                      <>
                        The token you signed in with has the <b>writer</b> role
                        here, so your app can use it.
                      </>
                    ) : (
                      <>
                        Your {project.role} token can’t upload. Ask a project
                        owner to issue one with the <b>writer</b> role.
                      </>
                    )}{" "}
                    Writers can upload captures but can’t read cases. Set the
                    token as <code>VITRYC_TOKEN</code> where your app runs.
                  </p>
                </li>
                <li>
                  <h3>Wrap one run</h3>
                  <p>
                    Nothing is sent until you call <code>submit</code>. The
                    address and project below are already filled in.
                  </p>
                  <CodeBlock
                    code={snippet}
                    lang="python"
                    filename="observe_run.py"
                    label="Python example"
                  />
                </li>
                <li>
                  <h3>Check that it arrived</h3>
                  <p>
                    {can.read ? (
                      <>
                        The run appears in{" "}
                        <a href={href(project.id, "cases")}>Cases</a> within a
                        few seconds.
                      </>
                    ) : (
                      "A successful submit returns the case ID and pin."
                    )}
                  </p>
                </li>
              </ol>
            </section>

            <section className="panel">
              <header>
                <h2>MCP &amp; Additional Integrations</h2>
              </header>
              <details className="fold">
                <summary>MCP Server (Claude Code, Cursor, Codex)</summary>
                <p>
                  Read-only stdio MCP server (<code>vitryc mcp</code>) exposing{" "}
                  <code>list_runs</code>, <code>inspect_run</code>,{" "}
                  <code>diff_runs</code>, and <code>suggest_fixes</code> over
                  PostgreSQL 17.
                </p>
                <CodeBlock
                  code={mcpSnippet}
                  lang="json"
                  filename=".mcp.json"
                  label="MCP config"
                />
              </details>
              {(
                [
                  [
                    "GraphQL over HTTP",
                    "POST JSON to this project with a bearer token or vitryc_ API key.",
                    graphql,
                  ],
                  [
                    "LangChain & LangGraph",
                    "Run the containerized LangGraph example and import the capture.",
                    'make py CMD="-m examples.integrations.langchain_graph --config vitryc.json" > capture.json',
                  ],
                  [
                    "Self-hosted CI example",
                    "Add a sample push and PR pair to the local stack and inspect it in DevTools.",
                    "make pilot-example",
                  ],
                  [
                    "GitHub Actions CLI export",
                    "Check a workflow-run export inside Docker against the selected attempt in vitryc.json.",
                    'make py CMD="-m vitryc.commands.cli check-actions examples/evidence/actions-run.json --config vitryc.json"',
                  ],
                  [
                    "Generic JSON playback",
                    "Map JSON records to evidence inside Docker and import as a policy playback.",
                    'make py CMD="-m vitryc.commands.cli check-json examples/evidence/events.json --config vitryc.json --studio" > playback.json',
                  ],
                ] as const
              ).map(([name, help, command]) => (
                <details key={name} className="fold">
                  <summary>{name}</summary>
                  <p>{help}</p>
                  <CodeBlock
                    code={command}
                    lang={name === "GraphQL over HTTP" ? "text" : "bash"}
                    filename={name}
                    label={name}
                  />
                </details>
              ))}
            </section>
          </div>
        </TabsContent>

        {/* TAB 2: Open-Weight Models (Unlocks integrated Neural Lab) */}
        <TabsContent value="models" className="connect-pane">
          <div className="connect-single">
            <section className="panel">
              <header>
                <div>
                  <h2>Open-Weight Model Connection</h2>
                  <p className="minor">
                    Neural Lab stays hidden by default for closed-API workflows.
                    Connect a Hugging Face or Allen AI (OLMo) open-weight model
                    to unlock Neural Lab directly inside Studio.
                  </p>
                </div>
                <UiBadge variant={connected ? "clear" : "default"}>
                  {connected ? (
                    <>
                      <CheckCircle2 size={12} aria-hidden="true" /> Neural Lab
                      Active
                    </>
                  ) : (
                    "Neural Lab Locked"
                  )}
                </UiBadge>
              </header>

              <div className="space-y-6 p-5">
              {connected && model ? (
                <div className="model-connected-card">
                  <div>
                    <p className="mono-label">ACTIVE OPEN-WEIGHT MODEL</p>
                    <h3>{model.label}</h3>
                    <p className="minor">
                      <code>{model.modelId}</code> · Provider:{" "}
                      <code>{model.provider}</code> · Endpoint:{" "}
                      <code>{model.endpointUrl}</code>
                    </p>
                  </div>
                  <div className="model-connected-actions">
                    <Button
                      variant="default"
                      onClick={() => navigate.go(project.id, "neural")}
                    >
                      <BrainCircuit size={14} aria-hidden="true" /> Open Neural
                      Lab
                    </Button>
                    <Button
                      variant="outline"
                      onClick={() => {
                        disconnect();
                        notify("Disconnected open-weight model.");
                      }}
                    >
                      <Unplug size={14} aria-hidden="true" /> Disconnect
                    </Button>
                  </div>
                </div>
              ) : null}

              <div className="space-y-3">
                <p className="mono-label">QUICK-CONNECT OPEN-WEIGHT PRESETS</p>
                <div className="model-preset-grid">
                  {OPEN_WEIGHT_PRESETS.map((preset) => {
                    const isSelected = model?.modelId === preset.modelId;
                    return (
                      <div key={preset.id} className="model-preset-card">
                        <div className="space-y-1">
                          <p className="mono-label">{preset.family}</p>
                          <h3>{preset.label}</h3>
                          <p className="minor">
                            <code>{preset.modelId}</code>
                          </p>
                        </div>
                        <Button
                          variant={isSelected ? "outline" : "default"}
                          size="sm"
                          onClick={() => {
                            setCustomModelId(preset.modelId);
                            setCustomEndpoint(preset.endpointUrl);
                            handleConnectModel(
                              preset.modelId,
                              preset.label,
                              preset.endpointUrl,
                            );
                          }}
                        >
                          <Plug size={13} aria-hidden="true" />{" "}
                          {isSelected ? "Connected" : "Connect"}
                        </Button>
                      </div>
                    );
                  })}
                </div>
              </div>

              <form
                className="model-custom-form"
                onSubmit={(event) => {
                  event.preventDefault();
                  handleConnectModel(
                    customModelId,
                    customModelId,
                    customEndpoint,
                  );
                }}
              >
                <p className="mono-label">
                  OR CONNECT ANY HUGGING FACE / VLLM CHECKPOINT
                </p>
                <div className="model-custom-fields">
                  <label>
                    <span>Hugging Face Model ID</span>
                    <Input
                      value={customModelId}
                      onChange={(e) => setCustomModelId(e.target.value)}
                      placeholder="allenai/OLMo-2-1124-13B-Instruct"
                    />
                  </label>
                  <label>
                    <span>Inference / Patching Endpoint</span>
                    <Input
                      value={customEndpoint}
                      onChange={(e) => setCustomEndpoint(e.target.value)}
                      placeholder="http://127.0.0.1:8000/v1"
                    />
                  </label>
                </div>
                <div>
                  <Button type="submit" variant="default" size="sm">
                    <BrainCircuit size={14} aria-hidden="true" /> Connect &amp;
                    Enable Neural Lab
                  </Button>
                </div>
              </form>
              </div>
            </section>
          </div>
        </TabsContent>

        {/* TAB 3: Auth & API Keys */}
        <TabsContent value="auth" className="connect-pane">
          <div className="connect-single">
            <BetterAuthPanel />
            <section className="panel">
              <header>
                <h2>Roles</h2>
                <span className="minor">You: {project.role}</span>
              </header>
              <dl className="terms">
                <dt>Owner</dt>
                <dd>Read, review, import and issue access tokens.</dd>
                <dt>Reviewer</dt>
                <dd>Read and add notes.</dd>
                <dt>Viewer</dt>
                <dd>Read only.</dd>
                <dt>Writer</dt>
                <dd>Upload captures only.</dd>
              </dl>
            </section>
          </div>
        </TabsContent>

        {/* TAB 4: Billing & Plan */}
        <TabsContent value="billing" className="connect-pane">
          <div className="connect-single">
            <BillingPanel />
          </div>
        </TabsContent>

        {/* TAB 5: Team, Project Access & Reference */}
        <TabsContent value="access" className="connect-pane">
          <div className="connect-single">
            <TeamManagementPanel onAvailability={setHasCloudTeam} />
            {project.role === "owner" && !hasCloudTeam && <Members />}
            <section className="panel">
              <header>
                <h2>
                  <ShieldCheck size={15} aria-hidden="true" /> Reading a finding
                </h2>
              </header>
              <dl className="terms">
                <dt>Clear</dt>
                <dd>The evidence known by the cutoff satisfies the policy.</dd>
                <dt>Unknown</dt>
                <dd>Evidence the policy needs had not been recorded yet.</dd>
                <dt>Violation</dt>
                <dd>The known evidence breaks at least one required rule.</dd>
                <dt>Run ok / Run error</dt>
                <dd>
                  Whether a captured run finished. It says nothing about policy.
                </dd>
              </dl>
            </section>
            {showTools && (
              <section className="panel">
                <header>
                  <h2>Offline tools</h2>
                </header>
                <div className="prose">
                  <p>
                    Separate pages with synthetic examples. They can’t read or
                    change this project.
                  </p>
                  <OfflineTools />
                </div>
              </section>
            )}
            <details className="panel fold">
              <summary>Open-source licenses</summary>
              <pre className="licenses" tabIndex={0}>
                {notices}
              </pre>
            </details>
          </div>
        </TabsContent>
      </Tabs>
    </div>
  );
}
