"""
Earnings impact previews: "X reports today; these companies are most exposed".

For each earnings event the graph lists X's suppliers ranked by the share of their revenue that X represents, then
X's competitors. This product shows the knowledge graph almost directly, so graph mistakes reach the reader unless the
graph itself is right: a stale or reversed edge is a wrong connection, a missed supplier is an omission, a wrong share
is a financial-context error, and a company the model adds from memory is a hallucination.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from mgg.explain.check import CheckStats
from mgg.explain.text import name
from mgg.explain.write import Usage
from mgg.graph.store import Graph
from mgg.lib.rng import rng, u
from mgg.llm.sim import Sent, _namesake
from mgg.world.market import Earnings
from mgg.world.universe import Universe

MATERIAL = 0.10
_SHARE = re.compile(r"about (\d+)% of its revenue")


@dataclass
class Item:
    kind: str            # supp | comp
    company: str
    share: float | None = None


@dataclass
class PreviewPack:
    event: str
    company: str
    day: int
    items: list[Item] = field(default_factory=list)


def build(g: Graph, e: Earnings, k_supp: int = 8, k_comp: int = 2) -> PreviewPack:
    """Every supplier whose stated share of revenue from X is material (or unstated), largest first, then rivals."""
    sup = [x for x in g.supply_live(e.day) if x.dst == e.company and (x.share is None or x.share >= MATERIAL)]
    sup.sort(key=lambda x: (x.share is None, -(x.share or 0.0), x.src))
    items = [Item("supp", x.src, x.share) for x in sup[:k_supp]]
    items += [Item("comp", c) for c in g.competitors(e.company, e.day)[:k_comp]]
    return PreviewPack(e.id, e.company, e.day, items)


def _claims(p: PreviewPack, it: Item, guess: float | None = None) -> list[dict]:
    """A share is printed only when a source stated it; `guess` is what a model without sources makes up."""
    if it.kind == "supp":
        out = [{"type": "relation", "rel": "supplies", "src": it.company, "dst": p.company}]
        share = it.share if it.share is not None else guess
        if share is not None:
            out.append({"type": "number", "metric": "share", "value": round(share * 100)})
        return out
    return [{"type": "relation", "rel": "competes", "src": it.company, "dst": p.company}]


def render(uni: Universe, claims: list[dict]) -> str:
    rel = next(c for c in claims if c["type"] == "relation")
    sh = next((c for c in claims if c["type"] == "number"), None)
    if rel["rel"] == "competes":
        return f"{name(uni, rel['src'])} competes with {name(uni, rel['dst'])}."
    if sh is None:
        return f"{name(uni, rel['src'])} sells to {name(uni, rel['dst'])} (share of revenue not disclosed)."
    return f"{name(uni, rel['src'])} sells about {sh['value']}% of its revenue to {name(uni, rel['dst'])}."


def _draft(uni: Universe, p: PreviewPack, it: Item, key: tuple, rates: dict, scale: float, invent: bool = False) -> Sent:
    S = uni.seed
    guess = (0.05 + 0.25 * u(S, *key, "guess")) if invent else None
    claims = [dict(c) for c in _claims(p, it, guess)]
    rel = claims[0]
    if u(S, *key, "wc") < rates["wrong_connection"] * scale:
        ns = _namesake(uni, rel["src"])
        if ns and rng(S, *key, "how").random() < 0.4:
            rel["src"] = ns
        elif rel["rel"] == "supplies":
            rel["src"], rel["dst"] = rel["dst"], rel["src"]
        else:
            rel["rel"] = "supplies"
    text_claims = claims
    sh = next((c for c in claims if c["type"] == "number"), None)
    if sh and u(S, *key, "fin") < rates["financial_context"] * scale:
        bad = [dict(c) for c in claims]
        b = next(c for c in bad if c["type"] == "number")
        b["value"] = max(1, b["value"] + rng(S, *key, "d").choice([-1, 1]) * (6 + int(8 * u(S, *key, "m"))))
        if u(S, *key, "textonly") < rates["text_only_share"]:
            text_claims = bad
        else:
            claims = text_claims = bad
    return Sent(render(uni, text_claims), claims)


def write(uni: Universe, p: PreviewPack, rates: dict, scale: float, key: tuple, model: dict, usage: Usage,
          memory: set, invent_shares: bool = False) -> list[Sent]:
    out = []
    for i, it in enumerate(p.items):
        if u(uni.seed, *key, i, "omit") < rates["omission"] * scale:
            continue
        out.append(_draft(uni, p, it, key + (i,), rates, scale, invent_shares))
    if u(uni.seed, *key, "hall") < rates["hallucination"] * scale:
        listed = {it.company for it in p.items}
        pool = sorted({a for a, b in memory if b == p.company and a not in listed})
        if pool:
            x = rng(uni.seed, *key, "inv").choice(pool)
            c = [{"type": "relation", "rel": "supplies", "src": x, "dst": p.company}]
            if invent_shares:
                c.append({"type": "number", "metric": "share", "value": 5 + int(25 * u(uni.seed, *key, "invs"))})
            out.append(Sent(render(uni, c), c))
    usage.add(model, 700 + 80 * len(p.items), 45 * max(1, len(out)))
    return out


def problems(uni: Universe, g: Graph, p: PreviewPack, s: Sent) -> list[str]:
    listed = {it.company: it for it in p.items}
    rel = next(c for c in s.claims if c["type"] == "relation")
    other = rel["src"] if rel["dst"] == p.company else rel["dst"]
    out = []
    if other not in listed:
        return ["not in evidence"]
    if not g.has(rel["rel"], rel["src"], rel["dst"], p.day):
        out.append("relation not in graph")
    m = _SHARE.search(s.text)
    if m:
        ge = g.edges.get(("supplies", rel["src"], rel["dst"]))
        if ge is None or ge.share is None or abs(int(m.group(1)) - round(ge.share * 100)) > 1:
            out.append("number")          # a share no source stated, or one that differs from the source
    return out


def check(uni: Universe, g: Graph, p: PreviewPack, sents: list[Sent], rates: dict, scale: float, key: tuple,
          model: dict, usage: Usage, stats: CheckStats) -> list[Sent]:
    out = []
    for i, s in enumerate(sents):
        bad = problems(uni, g, p, s)
        if not bad:
            out.append(s)
            continue
        for b in bad:
            stats.failed[b] = stats.failed.get(b, 0) + 1
        if bad == ["not in evidence"]:
            stats.dropped += 1
            continue
        rel = next(c for c in s.claims if c["type"] == "relation")
        cand = [it for it in p.items if it.company in (rel["src"], rel["dst"])]
        it = cand[0] if cand else None
        if it is None:
            stats.dropped += 1
            continue
        stats.redrafted += 1
        s2 = _draft(uni, p, it, key + ("redraft", i), rates, scale)
        usage.add(model, 300, 45)
        if problems(uni, g, p, s2):
            stats.dropped += 1
        else:
            out.append(s2)
    said = {c["src"] for s in out for c in s.claims if c["type"] == "relation"} | {c["dst"] for s in out for c in s.claims if c["type"] == "relation"}
    for it in p.items:
        if it.company not in said and (it.kind == "supp" and (it.share or 0.10) >= MATERIAL):
            c = _claims(p, it)
            out.append(Sent(render(uni, c), c))
            stats.repaired_omission += 1
    return out


def score(uni: Universe, p_company: str, day: int, sents: list[Sent]) -> dict:
    flags = {"hallucination": False, "wrong_connection": False, "omission": False, "financial_context": False}
    named = set()
    comps = set(uni.companies[p_company].competitors)
    for s in sents:
        rel = next(c for c in s.claims if c["type"] == "relation")
        other = rel["src"] if rel["dst"] == p_company else rel["dst"]
        named.add(other)
        ever = any({e.src, e.dst} == {other, p_company} for e in uni.edges) or other in comps
        if not ever:
            flags["hallucination"] = True
            continue
        if rel["rel"] == "supplies":
            ok = any(e.src == rel["src"] and e.dst == rel["dst"] and e.live(day) for e in uni.edges)
        else:
            ok = rel["dst"] in uni.companies[rel["src"]].competitors
        if not ok:
            flags["wrong_connection"] = True
        m = _SHARE.search(s.text)
        if m and ok and rel["rel"] == "supplies":
            true = next(e for e in uni.edges if e.src == rel["src"] and e.dst == rel["dst"] and e.live(day))
            if abs(int(m.group(1)) - round(true.share * 100)) > 1:
                flags["financial_context"] = True
    material = {e.src for e in uni.edges if e.dst == p_company and e.live(day) and e.share >= MATERIAL}
    if material - named:
        flags["omission"] = True
    return {**flags, "clean": not any(flags.values()), "material": len(material), "listed": len(named)}
