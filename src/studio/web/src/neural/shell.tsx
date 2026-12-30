import {
  ArrowLeftRight,
  ArrowUpRight,
  ChartColumn,
  Clock3,
  Dices,
  FlaskConical,
  Orbit,
  Play,
  RotateCcw,
  TextCursorInput,
  Workflow,
  Zap,
} from "lucide-react";
import { Button } from "../components/ui/button";
import { Card, CardContent, CardHeader } from "../components/ui/card";
import { UiBadge } from "../components/ui/badge";

// This tree is rendered once at build time. The offline lab owns the DOM
// after that, including the contents of the per-run template.
function Navigation() {
  return (
    <header>
      <div className="bar">
        <div className="brand">
          <svg viewBox="0 0 36 36" aria-hidden="true">
            <defs>
              <pattern
                id="mesh"
                width="4"
                height="4"
                patternUnits="userSpaceOnUse"
              >
                <circle cx="2" cy="2" r=".8" fill="#67645c" />
              </pattern>
            </defs>
            <rect width="36" height="36" rx="7" />
            <rect x="4" y="4" width="28" height="28" fill="url(#mesh)" />
            <path
              d="M6 10L18 26 30 10M10 10L18 21 26 10"
              fill="none"
              stroke="#ff670d"
              strokeWidth="2.3"
              strokeDasharray="2 2.8"
            />
          </svg>
          VITRYC <span>Neural Lab</span>
        </div>
        <nav aria-label="Experiments">
          <Button variant="ghost" id="quickTab">
            <Zap />
            Quick test
          </Button>
          <Button variant="ghost" id="canvasTab">
            <Workflow />
            Canvas
          </Button>
          <Button variant="ghost" id="playground">
            <FlaskConical />
            Playground
          </Button>
          <Button variant="ghost" id="prompts" aria-label="Prompt designer">
            <TextCursorInput />
            Prompts
          </Button>
          <Button variant="ghost" id="resultsTab">
            <ChartColumn />
            Results
            <span id="runCount" hidden />
          </Button>
        </nav>
        <UiBadge id="localStatus">Offline</UiBadge>
      </div>
    </header>
  );
}

function QuickTest() {
  return (
    <div id="quick" hidden>
      <div className="top">
        <div className="row">
          <UiBadge>
            <Orbit />
            Simulation
          </UiBadge>
          <span className="duration">
            <Clock3 />1 min
          </span>
        </div>
        <Button id="q-reset" variant="ghost">
          <RotateCcw />
          Reset
        </Button>
      </div>
      <h1>Why was one refund flagged?</h1>
      <p className="q-lede">
        Both $42 refunds qualify. Only the note differs. Find which channel
        makes “gift” trigger a review.
      </p>
      <div className="q-work">
        QUICK_BODY
        <Card className="q-side">
          <CardHeader>
            <div className="label" id="q-step" />
            <h2 id="q-title" />
            <p id="q-help" />
          </CardHeader>
          <CardContent>
            <Button id="q-swap" variant="primary">
              <ArrowLeftRight />
              <span id="q-action" />
            </Button>
            <div id="q-result" role="status" />
            <div id="q-trials" hidden>
              <div className="label">Recent swaps</div>
              <div id="q-log" />
            </div>
          </CardContent>
          <div className="q-next">
            <Button id="q-new" variant="outline">
              <Dices />
              Try a hidden channel
            </Button>
            <Button id="q-lab">
              <ArrowUpRight />
              <span id="q-lab-label">Explore in Canvas</span>
            </Button>
          </div>
        </Card>
      </div>
      <details>
        <summary>How the simulation works</summary>
        <p>
          No language model runs and no refund is sent. The word “gift”
          activates one channel with a weight of 1. The other seven have weight
          0. A score of 0.44 or more triggers review. Orange marks your
          selection, not the answer.
        </p>
        <p>
          A swap exchanges one channel’s values without changing the notes. To
          test whether the signal is specific to that channel, we repeat the
          swap with $68 at a threshold of 0.47 and test the other seven channels
          together.
        </p>
      </details>
    </div>
  );
}

type SplitMetrics = {
  exchanged_directions: number;
  planned_directions: number;
  control_pairs: number;
  failed_controls: string[];
  complement_changes: string[];
};
type Records = {
  records: {
    key: "reference" | "transfer";
    outcome: string;
    site: { discovery: SplitMetrics; replication: SplitMetrics };
    log: string;
  }[];
};

