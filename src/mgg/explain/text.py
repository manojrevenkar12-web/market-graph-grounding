"""
Rendering and reading explanation sentences.

The writer emits sentences with structured claims; the text the investor reads is rendered from claims. The parser
reads numbers back out of the text, because a number that is wrong only in the text is still wrong for the reader.
The claim checker and the evaluation both use this parser on the text, never only the claims.
"""
from __future__ import annotations

import re

from mgg.world.market import CUR, money
from mgg.world.universe import THEMES, Universe

SYM2CUR = {v: k for k, v in CUR.items()}


def name(uni: Universe, cid: str) -> str:
    c = uni.companies[cid]
    return f"{c.name} ({c.ticker})"


def render(uni: Universe, claims: list[dict]) -> str:
    """Text for one sentence from its claims."""
    kinds = {c["type"] for c in claims}
    if "move" in kinds:
        m = next(c for c in claims if c["type"] == "move")
        return f"{name(uni, m['company'])} {'rose' if m['pct'] >= 0 else 'fell'} {abs(m['pct']):.1f}% on day {m['day']}."
    if "abstain" in kinds:
        return "No single company-specific driver stands out in the sources we cover; the move may reflect news outside them."
    d = next((c for c in claims if c["type"] == "driver"), None)
    rel = next((c for c in claims if c["type"] == "relation"), None)
    nums = {c["metric"]: c for c in claims if c["type"] == "number"}
    if d is None:
        return ""
    if d.get("kind") == "theme":
        th = THEMES[rel["dst"]]["name"] if rel else "a market theme"
        return f"{name(uni, d['subject'])} is exposed to {th}, which moved sharply on the day."
    if d.get("kind") == "unsourced":
        return f"Traders also pointed to {d.get('label', 'an analyst note')}."
    subj = d["company"]
    lead = {
        "own": f"The move followed its own results: {name(uni, subj)}",
        "cust": (f"{name(uni, subj)}, a customer that accounts for about {d['share']:.0f}% of {name(uni, d['subject'])}'s revenue,"
                 if d.get("share") is not None else f"{name(uni, subj)}, a customer of {name(uni, d['subject'])},"),
        "supp": f"{name(uni, subj)}, a key supplier to {name(uni, d['subject'])},",
        "comp": f"Rival {name(uni, subj)}",
    }[d["kind"]]
    if not nums:
        return f"{lead} reported results on the day."
    per = nums.get("period", {}).get("value", "the quarter")
    rev = nums.get("revenue")
    gr = nums.get("growth")
    eps = nums.get("eps")
    parts = [f"{lead} reported {per} revenue of {money(rev['value'], rev['currency'])}" if rev else f"{lead} reported {per} results"]
    if gr:
        word = "up" if gr["value"] >= 0 else "down"
        parts.append(f"{word} {abs(gr['value']):.0f}% {'year on year' if gr['basis'] == 'yoy' else 'quarter on quarter'}")
    text = ", ".join(parts)
    if eps:
        text += f", and EPS {'beat' if eps['value'] >= 0 else 'missed'} consensus by {abs(eps['value']):.0f}%"
    return text + "."


_MONEY = re.compile(r"([$€£¥])([\d.]+) (million|billion|trillion)")
_GROWTH = re.compile(r"\b(up|down) (\d+)% (year on year|quarter on quarter)")
_EPS = re.compile(r"EPS (beat|missed) consensus by (\d+)%")
_PERIOD = re.compile(r"reported (Q\d FY\d{4}|Q\d \d{4})")
_SHARE = re.compile(r"accounts for about (\d+)% of")
_MOVE = re.compile(r"\b(rose|fell) ([\d.]+)% on day")


def parse_numbers(text: str) -> dict:
    out: dict = {}
    m = _MONEY.search(text)
    if m:
        cur = SYM2CUR[m.group(1)]
        out["revenue"] = (float(m.group(2)) * {"million": 1, "billion": 1000, "trillion": 1_000_000}[m.group(3)], cur)
    m = _GROWTH.search(text)
    if m:
        out["growth"] = ((1 if m.group(1) == "up" else -1) * int(m.group(2)), "yoy" if m.group(3) == "year on year" else "qoq")
    m = _EPS.search(text)
    if m:
        out["eps"] = (1 if m.group(1) == "beat" else -1) * int(m.group(2))
    m = _PERIOD.search(text)
    if m:
        out["period"] = m.group(1)
    m = _SHARE.search(text)
    if m:
        out["share"] = int(m.group(1))
    m = _MOVE.search(text)
    if m:
        out["move"] = (1 if m.group(1) == "rose" else -1) * float(m.group(2))
    return out


def numbers_match(parsed: dict, ev, rel_tol: float = 0.06) -> list[str]:
    """Which parsed numbers disagree with the source event (an Earnings record)."""
    bad = []
    if "revenue" in parsed:
        v, cur = parsed["revenue"]
        if cur != ev.currency or abs(v - ev.revenue) > rel_tol * ev.revenue:
            bad.append("revenue")
    if "growth" in parsed:
        v, basis = parsed["growth"]
        if basis != "yoy" or abs(v - ev.yoy) > 0.5:
            bad.append("growth")
    if "eps" in parsed:
        if (parsed["eps"] >= 0) != (ev.eps_surprise_pct >= 0) or abs(abs(parsed["eps"]) - abs(round(ev.eps_surprise_pct))) > 0.5:
            bad.append("eps")
    if "period" in parsed and parsed["period"] != ev.fiscal_q:
        bad.append("period")
    return bad
