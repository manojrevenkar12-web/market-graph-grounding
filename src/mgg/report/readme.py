"""README.md and docs/charts are generated from results/ by `mgg readme`; never edit them by hand."""
from __future__ import annotations

import json
import math
import re
from pathlib import Path

from mgg.evals.claims import evaluate

DESIGN_NAMES = {
    "llm_only": "Model alone (headlines + memory)",
    "doc_rag": "Retrieve documents at question time",
    "graph_raw": "Graph built by the LLM, unverified",
    "graph_verified": "Verified graph, no claim checker",
    "full": "Verified graph + claim checker (this repo)",
}
ROUTE_NAMES = {
    "frontier_no_checker": "Frontier model everywhere, no checker",
    "balanced_checked": "Balanced extractor + balanced writer + checker",
    "balanced_extract_fast_write": "Balanced extractor + fast writer + checker",
    "fast_everywhere": "Fast extractor + fast writer + checker",
    "frontier_extract_fast_write": "Frontier extractor + fast writer + checker",
}
INK, MUTED, GRID = "#1d2433", "#6b7385", "#e3e6ec"
SERIES = {"explanations": "#2f5d8a", "previews": "#c9783b"}


def pct(x: float, d: int = 1) -> str:
    return f"{100 * x:.{d}f}%"


def _bars_svg(res: dict) -> str:
    rows = list(DESIGN_NAMES)
    w, left, top, bh, gap = 760, 300, 34, 13, 14
    h = top + len(rows) * (2 * bh + gap) + 30
    x = lambda v: left + v * (w - left - 60)
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" font-family="Inter,Segoe UI,Arial,sans-serif" font-size="12">',
           f'<rect width="{w}" height="{h}" fill="#ffffff"/>',
           f'<text x="0" y="16" fill="{INK}" font-size="14" font-weight="600">Share of outputs with none of the four error classes</text>']
    for t in (0, 0.25, 0.5, 0.75, 1.0):
        out.append(f'<line x1="{x(t):.1f}" y1="{top - 6}" x2="{x(t):.1f}" y2="{h - 26}" stroke="{GRID}"/>')
        out.append(f'<text x="{x(t):.1f}" y="{h - 10}" fill="{MUTED}" text-anchor="middle">{int(t * 100)}%</text>')
    y = top
    for r in rows:
        out.append(f'<text x="{left - 10}" y="{y + bh + 4}" fill="{INK}" text-anchor="end">{DESIGN_NAMES[r]}</text>')
        for i, s in enumerate(("explanations", "previews")):
            v = res["designs"][r][s]["clean_share"]
            yy = y + i * (bh + 1)
            out.append(f'<rect x="{left}" y="{yy}" width="{x(v) - left:.1f}" height="{bh}" rx="2" fill="{SERIES[s]}"/>')
            out.append(f'<text x="{x(v) + 6:.1f}" y="{yy + 10}" fill="{INK}">{pct(v, 0)}</text>')
        y += 2 * bh + gap
    out.append(f'<rect x="{w - 250}" y="4" width="10" height="10" fill="{SERIES["explanations"]}"/><text x="{w - 235}" y="13" fill="{INK}">move explanations</text>')
    out.append(f'<rect x="{w - 120}" y="4" width="10" height="10" fill="{SERIES["previews"]}"/><text x="{w - 105}" y="13" fill="{INK}">impact previews</text>')
    out.append("</svg>")
    return "\n".join(out)