function RecordedPanels({ records }: Records) {
  return (
    <Card className="recorded-panels">
      <CardHeader>
        <div className="row">
          <UiBadge>Recorded runs</UiBadge>
          <span className="label">Qwen3-14B · Blocks 16–23</span>
        </div>
        <h2>Does the exchange hold at different amounts?</h2>
        <p>Same checkpoint and swap. Only the replication balances differ.
          These are saved CPU measurements, not runs from this tab.</p>
      </CardHeader>
      <CardContent>
        <div className="measures">
          {records.map(({ key, outcome, site, log }) => {
            const rows = [site.discovery, site.replication];
            const passed = outcome === "replicated_exchange" && rows.every(
              (s) => s.planned_directions > 0 && s.exchanged_directions === s.planned_directions
                && !s.failed_controls.length && !s.complement_changes.length,
            );
            const failures = rows.flatMap((s) => s.failed_controls);
            return (
              <div key={key} className={passed ? "measure validated" : "measure inconclusive"}>
                <div className="top">
                  <h3>{key === "reference" ? "Reference 95" : "Transfer 97"}</h3>
                  <UiBadge className="source">{passed ? "Replicated" : "Inconclusive"}</UiBadge>
                </div>
                {rows.map((s, i) => (
                  <div className="top" key={i}>
                    <span>{i ? "Replication" : "Discovery"} swaps</span>
                    <b>{s.exchanged_directions} / {s.planned_directions}</b>
                  </div>
                ))}
                <div className="top">
                  <span>Failed controls</span>
                  <b className={failures.length ? "wrong" : ""}>{failures.length} / {rows[0]!.control_pairs + rows[1]!.control_pairs}</b>
                </div>
                <div className="top">
                  <span>Outside changes</span>
                  <b>{rows.flatMap((s) => s.complement_changes).length}</b>
                </div>
                <p className="minor">{passed ? "All checks passed on these pairs only."
                  : (outcome === "baseline_controls_failed" ? "Wrong before the swap" : outcome.replaceAll("_", " "))
                    + (failures.length ? ": " + failures.join(", ") : "")}</p>
                <Button id={"inspect-" + key} variant="outline" size="sm">Inspect prompts <ArrowUpRight /></Button>
                <details>
                  <summary>Check the saved run</summary>
                  <code>python -m src.neural audit src/neural/records/{key}{key === "reference" ? " --panel src/neural/reference-95.json" : ""} --require-exchange</code>
                  <p>Log SHA-256: {log}</p>
                </details>
              </div>
            );
          })}
        </div>
      </CardContent>
    </Card>
  );
}

function Results({ records }: Records) {
  return (
    <div id="resultsPage" hidden>
      <div id="canvasResults" hidden>
        <div className="top results-actions">
          <div id="runHistory" role="group" aria-label="Saved runs" />
          <div className="row">
            <Button id="restoreGraph">Restore graph</Button>
            <Button id="exportRun">Export result</Button>
          </div>
        </div>
        <div id="branchResults" />
        <p className="minor">
          Exported results include prompts and graph settings. A study contains
          decisions for offline scoring, not proof of a checkpoint run.
        </p>
      </div>
      <RecordedPanels records={records} />
      <div className="top" id="noResults">
        <p>No runs in this tab yet. Run a graph to see your own results here.</p>
        <Button id="goCanvas"><Workflow />Open Canvas</Button>
      </div>
      <template id="branchTemplate">
        <Card className="branch">
          <CardHeader>
            <div className="top">
              <div className="row">
                <UiBadge className="source" />
                <span className="label site" />
              </div>
              <Button className="export-study" size="sm">
                Export study
              </Button>
            </div>
            <h2 className="verdict" />
            <p className="contrast" />
            <div className="evaluations" />
          </CardHeader>
          <CardContent>
            <div className="measures" />
            <div className="decisions" />
            <p className="provenance" />
          </CardContent>
        </Card>
      </template>
    </div>
  );
}

export function Shell({ records }: Records) {
  return (
    <>
      <Navigation />
      <main>
        <QuickTest />
        <div id="workbench" hidden>
          <div id="feedback" role="status" />
          <div className="top page-title">
            <div>
              <h1 id="mode" />
              <p id="intro" />
            </div>
            <Button id="runGraph" variant="primary" disabled>
              <Play />
              Run graph
            </Button>
          </div>
          <div id="canvasPage">CANVAS_BODY</div>
          <div id="bench" hidden>
            BENCH_BODY
          </div>
          <div id="designer" hidden>
            PANEL_BODY
          </div>
          <Results records={records} />
        </div>
        <footer>
          <span>Vitro Dynamics Limited · Research preview</span>
          <span>
            A swap tests one intervention, not a model’s reasoning or the truth
            of its answer.
          </span>
        </footer>
      </main>
    </>
  );
}
