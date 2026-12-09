"""Exports: the graph snapshot graphd serves, the cross-language parity fixture, and the dashboard's data."""
from __future__ import annotations

import json
from pathlib import Path

from mgg.explain import preview as pv
from mgg.explain.check import CheckStats, check
from mgg.explain.drivers import build_pack
from mgg.explain.write import Usage, write
from mgg.graph.store import Graph, Scorer
from mgg.study.common import ROOT, Builder, extract_docs, make_world


def _fitted():
    dev = json.loads((ROOT / "results" / "dev.json").read_text())
    return Scorer(dev["fitted"]["scorer"]), dev["fitted"]["sensitivities"], dev


def snapshot(w, g: Graph, day: int) -> dict:
    sents = {s.id: (d.day, d.kind, s.text) for d in w.docs for s in d.sentences}
    comps = {cid: {"ticker": c.ticker, "name": c.name, "sector": c.sector} for cid, c in w.uni.companies.items()}
    edges = []
    for e in sorted(g.edges.values(), key=lambda e: e.key):
        if not e.live(day):
            continue
        edges.append({"rel": e.rel, "src": e.src, "dst": e.dst, "share": e.share, "score": round(e.score, 3), "status": e.status,
                      "sources": [{"day": sents[sid][0], "doc": sents[sid][1], "text": sents[sid][2]} for _, sid in e.asserts[-3:] if sid in sents]})
    return {"as_of_day": day, "companies": comps, "edges": edges}


def exposure(g: Graph, w, cid: str, day: int) -> list[dict]:
    class _E:
        pass
    ev = _E()
    ev.day, ev.company, ev.id = day, cid, f"EARN-{cid}"
    p = pv.build(g, ev)
    return [{"kind": it.kind, "company": it.company, "share": it.share} for it in p.items]


def export(root: Path) -> None:
    scorer, _, dev = _fitted()
    w = make_world("dev")
    cands, _ = extract_docs(w, w.docs)
    b = Builder(w, cands, scorer)
    day = w.uni.days - 1
    g = b.at(day)
    snap = snapshot(w, g, day)
    td = root / "graphd" / "testdata"
    td.mkdir(parents=True, exist_ok=True)
    (td / "snapshot.json").write_text(json.dumps(snap, indent=0, sort_keys=True) + "\n")
    exp = {cid: exposure(g, w, cid, day) for cid in sorted(w.uni.companies)}
    (td / "expected_exposure.json").write_text(json.dumps(exp, indent=0, sort_keys=True) + "\n")
    out = root / "dashboard" / "public" / "data"
    out.mkdir(parents=True, exist_ok=True)
    held = root / "results" / "heldout.json"
    res = json.loads(held.read_text()) if held.exists() else dev
    keep = {k: res[k] for k in ("split", "world", "designs", "graph", "ablations", "extraction_methods", "routing", "stream", "scale", "checker")}
    (out / "results.json").write_text(json.dumps(keep, indent=0, sort_keys=True))
    names = {cid: f"{c.name} ({c.ticker})" for cid, c in w.uni.companies.items()}
    (out / "examples.json").write_text(json.dumps({"split": res["split"], "examples": res["examples"],
                                                   "names": _names(res["split"])}, indent=0))
    sample = sorted({e["dst"] for e in snap["edges"] if e["rel"] == "supplies"})[:60]
    (out / "graph.json").write_text(json.dumps({"as_of_day": day, "names": names, "focus": sample,
                                                "edges": [e for e in snap["edges"] if e["rel"] == "supplies"]}, indent=0))


def _names(split: str) -> dict[str, str]:
    w = make_world(split)
    return {cid: f"{c.name} ({c.ticker})" for cid, c in w.uni.companies.items()}


def explain_one(ticker: str, day: int) -> list[str]:
    scorer, sens, _ = _fitted()
    w = make_world("dev")
    cid = next((c for c, x in w.uni.companies.items() if x.ticker == ticker.upper()), None)
    if cid is None:
        return [f"no company with ticker {ticker}"]
    mv = next((m for m in w.market.moves if m.company == cid and m.day == day), None)
    if mv is None:
        days = sorted(m.day for m in w.market.moves if m.company == cid)
        return [f"{ticker} has no large move on day {day}; large moves on days {days}"]
    cands, _ = extract_docs(w, w.docs)
    g = Builder(w, cands, scorer).at(day)
    pack = build_pack(w.uni, w.market, g, w.mi, sens, mv, w.policy["drivers"])
    tier = w.models["tiers"]["balanced"]
    usage, stats = Usage(), CheckStats()
    key = (w.uni.seed, "write", mv.company, mv.day)
    draft = write(w.uni, w.market, pack, w.models["writing"], 1.0, key, tier, usage, w.memory)
    final = check(w.uni, w.market, g, pack, draft, w.models["writing"], 1.0, key, tier, usage, stats)
    lines = ["draft:"] + [f"  {s.text}" for s in draft] + ["shipped:"] + [f"  {s.text}" for s in final]
    if pack.main and pack.main.kind in ("cust", "supp"):
        a, b_ = (mv.company, pack.main.company) if pack.main.kind == "cust" else (pack.main.company, mv.company)
        e = g.edges.get(("supplies", a, b_))
        sents = {s.id: s.text for d in w.docs for s in d.sentences}
        lines.append("evidence for the link:")
        lines += [f"  day {d}: {sents.get(sid, sid)}" for d, sid in (e.asserts if e else [])]
    lines.append(f"checker: {stats.failed or 'no failures'}; truth: {mv.driver}")
    return lines
