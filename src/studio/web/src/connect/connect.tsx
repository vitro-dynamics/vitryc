import { Members } from "./members";
import { BetterAuthPanel } from "./auth_panel";
import { BillingPanel } from "./billing_panel";
import notices from "../../THIRD_PARTY.txt";
import { href } from "../workspace/hooks";
import { showTools, OfflineTools } from "./tools";
import { Copy, Pin } from "../shared/ui";
import { useWorkspace } from "../workspace/context";

export function ConnectView() {
  const { project, can } = useWorkspace();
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
  return (
    <>
      <div className="head">
        <div>
          <p className="label">Integration</p>
          <h1>Connect an app</h1>
        </div>
      </div>
      <div className="columns">
        <div>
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
                      Under <b>Project access</b> on this page, select{" "}
                      <b>Manage</b> and issue a token with the <b>writer</b>{" "}
                      role. Don’t put your owner token in an app.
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
                  token as <code>VITRYC_TOKEN</code> where your app runs, and
                  keep it out of source control.
                </p>
              </li>
              <li>
                <h3>Wrap one run</h3>
                <p>
                  Nothing is sent until you call <code>submit</code>. The
                  address and project below are already filled in.
                </p>
                <div className="snippet">
                  <div className="between">
                    <span className="mono">Python</span>
                    <Copy value={snippet} label="Python example" />
                  </div>
                  <pre tabIndex={0}>
                    <code>{snippet}</code>
                  </pre>
                </div>
              </li>
              <li>
                <h3>Check that it arrived</h3>
                <p>
                  {can.read ? (
                    <>
                      The run appears in{" "}
                      <a href={href(project.id, "cases")}>Cases</a> within a few
                      seconds. Use a new run name for each run.
                    </>
                  ) : (
                    "A successful submit returns the case ID and pin. A reader can open the case in Studio."
                  )}
                </p>
              </li>
            </ol>
            <dl className="inset">
              <dt>Project ID</dt>
              <dd>
                <Pin value={project.id} label="project ID" />
              </dd>
            </dl>
          </section>
          <section className="panel">
            <header><h2>Other integrations</h2></header>
            <p className="minor">
              Edit vitryc.json in your download, then run make config to check
              your settings. Keep tokens separate.
            </p>
            {([
              ["GraphQL over HTTP", "POST JSON to this project with a bearer token. See docs/graphql.md for queries, uploads and access rules.", graphql],
              ["MCP", "Read-only tools over stdio inside the Vitryc Python container. Point your MCP client at this command.", "docker compose run --rm --no-deps -T python vitryc mcp --config vitryc.json"],
              ["LangChain & LangGraph", "Run the containerized LangGraph example and import the resulting file as a captured run.", 'make py CMD="-m examples.integrations.langchain_graph --config vitryc.json" > capture.json'],
              ["Self-hosted CI example", "In the private Studio stack, add a fictional push and PR pair. Open DevTools and refresh to investigate it. No GitHub login required.", "make pilot-example"],
              ["GitHub Actions", "Check a workflow-run export inside Docker against the independently selected attempt in your settings.", 'make py CMD="-m vitryc.commands.cli check-actions examples/evidence/actions-run.json --config vitryc.json"'],
              ["Generic JSON", "Map records to evidence inside Docker. Import the resulting file as a policy playback.", 'make py CMD="-m vitryc.commands.cli check-json examples/evidence/events.json --config vitryc.json --studio" > playback.json'],
            ] as const).map(([name, help, command]) => (
              <details key={name} className="fold">
                <summary>{name}</summary>
                <p>{help}</p>
                <div className="snippet">
                  <div className="between">
                    <span className="mono">{name}</span>
                    <Copy value={command} label={name} />
                  </div>
                  <pre tabIndex={0}><code>{command}</code></pre>
                </div>
              </details>
            ))}
          </section>
          <details className="panel fold">
            <summary>Open-source licenses</summary>
            <pre className="licenses" tabIndex={0}>
              {notices}
            </pre>
          </details>
        </div>
        <div>
          <BetterAuthPanel />
          <BillingPanel />
          {project.role === "owner" && <Members />}
          <section className="panel">
            <header>
              <h2>Reading a finding</h2>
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
        </div>
      </div>
    </>
  );
}
