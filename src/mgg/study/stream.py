"""
Production loop over the window: readers flag mistakes, reviewers diagnose them from the evidence trail, fixes are
mined from the diagnoses, and every change (mined fixes, a cheaper writer, a terser prompt, a cheaper extractor, the
best model without the checker) must pass the regression gate on the first half of the window before it ships.
The second half of the window is the out-of-time test: did the shipped fixes help on days they were not mined from?
"""
from __future__ import annotations

import re
from collections import Counter

from mgg.evals.score import CLASSES
from mgg.graph.verify import AliasTable
from mgg.lib.rng import u
from mgg.study.common import Builder, Run, World, explain, graph_quality, load, paired_diff, previews, summarise

STOP = {"we", "our", "the", "with", "in", "a", "an", "to", "of", "its", "is", "and", "for", "on", "by", "was", "has"}


def flags(w: World, run: Run, tag: str, cfg: dict) -> list[dict]:
    out = []
    for i, r in enumerate(run.records):
        p = cfg["user_flag_rate"] if not r["clean"] else cfg["user_false_flag"]
        if u(w.uni.seed, tag, r["company"], r["day"], i, "flag") < p:
            out.append(r)
    return out


def graph_views(w: World, b: Builder, days: tuple[int, int], cfg: dict) -> dict:
    """Analysts open company pages in the Knowledge Graph view. On each page they see the company's live suppliers
    and customers; they flag some wrong links and report some missing material suppliers they know of."""
    wrong, missing, views, false_flags = {}, {}, 0, 0
    ids = sorted(w.uni.companies)
    for d in range(*days):
        g = b.at(d)
        live = g.supply_live(d)
        for k in range(cfg["page_views_per_day"]):
            cid = ids[int(u(w.uni.seed, "view", d, k) * len(ids))]
            views += 1
            for e in live:
                if cid not in (e.src, e.dst):
                    continue
                true_now = any(t.src == e.src and t.dst == e.dst and t.live(d) for t in w.uni.edges)
                p = cfg["edge_flag_rate"] if not true_now else cfg["user_false_flag"]
                if u(w.uni.seed, "eflag", d, k, e.src, e.dst) < p:
                    if true_now:
                        false_flags += 1          # the reviewer checks the sources and closes it
                    else:
                        wrong.setdefault((e.src, e.dst), d)
            shown = {(e.src, e.dst) for e in live}
            for t in w.uni.edges:
                if t.dst == cid and t.live(d) and t.share >= 0.10 and (t.src, t.dst) not in shown:
                    if u(w.uni.seed, "mflag", d, k, t.src) < cfg["missing_flag_rate"]:
                        missing.setdefault((t.src, t.dst), d)
    return {"wrong": wrong, "missing": missing, "views": views, "false_flags": false_flags}


def diagnose(w: World, reports: dict, b: Builder) -> dict:
    """A reviewer reads the evidence trail of each reported link: for a link that ended, the sentence that said so;
    for a link that never existed, the sentence it was built from; for a missing supplier, the documents that name
    the customer (or the supplier) by a nickname the alias table does not know."""
    sents = {s.id: s for d in w.docs for s in d.sentences}
    stale, misread, nick, causes = [], [], [], Counter()
    for (src, dst), day in sorted(reports["wrong"].items()):
        e = b.at(day).edges.get(("supplies", src, dst))
        if any(t.src == src and t.dst == dst for t in w.uni.edges):
            found = [s.text for d in w.docs if d.company == src and d.day <= day for s in d.sentences
                     if s.kind == "end" and s.truth == (src, dst)]
            stale += found
            causes["ended, end not recognised" if found else "ended, not yet disclosed"] += 1
        else:
            got = [sents[sid].text for _, sid in (e.asserts if e else []) if sid in sents]
            misread += got
            causes["never existed: misread sentence"] += 1
    for (src, dst), day in sorted(reports["missing"].items()):
        hit = False
        for owner, other in ((src, dst), (dst, src)):
            for d in w.docs:
                if d.company != owner or d.day > day:
                    continue
                for s in d.sentences:
                    if s.mention == "street" and s.truth == (src, dst):
                        nick.append((w.uni.companies[other].street, other))
                        hit = True
        causes["missing: nickname" if hit else "missing: other"] += 1
    return {"stale": stale, "misread": misread, "nicknames": nick, "causes": dict(causes),
            "reported": sorted(reports["wrong"]) + sorted(reports["missing"])}


