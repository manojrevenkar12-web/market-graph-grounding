import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import { useState } from "react";
import { CLASSES, DESIGN_LABEL, type Examples } from "../../shared/data";
import { EmptyState, Flag } from "../../shared/ui";
import "./inspector.css";

const ORDER = ["llm_only", "doc_rag", "graph_raw", "graph_verified", "full"];

function truthLabel(t: string) {
  if (t === "none") return "No single driver (news outside the sources, or noise)";
  const kind = t.split(":")[0] ?? t;
  const labels: Record<string, string> = { own: "Its own results", cust: "A customer's results", supp: "A supplier's results", comp: "A rival's results", theme: "A theme shock" };
  return labels[kind] ?? t;
}

export function Inspector({ data }: { data: Examples }) {
  const [i, setI] = useState(0);
  const reduce = useReducedMotion();
  if (data.examples.length === 0) return <EmptyState title="No example moves">Run <code>mgg dev</code>, then <code>mgg export</code>.</EmptyState>;
  const ex = data.examples[Math.min(i, data.examples.length - 1)]!;
  return (
    <section aria-labelledby="in-title">
      <h1 id="in-title" className="page-title">One move, every design</h1>
      <p className="lede">The text an investor would read, as each design wrote it, with the error classes it carries.</p>
      <div className="inspector">
        <nav className="moves" aria-label="Example moves">
          {data.examples.map((e, k) => (
            <button key={`${e.company}-${e.day}`} className={k === i ? "move move-on" : "move"} aria-current={k === i} onClick={() => setI(k)}>
              <span className="move-id">{data.names?.[e.company]?.match(/\(([^)]+)\)/)?.[1] ?? e.company} · day {e.day}</span>
              <span className="move-truth">{truthLabel(e.truth)}</span>
            </button>
          ))}
        </nav>
        <div className="answers">
          <p className="truth"><span>Truth</span> {data.names?.[ex.company] ?? ex.company}: {truthLabel(ex.truth)}</p>
          <AnimatePresence mode="wait">
            <motion.div key={`${ex.company}-${ex.day}`} initial={reduce ? false : { opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }}
              exit={reduce ? undefined : { opacity: 0 }} transition={{ duration: 0.22, ease: [0.2, 0, 0, 1] }}>
              {ORDER.filter((d) => ex.designs[d]).map((d) => {
                const a = ex.designs[d]!;
                return (
                  <article key={d} className={a.clean ? "answer answer-clean" : "answer"}>
                    <header>
                      <h2>{DESIGN_LABEL[d]}</h2>
                      <div className="flags">
                        {a.clean ? <span className="clean-badge">clean</span> : CLASSES.map((c) => <Flag key={c.key} on={a[c.key]}>{c.label}</Flag>)}
                      </div>
                    </header>
                    {a.text.map((t, k) => <p key={k} className="note">{t}</p>)}
                  </article>
                );
              })}
            </motion.div>
          </AnimatePresence>
        </div>
      </div>
    </section>
  );
}
