"""Shared plumbing for the study: worlds, extraction runs, graph builds, design runs and metrics."""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import yaml

from mgg.evals.score import CLASSES, score
from mgg.explain.check import CheckStats, check
from mgg.explain.drivers import MarketIndex, Pack, build_pack, index_supply
from mgg.explain.write import Usage, write
from mgg.graph.store import GEdge, Graph, Scorer, build_raw, collect, decide, truth_edge
from mgg.graph.verify import AliasTable, Lexicon, verify_doc
from mgg.lib.rng import rng, u
from mgg.llm.sim import Cand, extract, memory_graph, reflect
from mgg.world.docs import Doc, build_docs
from mgg.world.market import Market, simulate
from mgg.world.universe import Universe, build

ROOT = Path(__file__).resolve().parents[3]


def load(name: str) -> dict:
    return yaml.safe_load((ROOT / "configs" / f"{name}.yml").read_text())


@dataclass
class World:
    split: str
    uni: Universe
    market: Market
    docs: list[Doc]
    mi: MarketIndex
    models: dict
    policy: dict
    lex: Lexicon
    memory: set = field(default_factory=set)


def make_world(split: str) -> World:
    w = load("world")
    sp = w["splits"][split]
    uni = build(sp["seed"], sp["companies"], w["days"], w["namesake_pairs"], w["street_share"], w["edge_end_share"], w["edge_new_share"])
    market = simulate(uni, w["market"])
    docs = build_docs(uni, market.earnings_day, market.releases)
    models = load("models")
    return World(split, uni, market, docs, MarketIndex(market), models, load("policy"),
                 Lexicon.from_config(load("verifier")), memory_graph(uni, models["memory"]))


# ------------------------------------------------------------------------------------------------ extraction

def _doc_usage(models: dict, tier: str, doc: Doc, n_cands: int, usage: Usage) -> None:
    t = models["tokens"]
    usage.add(models["tiers"][tier], t["extract_in_base"] + t["extract_in_per_sentence"] * len(doc.sentences),
              t["extract_out_base"] + t["extract_out_per_candidate"] * n_cands)


def extract_docs(w: World, docs: list[Doc], tier: str = "balanced", method: str = "single") -> tuple[dict[str, list[Cand]], Usage]:
    rates, scale = w.models["extraction"], w.models["tiers"][tier]["error_scale"]
    usage = Usage()
    out: dict[str, list[Cand]] = {}
    for d in docs:
        if method == "sc3":
            votes: dict[tuple, list[Cand]] = {}
            for k in range(3):
                cs = extract(w.uni, d, rates, scale, sample=k)
                _doc_usage(w.models, tier, d, len(cs), usage)
                for c in cs:
                    votes.setdefault((c.sent, c.rel, c.src, c.dst, c.status), []).append(c)
            cs = []
            for group in votes.values():
                if len(group) >= 2:
                    c = group[0]
                    c.conf = round(float(np.mean([x.conf for x in group])), 3)
                    cs.append(c)
        else:
            cs = extract(w.uni, d, rates, scale)
            _doc_usage(w.models, tier, d, len(cs), usage)
            if method == "reflect":
                cs = reflect(w.uni, cs, rates, scale)
                usage.add(w.models["tiers"][tier], w.models["tokens"]["reflect_in"], w.models["tokens"]["reflect_out"])
        out[d.id] = cs
    return out, usage


# ------------------------------------------------------------------------------------------------ graphs

def label_and_fit(w: World, edges: dict[tuple, GEdge]) -> Scorer:
    """An expert labels a random sample of dev supply edges once; the scorer is fitted on them and frozen."""
    pool = sorted([e for e in edges.values() if e.rel == "supplies" and e.asserts], key=lambda e: e.key)
    r = rng(w.uni.seed, "label")
    sample = r.sample(pool, min(len(pool), w.policy["graph"]["label_sample"]))
    labels = []
    for e in sample:
        t = truth_edge(w.uni, e)
        if u(w.uni.seed, e.key, "label") < w.policy["graph"]["reviewer_error"]:
            t = not t
        labels.append(int(t))
    return Scorer().fit(sample, labels)


