import { motion, useReducedMotion } from "motion/react";
import { useState } from "react";
import { CLASSES, DESIGN_LABEL, pct, type Results } from "../../shared/data";
import { Segmented } from "../../shared/ui";
import "./overview.css";

type Surface = "explanations" | "previews";
const SCALE = 0.6; // bars fill at a 60% error rate

export function Overview({ data }: { data: Results }) {
  const [surface, setSurface] = useState<Surface>("explanations");
  const reduce = useReducedMotion();
  const order = ["llm_only", "doc_rag", "graph_raw", "graph_verified", "full"].filter((d) => data.designs[d]);
  const w = data.world;
  return (
    <section aria-labelledby="ov-title">
      <h1 id="ov-title" className="page-title">Five ways to answer the same questions</h1>
      <p className="lede">
        {w.moves} large stock moves to explain and {w.earnings_events} earnings reports to preview, over {w.companies} companies
        and {w.documents.toLocaleString("en-GB")} documents ({data.split} universe). Same moves, same luck, for every design.
      </p>
      <div className="ov-controls">
        <Segmented<Surface> label="Product surface" value={surface} onChange={setSurface}
          options={[{ value: "explanations", label: "Why did it move" }, { value: "previews", label: "Who is exposed" }]} />
      </div>
      <table className="matrix">
        <thead>
          <tr>
            <th scope="col">Design</th>
            {CLASSES.map((c) => <th key={c.key} scope="col" title={c.help}>{c.label}</th>)}
            <th scope="col" className="col-clean">Clean</th>
          </tr>
        </thead>
        <tbody>
          {order.map((d, i) => {
            const s = data.designs[d]![surface];
            return (
              <tr key={d} className={d === "full" ? "row-ours" : undefined}>
                <th scope="row">{DESIGN_LABEL[d]}</th>
                {CLASSES.map((c) => {
                  const v = s[c.key];
                  return (
                    <td key={c.key}>
                      <span className="cell-num">{pct(v)}</span>
                      <span className="cell-track" aria-hidden>
                        <motion.span className="cell-bar" initial={reduce ? false : { scaleX: 0 }} animate={{ scaleX: Math.min(1, v / SCALE) }}
                          transition={{ duration: 0.5, delay: reduce ? 0 : 0.05 * i, ease: [0.2, 0, 0, 1] }} />
                      </span>
                    </td>
                  );
                })}
                <td className="col-clean"><span className="clean-num">{pct(s.clean_share)}</span></td>
              </tr>
            );
          })}
        </tbody>
      </table>
      <p className="footnote">An output can carry several classes. Hover a column for its definition.</p>
      <dl className="facts">
        <div><dt>Live supply links correct</dt><dd>{pct(data.graph.verified.precision)}<small> vs {pct(data.graph.raw.precision)} LLM-built</small></dd></div>
        <div><dt>Recall of true links</dt><dd>{pct(data.graph.verified.recall)}</dd></div>
        <div><dt>Edges sent to a reviewer</dt><dd>{data.graph.reviews}</dd></div>
        <div><dt>Graph update per day</dt><dd>${data.scale.incremental_usd_per_day!.toFixed(3)}<small> vs ${data.scale.naive_reextract_usd_per_day!.toFixed(2)} re-reading</small></dd></div>
      </dl>
    </section>
  );
}
