"""
Documents the platform reads: an annual filing and quarterly earnings-call transcripts per company before the study
window, then an earnings release and a call on each company's earnings day inside it.

Sentences come from varied templates. Each carries its truth (which relationship it states, and whether it states it
as current, ended, denied, hypothetical or competitive); the platform only ever sees the text. The traps are the ones
analysts meet in real filings: denials, early-stage talks, ended contracts phrased in several ways, competitor
co-mentions, "partnerships" with no direction, short names shared by two companies, street names, and tickers.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from mgg.lib.rng import rng, u
from mgg.world.universe import SECTORS, SUPPLIES_TO, THEMES, Universe

HIST_DOCS = [("filing", -200), ("call", -150), ("call", -90), ("call", -30)]
WINDOW_START = "2026-10-05"   # trading day 0; reports cover the calendar quarter ended 30 September 2026

END_KNOWN = ["Our supply agreement with {X} ended during the quarter.", "{X} is no longer a customer."]
END_UNKNOWN = ["We wound down our contract with {X} in the quarter.", "{X} transitioned to an alternative supplier.",
               "We did not renew our agreement with {X}."]
NEG = ["Contrary to press reports, {X} is not a customer.", "We do not have a supply relationship with {X}.",
       "{X} is not among our customers today."]
HYP = ["We are in early discussions with {X} about a potential supply agreement.",
       "{X} could become a meaningful customer over time.", "{X} has expressed interest in our {P}.",
       "We expect to begin shipments of {P} to {X} next year."]
COMP = ["We compete with {X} in {P}.", "Unlike {X}, we have kept pricing discipline in {P}."]
FILLER = ["Operating expenses were in line with plan.", "We remain focused on execution and cash generation.",
          "Our balance sheet remains strong.", "We returned capital to shareholders through buybacks.",
          "Headcount was broadly flat over the period.", "We continue to invest in our product roadmap."]


@dataclass
class Sentence:
    id: str
    text: str
    kind: str                   # pos_cust | pos_supp | partner | end | neg | hyp | comp | theme | fact | filler
    truth: tuple | None = None  # (src, dst) for supply facts, (theme, sign) for themes, (a, b) for others
    mention: str = ""           # full | stem | ticker | street
    end_phrase_known: bool = True


@dataclass
class Doc:
    id: str
    company: str
    kind: str        # filing | call | release
    day: int
    sentences: list[Sentence] = field(default_factory=list)


def mention(uni: Universe, cid: str, key: tuple) -> tuple[str, str]:
    c = uni.companies[cid]
    x = u(uni.seed, *key, "mention")
    if c.street and x < 0.30:
        return c.street, "street"
    if x < 0.55:
        return c.name, "full"
    if x < 0.85:
        return c.stem, "stem"
    return c.ticker, "ticker"


def _customer_sentence(uni, me, other, e, key) -> Sentence:
    r = rng(uni.seed, *key, "tpl")
    X, form = mention(uni, other, key)
    P = r.choice(SECTORS[uni.companies[me].sector]["prod"])
    t = r.choice([
        "{X} remained one of our largest customers, at {S}% of revenue.",
        "We supply {P} to {X}, which accounted for {S}% of revenue.",
        "Shipments of {P} to {X} grew in the quarter; {X} was {S}% of revenue.",
        "Sales to {X} represented {S}% of total revenue.",
    ])
    return Sentence("", t.format(X=X, P=P, S=round(e.share * 100)), "pos_cust", (me, other), form)


def _supplier_sentence(uni, me, other, key) -> Sentence:
    r = rng(uni.seed, *key, "tpl")
    X, form = mention(uni, other, key)
    P = r.choice(SECTORS[uni.companies[other].sector]["prod"])
    t = r.choice(["We source {P} primarily from {X}.", "{X} is a key supplier of {P} to us.",
                  "Our purchases of {P} from {X} increased."])
    return Sentence("", t.format(X=X, P=P), "pos_supp", (other, me), form)


def _doc_sentences(uni: Universe, cid: str, kind: str, day: int, prev_day: int) -> list[Sentence]:
    c = uni.companies[cid]
    out: list[Sentence] = []
    p_mention = 0.85 if kind == "filing" else 0.5
    for e in uni.edges:
        if cid not in (e.src, e.dst):
            continue
        other = e.dst if e.src == cid else e.src
        side = 1.0 if e.src == cid else 0.6
        key = (e.id, cid, day)
        if e.live(day):
            if u(uni.seed, *key, "say") >= p_mention * side:
                continue
            if u(uni.seed, *key, "partner") < 0.12:
                X, form = mention(uni, other, key)
                out.append(Sentence("", f"We continued our partnership with {X}.", "partner", (e.src, e.dst), form))
            elif e.src == cid:
                out.append(_customer_sentence(uni, cid, other, e, key))
            else:
                out.append(_supplier_sentence(uni, cid, other, key))
        elif prev_day < e.end <= day and e.src == cid:
            X, form = mention(uni, other, key)
            known = u(uni.seed, *key, "phrase") < 0.45
            t = rng(uni.seed, *key, "tpl").choice(END_KNOWN if known else END_UNKNOWN)
            out.append(Sentence("", t.format(X=X), "end", (e.src, e.dst), form, known))
    r = rng(uni.seed, cid, day, "distract")
    cust_sectors = SUPPLIES_TO[c.sector]
    pool = [x for x in uni.companies if uni.companies[x].sector in cust_sectors]
    linked = {e.dst for e in uni.edges if e.src == cid} | {e.src for e in uni.edges if e.dst == cid}
    pool = [x for x in pool if x not in linked]
    P = r.choice(SECTORS[c.sector]["prod"])
    if pool and r.random() < 0.35:
        x = r.choice(pool)
        X, form = mention(uni, x, (cid, day, "neg"))
        out.append(Sentence("", r.choice(NEG).format(X=X), "neg", (cid, x), form))
    if pool and r.random() < 0.45:
        x = r.choice(pool)
        X, form = mention(uni, x, (cid, day, "hyp"))
        out.append(Sentence("", r.choice(HYP).format(X=X, P=P), "hyp", (cid, x), form))
    for comp in c.competitors:
        if r.random() < 0.5:
            X, form = mention(uni, comp, (cid, day, comp, "comp"))
            out.append(Sentence("", r.choice(COMP).format(X=X, P=P), "comp", (cid, comp), form))
    for th, w in c.theme_exp.items():
        if abs(w) > 0.3 and r.random() < 0.6:
            name = THEMES[th]["name"]
            t = f"Demand tied to {name} drove growth in {P}." if w > 0 else f"{name[0].upper() + name[1:]} remains a headwind for our {P} business."
            out.append(Sentence("", t, "theme", (th, 1 if w > 0 else -1)))
    for _ in range(2 + int(r.random() * 3)):
        out.append(Sentence("", r.choice(FILLER), "filler"))
    r.shuffle(out)
    return out


def _notices(uni: Universe) -> list[Doc]:
    """Material contract news (an 8-K style notice from the supplier) the day after a material relationship (10% of
    revenue or more) starts or ends. Smaller changes surface only at the supplier's next filing or call."""
    out = []
    for e in uni.edges:
        for when, kind in ((e.start, "start"), (e.end, "end")):
            if not (-250 <= when < uni.days - 1) or e.share < 0.10:
                continue
            key = (e.id, "notice", kind)
            X, form = mention(uni, e.dst, key)
            if kind == "start":
                text = f"We entered into a supply agreement with {X}, expected to represent about {round(e.share * 100)}% of revenue."
                sent = Sentence("", text, "pos_cust", (e.src, e.dst), form)
            else:
                known = u(uni.seed, *key, "phrase") < 0.45
                t = rng(uni.seed, *key, "tpl").choice(END_KNOWN if known else END_UNKNOWN)
                sent = Sentence("", t.format(X=X), "end", (e.src, e.dst), form, known)
            out.append(Doc(f"D-{e.src}-notice-{when + 1}-{e.id}", e.src, "notice", when + 1, [sent, Sentence("", FILLER[0], "filler")]))
    return out


def build_docs(uni: Universe, earnings_day: dict[str, int], releases: dict[str, list[str]]) -> list[Doc]:
    docs: list[Doc] = _notices(uni)
    for cid in uni.companies:
        plan = list(HIST_DOCS) + [("call", earnings_day[cid])]
        prev = -10_000
        for kind, day in plan:
            d = Doc(f"D-{cid}-{kind}-{day}", cid, kind, day, _doc_sentences(uni, cid, kind, day, prev))
            prev = day
            docs.append(d)
        rel = Doc(f"D-{cid}-release-{earnings_day[cid]}", cid, "release", earnings_day[cid],
                  [Sentence("", t, "fact") for t in releases[cid]])
        docs.append(rel)
    for d in docs:
        for i, s in enumerate(d.sentences):
            s.id = f"{d.id}#{i}"
    return docs