class Builder:
    """The graph as of each day: documents up to and including that day, verified once each, decided daily.

    Verification runs once per document (it depends only on the document and the lexicon). Each day the edges are
    re-collected from the checks of documents dated on or before that day and decided again; reviewer decisions are
    remembered, the first build may use the full review budget and each later day a small daily budget."""

    def __init__(self, w: World, cands: dict, scorer: Scorer | None = None, lex: Lexicon | None = None,
                 mode: str = "verified", namesake_rule: bool = True, review: bool = True, temporal: bool = True):
        self.w, self.cands, self.scorer, self.mode = w, cands, scorer, mode
        self.review, self.temporal = review, temporal
        self.memo: dict = {}
        self.docs = sorted(w.docs, key=lambda d: (d.day, d.id))
        self._cache: dict[int, Graph] = {}
        self.reviews = 0
        if mode == "verified":
            aliases = AliasTable(w.uni, (lex or w.lex).aliases)
            self.checks = {d.id: verify_doc(w.uni, d, cands.get(d.id, []), lex or w.lex, aliases, namesake_rule) for d in self.docs}

    def at(self, day: int) -> Graph:
        if day in self._cache:
            return self._cache[day]
        docs = [d for d in self.docs if d.day <= day]
        if self.mode == "raw":
            g = build_raw(docs, self.cands)
        else:
            edges: dict[tuple, GEdge] = {}
            for d in docs:
                collect(self.checks[d.id], edges)
            if not self.temporal:
                for e in edges.values():
                    e.ends = []
            pol = self.w.policy["graph"]
            budget = pol["review_budget"] if not self._cache else pol["review_budget_daily"]
            g = decide(self.w.uni, edges, self.scorer, pol, self.review, self.memo, budget)
            self.reviews += g.review_items
        self._cache = {day: g}           # rebuilt from scratch each day; keep only the latest
        return g

    def final(self) -> Graph:
        return self.at(self.w.uni.days - 1)


def graph_quality(w: World, g: Graph, day: int | None = None) -> dict:
    """Precision and recall of live supply edges against truth on one day (default: last day of the window)."""
    day = w.uni.days - 1 if day is None else day
    pred = {(e.src, e.dst) for e in g.supply_live(day)}
    true = {(e.src, e.dst) for e in w.uni.live_edges(day)}
    ever = {(e.src, e.dst) for e in w.uni.edges}
    tp = len(pred & true)
    stale = len({p for p in pred - true if p in ever})
    return {"precision": round(tp / max(1, len(pred)), 4), "recall": round(tp / max(1, len(true)), 4),
            "edges": len(pred), "true_edges": len(true), "stale": stale, "false": len(pred - true) - stale,
            "review_items": g.review_items}


# ------------------------------------------------------------------------------------------------ explanations

@dataclass
class Run:
    records: list[dict]
    stats: CheckStats
    seconds: float


def explain(w: World, design: str, g: Builder | None, sens: dict, writer: str = "balanced", prompt: str = "default",
            checker: bool | None = None, days: tuple[int, int] | None = None, doc_rag_cands: dict | None = None,
            extractor: str = "balanced") -> Run:
    """Explain every large move with one design. Same moves, same luck for every design."""
    stream = load("stream")
    pr = stream["prompts"][prompt]
    rates = dict(w.models["writing"])
    rates["omission"] *= pr["omission"]
    tier = w.models["tiers"][writer]
    scale = tier["error_scale"]
    use_checker = (design == "full") if checker is None else checker
    if design == "llm_only":
        rates["financial_context"] *= w.models["llm_only"]["financial_context_factor"]
        rates["refuse_abstain"] = w.models["llm_only"]["refuse_abstain"]
    stats = CheckStats()
    recs = []
    t0 = time.perf_counter()
    moves = sorted([m for m in w.market.moves if days is None or days[0] <= m.day < days[1]], key=lambda m: (m.day, m.company))
    idx_cache: dict[int, tuple] = {}
    for mv in moves:
        usage = Usage()
        key = (w.uni.seed, "write", mv.company, mv.day)
        if design == "llm_only":
            gg = memory_as_graph(w)
        elif design == "doc_rag":
            gg = _rag_graph(w, mv, doc_rag_cands, usage, extractor)
        else:
            gg = g.at(mv.day)
        if design in ("llm_only", "doc_rag"):
            idx = index_supply(gg, mv.day)
        else:
            idx = idx_cache.setdefault(mv.day, index_supply(gg, mv.day))
        pack = build_pack(w.uni, w.market, gg, w.mi, sens, mv, w.policy["drivers"], idx)
        sents = write(w.uni, w.market, pack, rates, scale, key, tier, usage, w.memory, pr["out_tokens"])
        if use_checker:
            sents = check(w.uni, w.market, gg, pack, sents, rates, scale, key, tier, usage, stats)
        f = score(w.uni, w.market, mv, sents, w.policy["eval"]["causal_floor"])
        recs.append({**f, "company": mv.company, "day": mv.day, "cost": usage.cost(tier),
                     "latency_s": usage.latency_s, "calls": usage.calls, "pack": _pack_brief(pack),
                     "text": [s.text for s in sents], "truth": mv.driver})
    return Run(recs, stats, round(time.perf_counter() - t0, 3))


