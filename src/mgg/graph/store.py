"""
The knowledge graph: relationship edges with provenance and time.

Every edge keeps the sentences that asserted it and the sentences that ended it, with their dates, so the graph can
answer "who were this company's customers on day d" and every answer cites its sources. An edge enters the graph only
through the verifier, the scorer and, for the uncertain band, the review queue. `build_raw` is the unverified
alternative the study compares against: every extracted candidate is taken at face value.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from mgg.graph.verify import AliasTable, Checked, Lexicon, verify_doc
from mgg.lib.rng import u
from mgg.llm.sim import Cand
from mgg.world.docs import Doc
from mgg.world.universe import Universe

FEATURES = ["bias", "conf", "support", "strong_cue", "direction_known", "ambiguous", "only_unsure", "repaired"]


@dataclass
class GEdge:
    rel: str
    src: str
    dst: str
    checks: list[Checked] = field(default_factory=list)
    share: float | None = None
    score: float = 0.0
    status: str = "pending"            # accepted | rejected | review_accepted | review_rejected
    asserts: list[tuple[int, str]] = field(default_factory=list)
    ends: list[tuple[int, str]] = field(default_factory=list)

    @property
    def key(self) -> tuple[str, str, str]:
        return (self.rel, self.src, self.dst)

    @property
    def accepted(self) -> bool:
        return self.status in ("accepted", "review_accepted")

    def features(self) -> list[float]:
        ok = [c for c in self.checks if c.verdict != "reject"]
        docs = {c.cand.doc for c in ok}
        return [1.0, max(c.cand.conf for c in ok), min(len(docs), 4) / 4, float(any(c.strong_cue for c in ok)),
                float(any(c.direction_known for c in ok)), float(all(c.ambiguous for c in ok)),
                float(all(c.verdict == "unsure" for c in ok)), float(np.mean([c.repaired for c in ok]))]

    def live(self, day: int) -> bool:
        if not self.accepted:
            return False
        ev = [(d, 1) for d, _ in self.asserts if d <= day] + [(d, 0) for d, _ in self.ends if d <= day]
        if not ev:
            return False
        return max(ev)[1] == 1


@dataclass
class Graph:
    edges: dict[tuple, GEdge]
    review_items: int = 0
    review_errors: int = 0

    def supply_live(self, day: int) -> list[GEdge]:
        return [e for e in self.edges.values() if e.rel == "supplies" and e.live(day)]

    def competitors(self, cid: str, day: int) -> list[str]:
        out = []
        for e in self.edges.values():
            if e.rel == "competes" and e.live(day) and cid in (e.src, e.dst):
                out.append(e.dst if e.src == cid else e.src)
        return sorted(set(out))

    def themes(self, cid: str, day: int) -> dict[str, float]:
        return {e.dst: (e.share or 1.0) for e in self.edges.values() if e.rel == "theme" and e.src == cid and e.live(day)}

    def has(self, rel: str, src: str, dst: str, day: int) -> bool:
        e = self.edges.get((rel, src, dst))
        if rel == "competes" and e is None:
            e = self.edges.get((rel, dst, src))
        return bool(e and e.live(day))


class Scorer:
    """Logistic regression over edge evidence; trained once on expert-labelled dev edges, then frozen."""

    def __init__(self, w: list[float] | None = None):
        self.w = np.array(w if w is not None else [0.0] * len(FEATURES))

    def p(self, e: GEdge) -> float:
        return float(1 / (1 + np.exp(-np.dot(self.w, e.features()))))

    def fit(self, edges: list[GEdge], labels: list[int], l2: float = 0.5, steps: int = 3000) -> Scorer:
        X = np.array([e.features() for e in edges])
        y = np.array(labels, dtype=float)
        w = np.zeros(X.shape[1])
        for _ in range(steps):
            p = 1 / (1 + np.exp(-X @ w))
            g = X.T @ (p - y) / len(y) + l2 * np.r_[0, w[1:]] / len(y)
            w -= 0.5 * g
        self.w = np.round(w, 6)
        return self


def truth_edge(uni: Universe, e: GEdge) -> bool:
    """Is the edge true at the time its sources asserted it (used for labels and for the reviewer, never by the platform)."""
    if e.rel == "theme":
        return uni.companies[e.src].theme_exp.get(e.dst, 0) * (e.share or 1) > 0
    if e.rel == "competes":
        return e.dst in uni.companies[e.src].competitors
    day = max([d for d, _ in e.asserts] or [d for d, _ in e.ends] or [0])
    return any(t.src == e.src and t.dst == e.dst and t.start <= day for t in uni.edges)


def collect(checked: list[Checked], edges: dict[tuple, GEdge]) -> None:
    for ch in checked:
        if ch.verdict == "reject":
            continue
        key = (ch.cand.rel, ch.src, ch.dst)
        e = edges.setdefault(key, GEdge(*key))
        e.checks.append(ch)
        if ch.cand.rel == "theme":
            e.share = ch.cand.share
        elif ch.cand.share:
            e.share = ch.cand.share
        if ch.status == "ended" and ch.verdict == "accept":
            e.ends.append((ch.cand.day, ch.cand.sent))
        elif ch.status == "current":
            e.asserts.append((ch.cand.day, ch.cand.sent))


def verify_all(uni: Universe, docs: list[Doc], cands: dict[str, list[Cand]], lex: Lexicon, namesake_rule: bool = True) -> dict[tuple, GEdge]:
    aliases = AliasTable(uni, lex.aliases)
    edges: dict[tuple, GEdge] = {}
    for d in sorted(docs, key=lambda d: (d.day, d.id)):
        collect(verify_doc(uni, d, cands.get(d.id, []), lex, aliases, namesake_rule), edges)
    return edges


def decide(uni: Universe, edges: dict[tuple, GEdge], scorer: Scorer, policy: dict, review: bool = True,
           memo: dict | None = None, budget: int | None = None) -> Graph:
    """Score every edge; accept, reject, or send the uncertain band to a reviewer within the budget.

    `memo` keeps reviewer decisions across daily rebuilds, so an edge is reviewed once; `budget` is the number of new
    reviews this build may use."""
    memo = {} if memo is None else memo
    g = Graph(edges)
    band: list[GEdge] = []
    for e in edges.values():
        if not e.asserts:
            e.status = "rejected"            # nothing asserts it (only an end, or nothing at all)
            continue
        if e.rel in ("theme", "competes"):
            e.status = "accepted"
            continue
        e.score = scorer.p(e)
        if e.key in memo:
            e.status = memo[e.key]
        elif e.score >= policy["accept_at"]:
            e.status = "accepted"
        elif e.score < policy["reject_below"]:
            e.status = "rejected"
        else:
            band.append(e)
    # unconfirmed ends on accepted edges also go to review: a stale supplier is a wrong connection waiting to happen
    end_items = []
    for e in edges.values():
        if e.accepted:
            for ch in e.checks:
                if ch.status == "ended" and ch.verdict == "unsure":
                    end_items.append((e, ch))
    left = (int(policy["review_budget"]) if budget is None else budget) if review else 0
    queue: list = sorted(band, key=lambda e: (-(e.share or 0.1), e.key)) + end_items
    queue.sort(key=lambda x: -((x[0] if isinstance(x, tuple) else x).share or 0.1))
    for item in queue:
        if isinstance(item, tuple):
            e, ch = item
            k = ("end", e.key, ch.cand.sent)
            if k not in memo:
                if left <= 0:
                    continue
                left -= 1
                g.review_items += 1
                t = any(t.src == e.src and t.dst == e.dst and t.end <= ch.cand.day for t in uni.edges)
                if u(uni.seed, e.key, ch.cand.sent, "review") < policy["reviewer_error"]:
                    t, g.review_errors = not t, g.review_errors + 1
                memo[k] = t
            if memo[k] and (ch.cand.day, ch.cand.sent) not in e.ends:
                e.ends.append((ch.cand.day, ch.cand.sent))
            continue
        e = item
        if left <= 0:
            e.status = "rejected" if policy["unreviewed"] == "reject" else "accepted"
            continue
        left -= 1
        g.review_items += 1
        t = truth_edge(uni, e)
        if u(uni.seed, e.key, "review") < policy["reviewer_error"]:
            t, g.review_errors = not t, g.review_errors + 1
        e.status = memo[e.key] = "review_accepted" if t else "review_rejected"
    return g


def build_raw(docs: list[Doc], cands: dict[str, list[Cand]]) -> Graph:
    """Every candidate at face value: the 'just let the LLM build the graph' design."""
    edges: dict[tuple, GEdge] = {}
    for d in sorted(docs, key=lambda d: (d.day, d.id)):
        for c in cands.get(d.id, []):
            key = (c.rel, c.src, c.dst)
            e = edges.setdefault(key, GEdge(*key))
            e.share = c.share if c.share is not None else e.share
            (e.ends if c.status == "ended" else e.asserts).append((c.day, c.sent))
            e.status = "accepted"
    return Graph(edges)