def _ngrams(text: str, ns: list[int]) -> set[str]:
    words = re.findall(r"[a-z]+", text.lower())
    out = set()
    for n in ns:
        for i in range(len(words) - n + 1):
            g = words[i:i + n]
            if g[0] in STOP or g[-1] in STOP:
                continue
            out.add(" ".join(g))
    return out


def mine_cues(w: World, examples: list[str], guard: list[str], cfg: dict) -> list[str]:
    """Greedy cover of the flagged sentences by n-grams that never occur in sentences behind accepted live edges."""
    names = set()
    for c in w.uni.companies.values():
        names |= {c.name.lower(), c.stem.lower(), c.ticker.lower()}
    def clean(t):
        t = t.lower()
        for n in sorted(names, key=len, reverse=True):
            t = t.replace(n, " ")
        return t
    ex = [clean(t) for t in examples]
    guard_grams = set().union(*[_ngrams(clean(t), cfg["ngram"]) for t in guard]) if guard else set()
    counts = Counter(g for t in ex for g in _ngrams(t, cfg["ngram"]) if g not in guard_grams)
    chosen, left = [], list(ex)
    while left:
        best = [g for g, c in counts.most_common() if c >= cfg["min_cases"] and any(g in t for t in left)]
        if not best:
            break
        top = max(best, key=lambda g: (sum(g in t for t in left), len(g)))
        chosen.append(top)
        left = [t for t in left if top not in t]
    return chosen


def reviewed_examples(w: World, b: Builder, split: int) -> dict:
    """Reviewer decisions made in the first half are labelled examples: ends the lexicon could not confirm, and
    sentences behind links the reviewer rejected."""
    sents = {s.id: s for d in w.docs for s in d.sentences}
    for d in range(split):
        b.at(d)
    g = b.at(split - 1)
    ends, rejected, rejected_edges = [], [], set()
    for k, v in b.memo.items():
        if k[0] == "end":
            if v and k[2] in sents:
                ends.append(sents[k[2]].text)
        elif v == "review_rejected":
            e = g.edges.get(k)
            rejected_edges.add((k[1], k[2]))
            rejected += [sents[sid].text for _, sid in (e.asserts if e else []) if sid in sents]
    return {"ends": ends, "rejected": rejected, "rejected_edges": rejected_edges}


def reviews_needed(w: World, b: Builder, days: tuple[int, int]) -> int:
    """Reviews a builder asks for while rebuilding daily over the given days."""
    for d in range(0, days[0]):
        b.at(d)
    before = len(b.memo)
    for d in range(*days):
        b.at(d)
    return len(b.memo) - before


def guard_sentences(w: World, b: Builder, day: int, reported: set) -> list[str]:
    """Sentences behind live links nobody reported: a mined cue must not appear in any of them."""
    sents = {s.id: s.text for d in w.docs for s in d.sentences}
    g = b.at(day)
    return [sents[sid] for e in g.supply_live(day) if (e.src, e.dst) not in reported for _, sid in e.asserts if sid in sents]


def gate(base: list[Run], cand: list[Run], tol: float, n_boot: int, seed: int) -> dict:
    """Per error class, pooled over explanations and previews: the upper 95% bound of the rise must stay within tol."""
    a = Run([x for r in base for x in r.records], None, 0)
    b = Run([x for r in cand for x in r.records], None, 0)
    out = {c: paired_diff(a, b, c, n_boot, seed) for c in CLASSES}
    out["clean"] = paired_diff(a, b, "clean", n_boot, seed)
    out["ship"] = all(out[c]["hi"] <= tol for c in CLASSES)
    return out