def _routing_svg(res: dict) -> str:
    w, h, left, bottom, top = 760, 330, 60, 50, 30
    pts = [(k, v["cost_per_1k"], (v["explanations"]["clean_share"] * v["explanations"]["n"] + v["previews"]["clean_share"] * v["previews"]["n"])
            / (v["explanations"]["n"] + v["previews"]["n"])) for k, v in res["routing"].items()]
    lo, hi = math.log10(0.05), math.log10(20)
    x = lambda c: left + (math.log10(max(c, 0.05)) - lo) / (hi - lo) * (w - left - 220)
    y = lambda q: top + (1 - (q - 0.6) / 0.4) * (h - top - bottom)
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" font-family="Inter,Segoe UI,Arial,sans-serif" font-size="12">',
           f'<rect width="{w}" height="{h}" fill="#ffffff"/>',
           f'<text x="0" y="16" fill="{INK}" font-size="14" font-weight="600">Clean outputs against model cost per 1,000 outputs (log scale)</text>']
    for c in (0.1, 1, 10):
        out.append(f'<line x1="{x(c):.1f}" y1="{top}" x2="{x(c):.1f}" y2="{h - bottom}" stroke="{GRID}"/><text x="{x(c):.1f}" y="{h - bottom + 16}" fill="{MUTED}" text-anchor="middle">${c:g}</text>')
    for q in (0.6, 0.7, 0.8, 0.9, 1.0):
        out.append(f'<line x1="{left}" y1="{y(q):.1f}" x2="{w - 220}" y2="{y(q):.1f}" stroke="{GRID}"/><text x="{left - 8}" y="{y(q) + 4:.1f}" fill="{MUTED}" text-anchor="end">{int(q * 100)}%</text>')
    for k, c, q in sorted(pts, key=lambda p: p[2]):
        col = "#b23b3b" if k == "frontier_no_checker" else SERIES["explanations"]
        out.append(f'<circle cx="{x(c):.1f}" cy="{y(q):.1f}" r="6" fill="{col}" stroke="#ffffff" stroke-width="2"/>')
    yy = top + 6
    for k, c, q in sorted(pts, key=lambda p: -p[2]):
        col = "#b23b3b" if k == "frontier_no_checker" else SERIES["explanations"]
        out.append(f'<circle cx="{w - 205}" cy="{yy}" r="5" fill="{col}"/><text x="{w - 195}" y="{yy + 4}" fill="{INK}">{ROUTE_NAMES[k].replace(" + checker", " ✓")[:34]}</text>')
        out.append(f'<text x="{w - 195}" y="{yy + 18}" fill="{MUTED}">{pct(q, 1)} clean · ${c:.2f}</text>')
        yy += 40
    out.append(f'<text x="{(left + w - 220) / 2:.0f}" y="{h - 12}" fill="{MUTED}" text-anchor="middle">writer cost per 1,000 explanations and previews (USD, simulated prices)</text>')
    out.append("</svg>")
    return "\n".join(out)


