"""One split of the study: designs, ablations, extraction methods, model routing, the production loop and scale."""
from __future__ import annotations

import hashlib
import json
import time

from mgg.explain.drivers import fit_sensitivities
from mgg.graph.store import Scorer, verify_all
from mgg.study.common import (
    Builder,
    World,
    explain,
    extract_docs,
    graph_quality,
    label_and_fit,
    make_world,
    previews,
    summarise,
)
from mgg.study.stream import run_stream

DESIGNS = ["llm_only", "doc_rag", "graph_raw", "graph_verified", "full"]


def fitted(w: World, cands: dict) -> tuple[Scorer, dict]:
    """Dev only: the edge scorer (expert labels) and the driver sensitivities (least squares)."""
    scorer = label_and_fit(w, verify_all(w.uni, w.docs, cands, w.lex))
    sens = fit_sensitivities(w.uni, w.market, Builder(w, cands, scorer).at)
    return scorer, sens


def fingerprint(scorer: Scorer, sens: dict) -> str:
    blob = json.dumps({"w": [float(x) for x in scorer.w], "sens": sens}, sort_keys=True).encode()
    return hashlib.sha256(blob).hexdigest()[:16]


def run_split(split: str, scorer: Scorer | None = None, sens: dict | None = None) -> dict:
    t0 = time.perf_counter()
    w = make_world(split)
    tiers = w.models["tiers"]
    ext = {t: extract_docs(w, w.docs, t) for t in tiers}
    cands, ext_usage = ext["balanced"]
    if scorer is None:
        scorer, sens = fitted(w, cands)
    res: dict = {"split": split, "seed": w.uni.seed, "fitted": {"scorer": [float(x) for x in scorer.w], "sensitivities": sens,
                                                                 "fingerprint": fingerprint(scorer, sens)}}
    moves = w.market.moves
    res["world"] = {
        "companies": len(w.uni.companies), "supply_links": len(w.uni.edges), "documents": len(w.docs),
        "sentences": sum(len(d.sentences) for d in w.docs), "moves": len(moves), "earnings_events": len(w.market.earnings),
        "days": w.uni.days, "namesakes": sum(len(v) > 1 for v in w.uni.by_stem().values()),
        "moves_by_driver": {k: sum(m.driver.split(":")[0] == k for m in moves) for k in ("own", "cust", "supp", "comp", "theme", "none")},
    }
    # ---- designs
    bv = Builder(w, cands, scorer)
    br = Builder(w, cands, mode="raw")
    builders = {"graph_raw": br, "graph_verified": bv, "full": bv}
    designs, runs = {}, {}
    for d in DESIGNS:
        e = explain(w, d, builders.get(d), sens, doc_rag_cands=cands)
        p = previews(w, d, builders.get(d), doc_rag_cands=cands)
        runs[d] = (e, p)
        designs[d] = {"explanations": summarise(e), "previews": summarise(p),
                      "clean_share": round((sum(x["clean"] for x in e.records) + sum(x["clean"] for x in p.records)) / (len(e.records) + len(p.records)), 4)}
    res["designs"] = designs
    res["graph"] = {"verified": graph_quality(w, bv.final()), "raw": graph_quality(w, br.final()),
                    "reviews": len(bv.memo), "extraction_cost_usd": round(ext_usage.cost(tiers["balanced"]), 3),
                    "candidates": sum(len(v) for v in cands.values())}
    res["checker"] = {"explanations": runs["full"][0].stats.__dict__, "previews": runs["full"][1].stats.__dict__}
    # ---- ablations of the full system
    abl = {}
    for name, kw in {"no_temporal": {"temporal": False}, "no_namesake_rule": {"namesake_rule": False}, "no_review": {"review": False}}.items():
        b = Builder(w, cands, scorer, **kw)
        e, p = explain(w, "full", b, sens), previews(w, "full", b)
        abl[name] = {"explanations": summarise(e), "previews": summarise(p), "graph": graph_quality(w, b.final())}
    res["ablations"] = abl
    # ---- extraction methods (balanced tier): raw candidates vs after verification
    methods = {}
    for m in ("single", "sc3", "reflect"):
        c, us = (cands, ext_usage) if m == "single" else extract_docs(w, w.docs, "balanced", m)
        methods[m] = {"raw": graph_quality(w, Builder(w, c, mode="raw").final()),
                      "verified": graph_quality(w, Builder(w, c, scorer).final()),
                      "cost_usd": round(us.cost(tiers["balanced"]), 3), "calls": us.calls}
    res["extraction_methods"] = methods
    # ---- model routing: which model where, with or without the checker
    routes = {}
    for name, (xt, wt, chk) in {
        "frontier_no_checker": ("frontier", "frontier", False), "balanced_checked": ("balanced", "balanced", True),
        "balanced_extract_fast_write": ("balanced", "fast", True), "fast_everywhere": ("fast", "fast", True),
        "frontier_extract_fast_write": ("frontier", "fast", True),
    }.items():
        b = Builder(w, ext[xt][0], scorer)
        e = explain(w, "full", b, sens, writer=wt, checker=chk)
        p = previews(w, "full", b, writer=wt, checker=chk)
        routes[name] = {"extractor": xt, "writer": wt, "checker": chk, "explanations": summarise(e), "previews": summarise(p),
                        "graph": graph_quality(w, b.final()), "graph_build_usd": round(ext[xt][1].cost(tiers[xt]), 3),
                        "cost_per_1k": round((summarise(e)["cost_per_1k"] * len(e.records) + summarise(p)["cost_per_1k"] * len(p.records)) / (len(e.records) + len(p.records)), 3)}
    res["routing"] = routes
    # ---- production loop
    res["stream"] = run_stream(w, cands, scorer, sens, {t: ext[t][0] for t in tiers})
    # ---- scale: incremental daily updates and code-path throughput
    window_docs = [d for d in w.docs if d.day >= 0]
    hist_docs = [d for d in w.docs if d.day < 0]
    _, inc_usage = extract_docs(w, window_docs, "balanced")
    t = time.perf_counter()
    b = Builder(w, cands, scorer)
    for day in range(w.uni.days):
        b.at(day)
    rebuild_ms = (time.perf_counter() - t) * 1000 / w.uni.days
    e_full, p_full = runs["full"]
    res["scale"] = {
        "historical_docs": len(hist_docs), "window_docs": len(window_docs),
        "initial_build_usd": round(ext_usage.cost(tiers["balanced"]) - inc_usage.cost(tiers["balanced"]), 3),
        "incremental_usd_per_day": round(inc_usage.cost(tiers["balanced"]) / w.uni.days, 4),
        "naive_reextract_usd_per_day": round(ext_usage.cost(tiers["balanced"]), 3),
        "daily_rebuild_ms": round(rebuild_ms, 1),
        "check_ms_per_item": round(1000 * (e_full.seconds + p_full.seconds) / max(1, len(e_full.records) + len(p_full.records)), 3),
    }
    res["examples"] = _examples(runs)
    res["seconds"] = round(time.perf_counter() - t0, 1)
    return res


def _examples(runs: dict) -> list[dict]:
    """Same move, five designs: for the README and the dashboard inspector."""
    out = []
    full = runs["full"][0].records
    alone = runs["llm_only"][0].records
    idx = range(len(full))
    picks = ([i for i in idx if full[i]["truth"].startswith("cust") and full[i]["clean"] and not alone[i]["clean"]][:4]
             + [i for i in idx if full[i]["truth"].startswith("own") and full[i]["clean"] and not alone[i]["clean"]][:1]
             + [i for i in idx if full[i]["truth"] == "none" and full[i]["clean"] and not alone[i]["clean"]][:2]
             + [i for i in idx if not full[i]["clean"]][:1])          # one the full system gets wrong, shown on purpose
    for i in picks:
        out.append({"company": full[i]["company"], "day": full[i]["day"], "truth": full[i]["truth"],
                    "designs": {d: {k: runs[d][0].records[i][k] for k in ("text", "clean", "hallucination", "wrong_connection", "omission", "financial_context")}
                                for d in runs}})
    return out
