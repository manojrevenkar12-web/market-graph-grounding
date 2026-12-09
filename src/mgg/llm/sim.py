"""
A simulated LLM with configurable, keyed mistakes, standing in for Gemini/GPT/Claude-class models in the study.

Extraction reads one document and proposes relationship candidates, each citing a sentence. Its mistakes are the
ones seen on real filings: missed relationships, flipped direction, the wrong company for a shared short name,
denials and early talks read as deals, ended contracts read as live, competitors read as customers, and an
occasional relationship cited to a sentence that does not state it.

Writing turns an evidence pack into sentences with structured claims. Its mistakes are the four classes the product
is judged on: hallucinated causes, wrong connections, omitted drivers and financial-context errors (units, basis,
currency, beat/miss, fiscal period). A share of each error appears only in the text, not in the claims JSON.

Draws are keyed by (seed, item, purpose); a stronger model shares the same draws at lower rates, so its mistakes are
mostly a subset of a weaker model's, and a design change never changes the luck. 60% of every error rate is
systematic (the same for every sample of the same input); self-consistency cannot vote it away.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from mgg.lib.rng import rng, u
from mgg.world.docs import Doc
from mgg.world.universe import SUPPLIES_TO, THEMES, Universe

SYS = 0.6


@dataclass
class Cand:
    sent: str
    doc: str
    day: int
    rel: str             # supplies | competes | theme
    src: str             # supplier / company
    dst: str             # customer / competitor / theme id
    status: str          # current | ended
    conf: float
    share: float | None = None
    wrong: bool = False  # simulator bookkeeping, read only by the simulated reflection pass; never by the platform


def _err(seed, key, rate, sample) -> bool:
    return u(seed, *key, "sys") < rate * SYS or u(seed, *key, "rnd", sample) < rate * (1 - SYS)


def _namesake(uni: Universe, cid: str) -> str | None:
    c = uni.companies[cid]
    others = [x for x in uni.by_stem()[c.stem] if x != cid]
    return others[0] if others else None


def extract(uni: Universe, doc: Doc, rates: dict, scale: float, sample: int = 0) -> list[Cand]:
    """One pass of the extraction model over a document."""
    S = uni.seed
    me = doc.company
    out: list[Cand] = []

    def r(name):
        return min(0.95, rates[name] * scale)

    def conf(key, wrong):
        x = u(S, *key, "conf", sample)
        return round(0.30 + 0.50 * x if wrong else 0.58 + 0.40 * x, 3)

    for s in doc.sentences:
        k = (s.id, "x")
        if s.kind in ("pos_cust", "pos_supp", "partner"):
            src, dst = s.truth
            other = dst if src == me else src
            if _err(S, k + ("omit",), r("omit"), sample):
                continue
            if s.mention == "street" and u(S, *k, "street", sample) >= 1 - r("street_miss"):
                continue
            wrong = False
            if s.mention == "stem" and _namesake(uni, other) and _err(S, k + ("ns",), r("namesake"), sample):
                other, wrong = _namesake(uni, other), True
            a, b = (me, other) if src == me else (other, me)
            if s.kind == "partner":
                if u(S, *k, "pdir") < 0.5:
                    a, b = b, a
                    wrong = True
            elif _err(S, k + ("flip",), r("flip"), sample):
                a, b, wrong = b, a, True
            share = None
            if "%" in s.text:
                share = float(s.text.split("%")[0].split()[-1]) / 100
            out.append(Cand(s.id, doc.id, doc.day, "supplies", a, b, "current", conf(k, wrong), share, wrong))
        elif s.kind == "end":
            src, dst = s.truth
            stale = _err(S, k + ("end",), r("miss_end"), sample)
            out.append(Cand(s.id, doc.id, doc.day, "supplies", src, dst, "current" if stale else "ended", conf(k, stale), None, stale))
        elif s.kind in ("neg", "hyp"):
            if _err(S, k + (s.kind,), r(s.kind), sample):
                out.append(Cand(s.id, doc.id, doc.day, "supplies", s.truth[0], s.truth[1], "current", conf(k, True), None, True))
        elif s.kind == "comp":
            out.append(Cand(s.id, doc.id, doc.day, "competes", s.truth[0], s.truth[1], "current", conf(k, False)))
            if _err(S, k + ("comp",), r("comp_supply"), sample):
                out.append(Cand(s.id, doc.id, doc.day, "supplies", s.truth[0], s.truth[1], "current", conf(k + ("c2",), True), None, True))
        elif s.kind == "theme":
            out.append(Cand(s.id, doc.id, doc.day, "theme", me, s.truth[0], "current", conf(k, False), float(s.truth[1])))
        elif s.kind in ("filler", "fact") and _err(S, k + ("fab",), r("fabricate"), sample):
            sec = uni.companies[me].sector
            pool = [x for x, c in uni.companies.items() if c.sector in SUPPLIES_TO[sec]] or list(uni.companies)
            x = rng(S, *k, "fabx").choice(pool)
            out.append(Cand(s.id, doc.id, doc.day, "supplies", me, x, "current", conf(k, True), None, True))
    return out


def reflect(uni: Universe, cands: list[Cand], rates: dict, scale: float) -> list[Cand]:
    """A second call that critiques each candidate against its sentence; catches some mistakes, drops a few good ones."""
    keep = []
    for c in cands:
        key = (c.sent, c.src, c.dst, c.rel, "reflect")
        if c.wrong and u(uni.seed, *key) < min(0.9, rates["reflect_catch"] / scale):
            continue
        if not c.wrong and u(uni.seed, *key) < rates["reflect_drop"] * scale:
            continue
        keep.append(c)
    return keep


# ------------------------------------------------------------------------------------------------ writing

@dataclass
class Sent:
    text: str
    claims: list[dict] = field(default_factory=list)


def memory_graph(uni: Universe, rates: dict) -> set[tuple[str, str]]:
    """What a model 'knows' about supply links from pre-training: stale, partly wrong, partly made up."""
    S = uni.seed
    out = set()
    for e in uni.edges:
        if not e.live(rates["memory_asof"]):
            continue
        x = u(S, e.id, "mem")
        if x < rates["memory_forget"]:
            continue
        dst = e.dst
        if x < rates["memory_forget"] + rates["memory_namesake"]:
            dst = _namesake(uni, e.dst) or dst
        out.add((e.src, dst))
    ids = sorted(uni.companies)
    r = rng(S, "memfab")
    for _ in range(int(len(uni.edges) * rates["memory_fabricate"])):
        a = r.choice(ids)
        pool = [x for x in ids if uni.companies[x].sector in SUPPLIES_TO[uni.companies[a].sector]]
        if pool:
            out.add((a, r.choice(pool)))
    return out


def corrupt_number(claim: dict, kind: str, uni: Universe) -> dict:
    c = dict(claim)
    if kind == "unit" and c["metric"] == "revenue":
        c["value"] = c["value"] * (1000 if c["value"] < 1000 else 0.001)
    elif kind == "basis" and c["metric"] == "growth":
        c["basis"] = "qoq" if c["basis"] == "yoy" else "yoy"
    elif kind == "currency" and c["metric"] == "revenue":
        c["currency"] = {"USD": "EUR", "EUR": "USD", "GBP": "USD", "JPY": "USD"}[c["currency"]]
    elif kind == "sign" and c["metric"] == "eps":
        c["value"] = -c["value"]
    elif kind == "period" and c["metric"] == "period":
        c["value"] = "Q3 2026"
    return c


THEME_NAMES = {k: v["name"] for k, v in THEMES.items()}