def previews(w: World, design: str, g: Builder | None, writer: str = "balanced", checker: bool | None = None,
             days: tuple[int, int] | None = None, doc_rag_cands: dict | None = None) -> Run:
    """An impact preview for every earnings event: which companies are most exposed to it."""
    from mgg.explain import preview as pv
    rates = dict(w.models["writing"])
    tier = w.models["tiers"][writer]
    scale = tier["error_scale"]
    use_checker = (design == "full") if checker is None else checker
    stats = CheckStats()
    recs = []
    t0 = time.perf_counter()
    for e in sorted(w.market.vendor.values(), key=lambda e: (e.day, e.id)):
        if days is not None and not days[0] <= e.day < days[1]:
            continue
        usage = Usage()
        if design == "llm_only":
            gg = memory_as_graph(w)
        elif design == "doc_rag":
            mine = sorted([d for d in w.docs if d.company == e.company and d.day <= e.day and d.kind != "release"], key=lambda d: d.day)[-2:]
            gg = build_raw(mine, {d.id: doc_rag_cands.get(d.id, []) for d in mine})
            tok = w.models["tokens"]
            for d in mine:
                usage.add(tier, tok["extract_in_base"] + tok["extract_in_per_sentence"] * len(d.sentences), tok["extract_out_base"])
        else:
            gg = g.at(e.day)
        p = pv.build(gg, e)
        key = (w.uni.seed, "preview", e.id)
        sents = pv.write(w.uni, p, rates, scale, key, tier, usage, w.memory, invent_shares=design == "llm_only")
        if use_checker:
            sents = pv.check(w.uni, gg, p, sents, rates, scale, key, tier, usage, stats)
        f = pv.score(w.uni, e.company, e.day, sents)
        recs.append({**f, "company": e.company, "day": e.day, "cost": usage.cost(tier), "latency_s": usage.latency_s,
                     "calls": usage.calls, "driver_correct": f["clean"], "text": [s.text for s in sents]})
    return Run(recs, stats, round(time.perf_counter() - t0, 3))


def _pack_brief(p: Pack) -> dict:
    return {"main": p.main.event if p.main else None, "kind": p.main.kind if p.main else None,
            "secondary": [d.event for d in p.secondary], "candidates": p.candidates}


_MEMO: dict = {}


def memory_as_graph(w: World) -> Graph:
    """The model's memory of supply links, as a graph (no competitors or themes it can cite)."""
    k = (w.split, "memory")
    if k not in _MEMO:
        edges = {}
        for a, b in sorted(w.memory):
            e = GEdge("supplies", a, b, status="accepted", asserts=[(-10_000, "memory")])
            edges[e.key] = e
        for cid, c in w.uni.companies.items():          # sector-level theme exposure is general knowledge
            for th in c.theme_exp:
                e = GEdge("theme", cid, th, share=1.0 if c.theme_exp[th] > 0 else -1.0, status="accepted", asserts=[(-10_000, "memory")])
                edges[e.key] = e
        _MEMO[k] = Graph(edges)
    return _MEMO[k]


def _rag_graph(w: World, mv, cands: dict, usage: Usage, tier: str) -> Graph:
    """Retrieve the latest two documents of the mover and of today's reporters; read them without verification."""
    rep = set(w.mi.reporters.get(mv.day, {}))
    wanted = {mv.company} | rep
    by_co: dict[str, list[Doc]] = {}
    for d in w.docs:
        if d.company in wanted and d.day <= mv.day and d.kind != "release":
            by_co.setdefault(d.company, []).append(d)
    docs = [x for v in by_co.values() for x in sorted(v, key=lambda d: d.day)[-2:]]
    docs = [d for d in docs if mv.company == d.company or any(s.truth and mv.company in s.truth for s in d.sentences)
            or d.company in rep][:8]
    sub = {d.id: cands.get(d.id, []) for d in docs}
    tok = w.models["tokens"]
    t = w.models["tiers"][tier]
    for d in docs:
        usage.add(t, tok["extract_in_base"] + tok["extract_in_per_sentence"] * len(d.sentences),
                  tok["extract_out_base"] + tok["extract_out_per_candidate"] * len(sub[d.id]))
    if docs:
        usage.latency_s -= (len(docs) - 1) * (t["latency_s"] + 0.3)     # documents are read in parallel
    return build_raw(docs, sub)


def summarise(run: Run, model: dict | None = None) -> dict:
    r = run.records
    n = max(1, len(r))
    lat = sorted(x["latency_s"] for x in r) or [0.0]
    out = {c: round(sum(x[c] for x in r) / n, 4) for c in CLASSES}
    out.update({
        "n": len(r),
        "clean_share": round(sum(x["clean"] for x in r) / n, 4),
        "driver_accuracy": round(sum(x["driver_correct"] for x in r) / n, 4),
        "cost_per_1k": round(1000 * sum(x["cost"] for x in r) / n, 3),
        "latency_p50_s": round(lat[len(lat) // 2], 2),
        "latency_p95_s": round(lat[min(len(lat) - 1, int(0.95 * len(lat)))], 2),
        "calls_per_explanation": round(sum(x["calls"] for x in r) / n, 2),
    })
    return out


def paired_diff(a: Run, b: Run, metric: str, n_boot: int, seed: int) -> dict:
    """b minus a, per-move paired, with a 95% bootstrap interval."""
    xa = np.array([float(x[metric]) for x in a.records])
    xb = np.array([float(x[metric]) for x in b.records])
    d = xb - xa
    r = np.random.default_rng(seed)
    idx = r.integers(0, len(d), size=(n_boot, len(d)))
    boots = d[idx].mean(axis=1)
    return {"diff": round(float(d.mean()), 4), "lo": round(float(np.quantile(boots, 0.025)), 4),
            "hi": round(float(np.quantile(boots, 0.975)), 4)}
