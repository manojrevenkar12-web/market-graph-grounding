import { pct, ROUTE_LABEL, usd, type Results } from "../../shared/data";
import "./models.css";

const METHOD_LABEL: Record<string, string> = { single: "Single pass", sc3: "Self-consistency ×3", reflect: "Single pass + reflection" };

export function Models({ data }: { data: Results }) {
  const routes = Object.entries(data.routing).sort((a, b) => b[1].explanations.clean_share - a[1].explanations.clean_share);
  return (
    <section aria-labelledby="md-title">
      <h1 id="md-title" className="page-title">Which model where</h1>
      <p className="lede">Behind the claim checker the writer's tier barely changes quality, so the cheap tier writes. Prices are assumed tiers, not quotes.</p>
      <table className="routes">
        <thead><tr><th>Route</th><th>Explanations clean</th><th>Previews clean</th><th>Writer cost / 1k</th><th>Graph build</th><th>p95</th></tr></thead>
        <tbody>
          {routes.map(([k, r]) => (
            <tr key={k} className={r.checker ? undefined : "unchecked"}>
              <td>{ROUTE_LABEL[k] ?? k}</td>
              <td className="mono">{pct(r.explanations.clean_share)}</td>
              <td className="mono">{pct(r.previews.clean_share)}</td>
              <td className="mono">{usd(r.cost_per_1k)}</td>
              <td className="mono">{usd(r.graph_build_usd)}</td>
              <td className="mono">{r.explanations.latency_p95_s.toFixed(1)} s</td>
            </tr>
          ))}
        </tbody>
      </table>
      <h2 className="sub">Extraction methods, before and after verification</h2>
      <table className="routes">
        <thead><tr><th>Method</th><th>Calls</th><th>Cost</th><th>Raw precision</th><th>Verified precision</th><th>Verified recall</th></tr></thead>
        <tbody>
          {Object.entries(data.extraction_methods).map(([k, m]) => (
            <tr key={k}>
              <td>{METHOD_LABEL[k] ?? k}</td>
              <td className="mono">{m.calls.toLocaleString("en-GB")}</td>
              <td className="mono">{usd(m.cost_usd)}</td>
              <td className="mono">{pct(m.raw.precision)}</td>
              <td className="mono">{pct(m.verified.precision)}</td>
              <td className="mono">{pct(m.verified.recall)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}
