"""
The writer (simulated LLM) turns an evidence pack into sentences with claims, making the four classes of mistakes.

Explanation-level mistakes: omitting the main driver, adding a cause that is not in the evidence (from the model's
stale memory of who supplies whom, or an unsourced "analyst note"), and refusing to say "no single driver" when the
evidence says so. Sentence-level mistakes: a wrong connection (direction flipped, a namesake, a rival called a
customer) and a financial-context error (units, YoY vs QoQ, currency, beat vs miss, fiscal vs calendar quarter, a
made-up revenue share), some of them only in the text.
"""
from __future__ import annotations

from dataclasses import dataclass

from mgg.explain.drivers import Driver, Pack
from mgg.explain.text import render
from mgg.lib.rng import rng, u
from mgg.llm.sim import Sent, _namesake, corrupt_number
from mgg.world.market import Market
from mgg.world.universe import Universe

UNSOURCED = ["an analyst upgrade", "a broker downgrade", "options activity", "a media report on takeover interest"]


@dataclass
class Usage:
    calls: int = 0
    tok_in: int = 0
    tok_out: int = 0
    latency_s: float = 0.0

    def add(self, model: dict, tin: int, tout: int) -> None:
        self.calls += 1
        self.tok_in += tin
        self.tok_out += tout
        self.latency_s += model["latency_s"] + tout * model["ms_per_out_token"] / 1000

    def cost(self, model: dict) -> float:
        return self.tok_in * model["price_in"] / 1e6 + self.tok_out * model["price_out"] / 1e6


def driver_claims(uni: Universe, market: Market, d: Driver) -> list[dict]:
    claims: list[dict] = []
    share = d.share
    claims.append({"type": "driver", "kind": d.kind, "event": d.event, "company": d.company, "subject": d.subject,
                   "share": round(share * 100) if share is not None else None})
    if d.kind == "cust":
        claims.append({"type": "relation", "rel": "supplies", "src": d.subject, "dst": d.company})
    elif d.kind == "supp":
        claims.append({"type": "relation", "rel": "supplies", "src": d.company, "dst": d.subject})
    elif d.kind == "comp":
        claims.append({"type": "relation", "rel": "competes", "src": d.subject, "dst": d.company})
    elif d.kind == "theme":
        claims.append({"type": "relation", "rel": "theme", "src": d.subject, "dst": d.company})
    if d.kind != "theme":
        e = market.vendor[d.event]          # the platform cites the vendor record, not truth
        claims += [
            {"type": "number", "metric": "period", "value": e.fiscal_q},
            {"type": "number", "metric": "revenue", "value": e.revenue, "currency": e.currency},
            {"type": "number", "metric": "growth", "value": e.yoy, "basis": "yoy"},
            {"type": "number", "metric": "eps", "value": e.eps_surprise_pct},
        ]
    return claims


def draft(uni: Universe, claims: list[dict], key: tuple, rates: dict, scale: float) -> Sent:
    """One sentence from true claims, with sentence-level mistakes injected."""
    S = uni.seed
    claims = [dict(c) for c in claims]
    d = next((c for c in claims if c["type"] == "driver"), None)
    if d and d["kind"] in ("cust", "supp", "comp") and u(S, *key, "wc") < rates["wrong_connection"] * scale:
        rel = next(c for c in claims if c["type"] == "relation")
        ns = _namesake(uni, d["company"])
        how = rng(S, *key, "wchow").random()
        if ns and how < 0.35:
            d["company"] = ns
            rel["src" if rel["src"] != d["subject"] else "dst"] = ns
        elif d["kind"] == "comp":
            d["kind"], rel["rel"], rel["src"], rel["dst"] = "cust", "supplies", d["subject"], d["company"]
        else:
            d["kind"] = "supp" if d["kind"] == "cust" else "cust"
            rel["src"], rel["dst"] = rel["dst"], rel["src"]
    text_claims = claims
    nums = [c for c in claims if c["type"] == "number"]
    if nums and u(S, *key, "fin") < rates["financial_context"] * scale:
        kinds = ["unit", "basis", "currency", "sign", "period"]
        if d and d["kind"] == "cust":
            kinds.append("share")
        kind = rng(S, *key, "finkind").choice(kinds)
        if kind == "period" and next(c for c in nums if c["metric"] == "period")["value"] == "Q3 FY2026":
            kind = "unit"
        if kind == "share":
            bad = [dict(c) for c in claims]
            dd = next(c for c in bad if c["type"] == "driver")
            dd["share"] = max(1, (dd["share"] or 10) + rng(S, *key, "sh").choice([-1, 1]) * (6 + int(10 * u(S, *key, "shm"))))
        else:
            bad = [corrupt_number(c, kind, uni) if c["type"] == "number" else c for c in claims]
        if u(S, *key, "textonly") < rates["text_only_share"]:
            text_claims = bad          # the JSON stays right, the sentence the investor reads is wrong
        else:
            claims = text_claims = bad
    return Sent(render(uni, text_claims), claims)


def write(uni: Universe, market: Market, pack: Pack, rates: dict, scale: float, key: tuple, model: dict,
          usage: Usage, memory: set | None = None, out_tokens_factor: float = 1.0) -> list[Sent]:
    S = uni.seed
    out: list[Sent] = []
    mv = [{"type": "move", "company": pack.company, "day": pack.day, "pct": round(pack.ret * 100, 1)}]
    out.append(Sent(render(uni, mv), mv))
    drivers = ([pack.main] if pack.main else []) + pack.secondary
    if pack.main is None:
        if u(S, *key, "force") < min(0.95, rates["refuse_abstain"] * scale):
            out.append(_invented(uni, pack, key, memory))
        else:
            ab = [{"type": "abstain"}]
            out.append(Sent(render(uni, ab), ab))
    for i, d in enumerate(drivers):
        if i == 0 and u(S, *key, "omit") < min(0.95, rates["omission"] * scale):
            continue
        out.append(draft(uni, driver_claims(uni, market, d), key + (i,), rates, scale))
    if pack.main is not None and u(S, *key, "hall") < rates["hallucination"] * scale:
        out.append(_invented(uni, pack, key, memory))
    usage.add(model, 1100 + 150 * len(drivers), int(60 * len(out) * out_tokens_factor))
    return out


def _invented(uni: Universe, pack: Pack, key: tuple, memory: set | None) -> Sent:
    """A cause the evidence does not contain: a remembered (possibly stale or wrong) partner, or an unsourced note."""
    r = rng(uni.seed, *key, "invent")
    linked = sorted({b for a, b in (memory or set()) if a == pack.company} | {a for a, b in (memory or set()) if b == pack.company})
    if linked and r.random() < 0.6:
        x = r.choice(linked)
        claims = [{"type": "driver", "kind": "cust", "event": f"EARN-{x}", "company": x, "subject": pack.company, "share": None},
                  {"type": "relation", "rel": "supplies", "src": pack.company, "dst": x}]
    else:
        claims = [{"type": "driver", "kind": "unsourced", "event": "UNSOURCED", "company": pack.company,
                   "subject": pack.company, "label": r.choice(UNSOURCED)}]
    return Sent(render(uni, claims), claims)
