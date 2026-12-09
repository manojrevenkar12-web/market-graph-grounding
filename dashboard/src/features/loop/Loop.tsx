import { pct, usd, type Results } from "../../shared/data";
import "./loop.css";

const CHANGE_LABEL: Record<string, string> = {
  writer_fast: "Fast writer model", writer_concise: "Terser writer prompt", extractor_fast: "Fast extractor model",
  no_checker_frontier: "Frontier writer, checker removed",
};
const CLASS_KEYS = ["hallucination", "wrong_connection", "omission", "financial_context"];

export function Loop({ data }: { data: Results }) {
  const s = data.stream;
  const cues = [...s.mined.end_cues.map((c) => ({ c, kind: "end of contract" })), ...s.mined.hypothetical_cues.map((c) => ({ c, kind: "not yet a deal" })),
    ...s.mined.aliases.map((c) => ({ c, kind: "nickname" }))];
  return (
    <section aria-labelledby="lp-title">
      <h1 id="lp-title" className="page-title">What the loop learned, and what the gate let through</h1>
      <p className="lede">
        Days 0–29: analysts opened {s.graph_views.page_views.toLocaleString("en-GB")} company pages and reported {s.graph_views.wrong_links_reported} wrong
        links; reviewers confirmed {s.reviewed_examples.ends} contract ends and rejected {s.reviewed_examples.rejected} uncertain links. Cues mined from those
        sentences ship only through the gate, then are measured on days 30–59.
      </p>
      <h2 className="sub">Mined verifier cues</h2>
      {cues.length ? <ul className="cues">{cues.map(({ c, kind }) => <li key={c}><code>{c}</code><span>{kind}</span></li>)}</ul>
        : <p className="none">Nothing met the mining bar in this run.</p>}
      <div className="before-after">
        <div><span>Live links correct, day 59</span><b>{pct(s.graph_end_of_b.v1.precision)} → {pct(s.graph_end_of_b.shipped.precision)}</b></div>
        <div><span>Preview wrong connections, days 30–59</span><b>{pct(s.phase_b.before.previews.wrong_connection)} → {pct(s.phase_b.after.previews.wrong_connection)}</b></div>
        <div><span>Stale links, day 59</span><b>{s.graph_end_of_b.v1.stale} → {s.graph_end_of_b.shipped.stale}</b></div>
      </div>
      <h2 className="sub">Proposed changes through the regression gate</h2>
      <table className="gate">
        <thead><tr><th>Change</th><th>Decision</th><th>Worst rise (upper 95%)</th><th>Writer cost / 1k</th></tr></thead>
        <tbody>
          {Object.entries(s.changes).map(([k, c]) => {
            const worst = CLASS_KEYS.reduce((a, b) => (c.gate[b]!.hi > c.gate[a]!.hi ? b : a));
            return (
              <tr key={k}>
                <td>{CHANGE_LABEL[k] ?? k}</td>
                <td><span className={c.ship ? "ship" : "block"}>{c.ship ? "ship" : "block"}</span></td>
                <td className="mono">{worst.replace("_", " ")} {(c.gate[worst]!.hi * 100).toFixed(1)} pts</td>
                <td className="mono">{usd(c.base_cost_per_1k)} → {usd(c.cost_per_1k)}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </section>
  );
}