def _designs_table(res: dict) -> str:
    rows = ["| Design | Clean (all) | Explanations clean | Hallucination | Wrong connection | Omission | Financial context | Previews clean | Preview wrong connection | Cost / 1k explanations |",
            "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for k, n in DESIGN_NAMES.items():
        d = res["designs"][k]
        e, p = d["explanations"], d["previews"]
        b = "**" if k == "full" else ""
        rows.append(f"| {b}{n}{b} | {b}{pct(d['clean_share'])}{b} | {pct(e['clean_share'])} | {pct(e['hallucination'])} | {pct(e['wrong_connection'])} | "
                    f"{pct(e['omission'])} | {pct(e['financial_context'])} | {pct(p['clean_share'])} | {pct(p['wrong_connection'])} | ${e['cost_per_1k']:.2f} |")
    return "\n".join(rows)


def _routing_table(res: dict) -> str:
    rows = ["| Route | Explanations clean | Previews clean | Writer cost / 1k | One-off graph build | p95 latency |", "|---|---:|---:|---:|---:|---:|"]
    for k, n in ROUTE_NAMES.items():
        r = res["routing"][k]
        rows.append(f"| {n} | {pct(r['explanations']['clean_share'])} | {pct(r['previews']['clean_share'])} | ${r['cost_per_1k']:.2f} | ${r['graph_build_usd']:.2f} | {r['explanations']['latency_p95_s']:.1f} s |")
    return "\n".join(rows)


def _methods_table(res: dict) -> str:
    rows = ["| Extraction method | Calls | Cost (corpus) | Raw precision | Raw recall | Verified precision | Verified recall |", "|---|---:|---:|---:|---:|---:|---:|"]
    names = {"single": "Single pass", "sc3": "Self-consistency (3 samples, majority)", "reflect": "Single pass + reflection call"}
    for k, n in names.items():
        m = res["extraction_methods"][k]
        rows.append(f"| {n} | {m['calls']:,} | ${m['cost_usd']:.2f} | {pct(m['raw']['precision'])} | {pct(m['raw']['recall'])} | {pct(m['verified']['precision'])} | {pct(m['verified']['recall'])} |")
    return "\n".join(rows)


def _ablations_table(res: dict) -> str:
    full = res["designs"]["full"]
    rows = ["| Full system without… | Live-link precision | Previews clean | Preview wrong connection | Explanations clean |", "|---|---:|---:|---:|---:|",
            f"| (nothing removed) | {pct(res['graph']['verified']['precision'])} | {pct(full['previews']['clean_share'])} | {pct(full['previews']['wrong_connection'])} | {pct(full['explanations']['clean_share'])} |"]
    names = {"no_temporal": "…end dates (a link, once seen, lives forever)", "no_namesake_rule": "…the namesake rule (trust the model's pick)",
             "no_review": "…the review queue (uncertain links rejected, unconfirmed ends ignored)"}
    for k, n in names.items():
        a = res["ablations"][k]
        rows.append(f"| {n} | {pct(a['graph']['precision'])} | {pct(a['previews']['clean_share'])} | {pct(a['previews']['wrong_connection'])} | {pct(a['explanations']['clean_share'])} |")
    return "\n".join(rows)


def _gate_table(res: dict) -> str:
    names = {"writer_fast": "Fast writer model", "writer_concise": "Terser writer prompt", "extractor_fast": "Fast extractor model",
             "no_checker_frontier": "Frontier writer, claim checker removed"}
    rows = ["| Proposed change | Decision | Worst error-class rise (upper 95% bound) | Clean explanations | Writer cost / 1k (before → after) |", "|---|---|---:|---:|---:|"]
    for k, n in names.items():
        c = res["stream"]["changes"][k]
        worst = max(("hallucination", "wrong_connection", "omission", "financial_context"), key=lambda x: c["gate"][x]["hi"])
        rows.append(f"| {n} | {'**ship**' if c['ship'] else '**block**'} | {worst.replace('_', ' ')} {c['gate'][worst]['hi'] * 100:+.1f} pts | {pct(c['clean_explanations'])} | ${c['base_cost_per_1k']:.2f} → ${c['cost_per_1k']:.2f} |")
    return "\n".join(rows)


def _claims_table(dev: dict, held: dict | None, claims: list[dict]) -> str:
    d = {r["id"]: r for r in evaluate(dev, claims)}
    h = {r["id"]: r for r in evaluate(held, claims)} if held else {}
    rows = ["| Claim | Check | Dev | Held-out |", "|---|---|---:|---:|"]
    for c in claims:
        dv = d[c["id"]]
        hv = h.get(c["id"])
        hs = (("✅ " if hv["holds"] else "❌ ") + f"{hv['lhs']:.4g}") if hv else "not run"
        rows.append(f"| {c['why']} | `{c['check']}` | {dv['lhs']:.4g} | {hs} |")
    return "\n".join(rows)


def render(root: Path) -> None:
    res_dir = root / "results"
    dev = json.loads((res_dir / "dev.json").read_text())
    held_path = res_dir / "heldout.json"
    held = json.loads(held_path.read_text()) if held_path.exists() else None
    res = held or dev
    import yaml
    claims = yaml.safe_load((root / "configs" / "claims.yml").read_text())["claims"]
    hc = evaluate(held, claims) if held else None
    lock = (res_dir / "heldout.lock").read_text().strip().replace("\n", "; ") if (res_dir / "heldout.lock").exists() else "not run yet"
    charts = root / "docs" / "charts"
    charts.mkdir(parents=True, exist_ok=True)
    (charts / "designs.svg").write_text(_bars_svg(res) + "\n")
    (charts / "routing.svg").write_text(_routing_svg(res) + "\n")
    f, lo, s = res["designs"]["full"], res["designs"]["llm_only"], res["stream"]
    r = res["routing"]
    ex = next((e for e in res["examples"] if e["truth"].startswith("cust") and not e["designs"]["llm_only"]["clean"] and e["designs"]["full"]["clean"]), res["examples"][0])
    tokens = {
        "split": "held-out" if held else "dev",
        "claims_line": (f"{sum(x['holds'] for x in hc)} of {len(hc)} pre-registered claims held on the held-out universe"
                        if hc else f"The {len(claims)} pre-registered claims have not been checked on the held-out universe yet"),
        "lock": lock,
        "full_clean": pct(f["clean_share"]), "alone_clean": pct(lo["clean_share"]),
        "full_hall": pct(f["explanations"]["hallucination"]), "verified_hall": pct(res["designs"]["graph_verified"]["explanations"]["hallucination"]),
        "alone_hall": pct(lo["explanations"]["hallucination"]),
        "raw_wc": pct(res["designs"]["graph_raw"]["previews"]["wrong_connection"]), "ver_wc": pct(res["designs"]["graph_verified"]["previews"]["wrong_connection"]),
        "full_wc": pct(f["previews"]["wrong_connection"]),
        "driver_acc": pct(f["explanations"]["driver_accuracy"]), "alone_acc": pct(lo["explanations"]["driver_accuracy"]),
        "precision": pct(res["graph"]["verified"]["precision"]), "raw_precision": pct(res["graph"]["raw"]["precision"]),
        "recall": pct(res["graph"]["verified"]["recall"]),
        "fast_cost": f"${r['balanced_extract_fast_write']['cost_per_1k']:.2f}", "bal_cost": f"${r['balanced_checked']['cost_per_1k']:.2f}",
        "frontier_cost": f"${r['frontier_no_checker']['cost_per_1k']:.2f}",
        "fast_clean": pct(r["balanced_extract_fast_write"]["explanations"]["clean_share"]), "frontier_clean": pct(r["frontier_no_checker"]["explanations"]["clean_share"]),
        "fast_p95": f"{r['balanced_extract_fast_write']['explanations']['latency_p95_s']:.1f} s",
        "rag_cost": f"${res['designs']['doc_rag']['explanations']['cost_per_1k']:.2f}", "full_cost": f"${f['explanations']['cost_per_1k']:.2f}",
        "rag_omit": pct(res["designs"]["doc_rag"]["previews"]["omission"]), "full_omit": pct(f["previews"]["omission"]),
        "incr": f"${res['scale']['incremental_usd_per_day']:.3f}", "naive": f"${res['scale']['naive_reextract_usd_per_day']:.2f}",
        "initial": f"${res['scale']['initial_build_usd']:.2f}", "rebuild_ms": f"{res['scale']['daily_rebuild_ms']:.0f} ms",
        "check_ms": f"{res['scale']['check_ms_per_item']:.1f} ms",
        "companies": f"{res['world']['companies']}", "docs": f"{res['world']['documents']:,}", "sentences": f"{res['world']['sentences']:,}",
        "moves": f"{res['world']['moves']}", "events": f"{res['world']['earnings_events']}", "links": f"{res['world']['supply_links']}",
        "namesakes": f"{res['world']['namesakes']}", "days": f"{res['world']['days']}",
        "views": f"{s['graph_views']['page_views']:,}", "wrong_reported": f"{s['graph_views']['wrong_links_reported']}",
        "end_cues": ", ".join(f"“{c}”" for c in s["mined"]["end_cues"]) or "none",
        "hyp_cues": ", ".join(f"“{c}”" for c in s["mined"]["hypothetical_cues"]) or "none",
        "reviewed_ends": f"{s['reviewed_examples']['ends']}", "reviewed_rejected": f"{s['reviewed_examples']['rejected']}",
        "b_prec_before": pct(s["graph_end_of_b"]["v1"]["precision"]), "b_prec_after": pct(s["graph_end_of_b"]["shipped"]["precision"]),
        "b_wc_before": pct(s["phase_b"]["before"]["previews"]["wrong_connection"]), "b_wc_after": pct(s["phase_b"]["after"]["previews"]["wrong_connection"]),
        "b_wc_ci": (f"{s['phase_b']['wrong_connection_previews']['lo'] * 100:+.1f} to {s['phase_b']['wrong_connection_previews']['hi'] * 100:+.1f} pts, 95% paired bootstrap"
                    + ("" if s["phase_b"]["wrong_connection_previews"]["hi"] < 0 else "; on its own that interval includes no change")),
        "aliases": (" and learned a customer's nickname (" + ", ".join(f"“{a}”" for a in s["mined"]["aliases"]) + ")") if s["mined"]["aliases"] else "",
        "stale_b": f"{s['graph_end_of_b']['v1']['stale']} → {s['graph_end_of_b']['shipped']['stale']}",
        "checker_failed": ", ".join(f"{k}: {v}" for k, v in sorted(res["checker"]["explanations"]["failed"].items())),
        "checker_redrafted": f"{res['checker']['explanations']['redrafted'] + res['checker']['previews']['redrafted']}",
        "checker_dropped": f"{res['checker']['explanations']['dropped'] + res['checker']['previews']['dropped']}",
        "checker_repaired": f"{res['checker']['explanations']['repaired_omission'] + res['checker']['previews']['repaired_omission']}",
        "reviews": f"{res['graph']['reviews']}",
        "designs_table": _designs_table(res), "routing_table": _routing_table(res), "methods_table": _methods_table(res),
        "ablations_table": _ablations_table(res), "gate_table": _gate_table(res), "claims_table": _claims_table(dev, held, claims),
        "example_alone": "\n".join(f"> {t}" for t in ex["designs"]["llm_only"]["text"]),
        "example_full": "\n".join(f"> {t}" for t in ex["designs"]["full"]["text"]),
        "example_alone_flags": ", ".join(k.replace("_", " ") for k in ("hallucination", "wrong_connection", "omission", "financial_context") if ex["designs"]["llm_only"][k]) or "none",
        "dev_full_clean": pct(dev["designs"]["full"]["clean_share"]),
    }
    text = (root / "docs" / "README.template.md").read_text()
    missing = set(re.findall(r"\{\{(\w+)\}\}", text)) - set(tokens)
    if missing:
        raise KeyError(f"README template tokens without values: {sorted(missing)}")
    for k, v in tokens.items():
        text = text.replace("{{" + k + "}}", v)
    (root / "README.md").write_text(text)
