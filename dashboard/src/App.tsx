import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import { useState } from "react";
import { GraphView } from "./features/graph/GraphView";
import { Inspector } from "./features/inspector/Inspector";
import { Loop } from "./features/loop/Loop";
import { Models } from "./features/models/Models";
import { Overview } from "./features/overview/Overview";
import { useJson, type Examples, type GraphData, type Results } from "./shared/data";
import { EmptyState, ErrorState, Skeleton } from "./shared/ui";
import "./app.css";

const VIEWS = [
  { id: "overview", label: "Overview" },
  { id: "inspector", label: "One move" },
  { id: "graph", label: "Graph" },
  { id: "loop", label: "Loop & gate" },
  { id: "models", label: "Models" },
] as const;
type View = (typeof VIEWS)[number]["id"];

export function App() {
  const [view, setView] = useState<View>("overview");
  const reduce = useReducedMotion();
  const results = useJson<Results>("./data/results.json", (d) => !d.designs || Object.keys(d.designs).length === 0);
  const examples = useJson<Examples>("./data/examples.json");
  const graph = useJson<GraphData>("./data/graph.json", (d) => d.edges.length === 0);

  const body = () => {
    const need = view === "inspector" ? examples : view === "graph" ? graph : results;
    if (need.state === "loading") return <Skeleton rows={6} label="Loading results" />;
    if (need.state === "error") return <ErrorState message={need.message} onRetry={need.retry} />;
    if (need.state === "empty") return <EmptyState title="No results yet">Run <code>mgg dev</code> and <code>mgg export</code> to fill this view.</EmptyState>;
    if (view === "inspector" && examples.state === "ready") return <Inspector data={examples.data} />;
    if (view === "graph" && graph.state === "ready") return <GraphView data={graph.data} />;
    if (results.state !== "ready") return null;
    if (view === "loop") return <Loop data={results.data} />;
    if (view === "models") return <Models data={results.data} />;
    return <Overview data={results.data} />;
  };

  return (
    <div className="shell">
      <aside className="rail">
        <p className="brand">Grounding desk</p>
        <p className="brand-sub">market-graph-grounding</p>
        <nav aria-label="Views">
          {VIEWS.map((v) => (
            <button key={v.id} className={view === v.id ? "nav nav-on" : "nav"} aria-current={view === v.id ? "page" : undefined} onClick={() => setView(v.id)}>
              {v.label}
            </button>
          ))}
        </nav>
        <p className="rail-note">Simulated market with known truth. Numbers come from <code>results/</code>.</p>
      </aside>
      <main className="main">
        <AnimatePresence mode="wait">
          <motion.div key={view} initial={reduce ? false : { opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }}
            exit={reduce ? undefined : { opacity: 0, transition: { duration: 0.12 } }} transition={{ duration: 0.26, ease: [0.2, 0, 0, 1] }}>
            {body()}
          </motion.div>
        </AnimatePresence>
      </main>
    </div>
  );
}