def run_stream(w: World, cands: dict, scorer, sens: dict, extra_cands: dict) -> dict:
    cfg = load("stream")
    pol = w.policy["eval"]
    split = cfg["phase_split_day"]
    A, B = (0, split), (split, w.uni.days)
    v1 = Builder(w, cands, scorer)
    ea, pa = explain(w, "full", v1, sens, days=A), previews(w, "full", v1, days=A)
    fe, fp = flags(w, ea, "expl", cfg), flags(w, pa, "prev", cfg)
    reports = graph_views(w, v1, A, cfg)
    diag = diagnose(w, reports, v1)
    rev = reviewed_examples(w, v1, split)
    guard = guard_sentences(w, v1, split - 1, set(reports["wrong"]) | rev["rejected_edges"])
    end_cues = mine_cues(w, diag["stale"] + rev["ends"], guard, cfg["mining"])
    hyp_cues = mine_cues(w, diag["misread"] + rev["rejected"], guard, cfg["mining"])
    aliases = AliasTable(w.uni, {}).names
    nick = {n: c for n, c in sorted(set(diag["nicknames"])) if n and n not in aliases}
    lex2 = w.lex.with_additions(end=end_cues, aliases=nick)
    lex2.hypothetical = lex2.hypothetical + hyp_cues
    v2 = Builder(w, cands, scorer, lex=lex2)
    gq = {"v1": graph_quality(w, v1.at(split - 1)), "v2": graph_quality(w, v2.at(split - 1))}
    ea2, pa2 = explain(w, "full", v2, sens, days=A), previews(w, "full", v2, days=A)
    fix_gate = gate([ea, pa], [ea2, pa2], cfg["gate"]["tolerance"], pol["bootstrap"], w.uni.seed)
    lex_ship = lex2 if fix_gate["ship"] else w.lex
    # out-of-time: second half, old graph vs shipped graph (same moves, same luck)
    vs = Builder(w, cands, scorer, lex=lex_ship)
    eb1, pb1 = explain(w, "full", Builder(w, cands, scorer), sens, days=B), previews(w, "full", Builder(w, cands, scorer), days=B)
    eb2, pb2 = explain(w, "full", vs, sens, days=B), previews(w, "full", vs, days=B)
    phase_b = {
        "before": {"explanations": summarise(eb1), "previews": summarise(pb1)},
        "after": {"explanations": summarise(eb2), "previews": summarise(pb2)},
        "wrong_connection_previews": paired_diff(pb1, pb2, "wrong_connection", pol["bootstrap"], w.uni.seed),
        "clean_previews": paired_diff(pb1, pb2, "clean", pol["bootstrap"], w.uni.seed),
        "omission_previews": paired_diff(pb1, pb2, "omission", pol["bootstrap"], w.uni.seed),
    }
    # proposed changes through the same gate on the first half
    changes = {}
    for name, ch in cfg["candidates"].items():
        b = Builder(w, extra_cands[ch["extractor"]], scorer, lex=lex_ship) if "extractor" in ch else Builder(w, cands, scorer, lex=lex_ship)
        base_b = Builder(w, cands, scorer, lex=lex_ship)
        base = [explain(w, "full", base_b, sens, days=A), previews(w, "full", base_b, days=A)]
        kw = {"writer": ch.get("writer", "balanced"), "checker": ch.get("checker", True)}
        ce = explain(w, "full", b, sens, days=A, prompt=ch.get("prompt", "default"), **kw)
        cp = previews(w, "full", b, days=A, **kw)
        gt = gate(base, [ce, cp], cfg["gate"]["tolerance"], pol["bootstrap"], w.uni.seed)
        tier = w.models["tiers"][kw["writer"]]
        changes[name] = {"gate": gt, "ship": gt["ship"],
                         "cost_per_1k": summarise(ce, tier)["cost_per_1k"],
                         "base_cost_per_1k": summarise(base[0])["cost_per_1k"],
                         "latency_p95_s": summarise(ce)["latency_p95_s"],
                         "clean_explanations": summarise(ce)["clean_share"], "clean_previews": summarise(cp)["clean_share"]}
    return {
        "phase_a": {"explanations": summarise(ea), "previews": summarise(pa),
                    "flagged": len(fe) + len(fp), "flagged_with_mistake": sum(not r["clean"] for r in fe + fp),
                    "mistakes": sum(not r["clean"] for r in ea.records + pa.records)},
        "graph_views": {"page_views": reports["views"], "wrong_links_reported": len(reports["wrong"]),
                        "missing_links_reported": len(reports["missing"]), "false_reports": reports["false_flags"]},
        "diagnosis": {"causes": diag["causes"], "stale_sentences": len(diag["stale"]), "misread_sentences": len(diag["misread"]),
                      "nickname_cases": len(set(diag["nicknames"]))},
        "mined": {"end_cues": end_cues, "hypothetical_cues": hyp_cues, "aliases": sorted(nick)},
        "fix_gate": fix_gate,
        "graph_end_of_a": gq,
        "graph_end_of_b": {"v1": graph_quality(w, Builder(w, cands, scorer).final()), "shipped": graph_quality(w, vs.final())},
        "phase_b": phase_b,
        "changes": changes,
        "reviews_second_half": {"v1": reviews_needed(w, Builder(w, cands, scorer), B),
                                "shipped": reviews_needed(w, Builder(w, cands, scorer, lex=lex_ship), B)},
        "reviewed_examples": {"ends": len(rev["ends"]), "rejected": len(rev["rejected"])},
    }
