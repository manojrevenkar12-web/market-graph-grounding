"""
Finding the driver of a move: code ranks candidate causes reachable through the graph; the LLM only writes them up.

Candidates for company C on day d are C's own results, results of C's customers and suppliers (graph edges live on
d), results of competitors, and theme shocks C is exposed to. Each candidate's expected contribution is a fitted
sensitivity times its size (a customer's surprise is scaled by that customer's share of C's revenue). Sensitivities
are fitted once by least squares on dev company-days, then frozen. The top candidate becomes the main driver only if
it explains at least half the abnormal move in the same direction; otherwise the explanation says no single driver.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from mgg.graph.store import Graph
from mgg.world.market import Market
from mgg.world.universe import Universe

TYPES = ["own", "cust", "supp", "comp", "theme"]
DEFAULT_SHARE = 0.10


@dataclass
class Driver:
    kind: str                  # own | cust | supp | comp | theme
    event: str
    company: str               # whose results (or the theme id for theme drivers)
    subject: str               # the company that moved
    x: float                   # size before sensitivity
    share: float | None = None
    est: float = 0.0


@dataclass
class Pack:
    company: str
    day: int
    ret: float
    abnormal: float
    main: Driver | None
    secondary: list[Driver] = field(default_factory=list)
    candidates: int = 0


class MarketIndex:
    def __init__(self, market: Market):
        self.m = market
        self.reporters: dict[int, dict[str, object]] = {}
        for e in market.earnings.values():
            self.reporters.setdefault(e.day, {})[e.company] = e
        self.shocks: dict[int, list] = {}
        for s in market.shocks:
            self.shocks.setdefault(s.day, []).append(s)


def candidates(cid: str, day: int, g: Graph, mi: MarketIndex, sup_by_src: dict, sup_by_dst: dict) -> list[Driver]:
    rep = mi.reporters.get(day, {})
    out: list[Driver] = []
    if cid in rep:
        e = rep[cid]
        out.append(Driver("own", e.id, cid, cid, e.surprise))
    for ge in sup_by_src.get(cid, []):                 # cid supplies ge.dst
        if ge.dst in rep:
            e = rep[ge.dst]
            sh = ge.share or DEFAULT_SHARE
            out.append(Driver("cust", e.id, ge.dst, cid, sh * e.surprise, ge.share))
    for ge in sup_by_dst.get(cid, []):                 # ge.src supplies cid
        if ge.src in rep:
            e = rep[ge.src]
            out.append(Driver("supp", e.id, ge.src, cid, e.surprise))
    for comp in g.competitors(cid, day):
        if comp in rep:
            e = rep[comp]
            out.append(Driver("comp", e.id, comp, cid, e.surprise))
    th = g.themes(cid, day)
    for s in mi.shocks.get(day, []):
        if s.theme in th:
            out.append(Driver("theme", s.id, s.theme, cid, th[s.theme] * s.shock))
    return out


def index_supply(g: Graph, day: int) -> tuple[dict, dict]:
    by_src: dict[str, list] = {}
    by_dst: dict[str, list] = {}
    for e in g.supply_live(day):
        by_src.setdefault(e.src, []).append(e)
        by_dst.setdefault(e.dst, []).append(e)
    return by_src, by_dst


def fit_sensitivities(uni: Universe, market: Market, graph_at) -> dict[str, float]:
    """Least squares of abnormal return on candidate sizes over every dev company-day (no intercept).
    `graph_at(day)` gives the graph as of that day."""
    mi = MarketIndex(market)
    X, y = [], []
    for d in range(uni.days):
        g = graph_at(d)
        by_src, by_dst = index_supply(g, d)
        for cid in uni.companies:
            row = dict.fromkeys(TYPES, 0.0)
            for c in candidates(cid, d, g, mi, by_src, by_dst):
                row[c.kind] += c.x
            X.append([row[t] for t in TYPES])
            y.append(market.abn[(cid, d)])
    X, y = np.array(X), np.array(y)
    coef, *_ = np.linalg.lstsq(X, y, rcond=None)
    return {t: round(float(c), 6) for t, c in zip(TYPES, coef)}


def build_pack(uni: Universe, market: Market, g: Graph, mi: MarketIndex, sens: dict, move, policy: dict,
               idx: tuple[dict, dict] | None = None) -> Pack:
    by_src, by_dst = idx or index_supply(g, move.day)
    cands = candidates(move.company, move.day, g, mi, by_src, by_dst)
    a = move.abnormal
    for c in cands:
        c.est = sens[c.kind] * c.x
    same = sorted([c for c in cands if c.est * a > 0], key=lambda c: -abs(c.est))
    main = same[0] if same and abs(same[0].est) >= policy["main_share"] * abs(a) else None
    rest = [c for c in same if c is not main and abs(c.est) >= policy["secondary_share"] * abs(a)][:2]
    return Pack(move.company, move.day, move.ret, a, main, rest if main else [], len(cands))
