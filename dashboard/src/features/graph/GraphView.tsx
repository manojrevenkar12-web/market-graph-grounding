import { useMemo, useState } from "react";
import { pct, type GraphData, type GraphEdge } from "../../shared/data";
import { EmptyState } from "../../shared/ui";
import "./graph.css";

function Link({ e, other, names }: { e: GraphEdge; other: string; names: Record<string, string> }) {
  const [open, setOpen] = useState(false);
  return (
    <li className="link">
      <button className="link-head" aria-expanded={open} onClick={() => setOpen(!open)}>
        <span className="link-name">{names[other] ?? other}</span>
        <span className="link-share">{e.share != null ? pct(e.share, 0) : "share not disclosed"}</span>
        <span className="link-bar" aria-hidden><span style={{ transform: `scaleX(${Math.min(1, (e.share ?? 0) / 0.4)})` }} /></span>
        <span className={`link-status status-${e.status}`}>{e.status.replace("_", " ")}</span>
      </button>
      {open && (
        <ol className="sources">
          {e.sources.map((s, k) => <li key={k}><span className="src-day">day {s.day} · {s.doc}</span> <q>{s.text}</q></li>)}
        </ol>
      )}
    </li>
  );
}

export function GraphView({ data }: { data: GraphData }) {
  const [focus, setFocus] = useState(data.focus[0] ?? "");
  const suppliers = useMemo(() => data.edges.filter((e) => e.dst === focus).sort((a, b) => (b.share ?? 0) - (a.share ?? 0)), [data, focus]);
  const customers = useMemo(() => data.edges.filter((e) => e.src === focus).sort((a, b) => (b.share ?? 0) - (a.share ?? 0)), [data, focus]);
  if (data.focus.length === 0) return <EmptyState title="The graph is empty">Export a snapshot with <code>mgg export</code>.</EmptyState>;
  return (
    <section aria-labelledby="gr-title">
      <h1 id="gr-title" className="page-title">Verified supply links, with their sources</h1>
      <p className="lede">The graph as of day {data.as_of_day}. Open a link to read the sentences it was built from.</p>
      <label className="picker">Company
        <select value={focus} onChange={(ev) => setFocus(ev.target.value)}>
          {data.focus.map((c) => <option key={c} value={c}>{data.names[c] ?? c}</option>)}
        </select>
      </label>
      <div className="sides">
        <div>
          <h2 className="side-title">Suppliers <small>share of their revenue from {data.names[focus]?.split(" (")[0]}</small></h2>
          {suppliers.length ? <ul className="links">{suppliers.map((e) => <Link key={e.src} e={e} other={e.src} names={data.names} />)}</ul>
            : <p className="none">No verified suppliers on this day.</p>}
        </div>
        <div>
          <h2 className="side-title">Customers <small>share of this company's revenue</small></h2>
          {customers.length ? <ul className="links">{customers.map((e) => <Link key={e.dst} e={e} other={e.dst} names={data.names} />)}</ul>
            : <p className="none">No verified customers on this day.</p>}
        </div>
      </div>
    </section>
  );
}
