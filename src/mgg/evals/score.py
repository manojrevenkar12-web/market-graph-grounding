"""
Scoring an explanation against truth, in the four error classes the product is judged on.

hallucination      a named cause that is not a real event, or a real event that did not drive the move (its true
                   share of the abnormal move is below the causal floor)
wrong_connection   a stated relationship that is false on that day: direction, namesake, a rival called a customer,
                   a customer that had already left
omission           the move had a single driver and the explanation does not name it
financial_context  a number the reader sees that disagrees with the source: revenue, currency, growth and its basis,
                   beat/miss, fiscal period, revenue share, the move itself

`clean` means none of the four. `driver_correct` means the first-named cause (or "no single driver") matches truth.
"""
from __future__ import annotations

from mgg.explain.text import numbers_match, parse_numbers
from mgg.llm.sim import Sent
from mgg.world.market import Market, Move
from mgg.world.universe import Universe

CLASSES = ["hallucination", "wrong_connection", "omission", "financial_context"]


def _true_relation(uni: Universe, c: dict, day: int) -> bool:
    if c["rel"] == "supplies":
        return any(e.src == c["src"] and e.dst == c["dst"] and e.live(day) for e in uni.edges)
    if c["rel"] == "competes":
        return c["dst"] in uni.companies[c["src"]].competitors
    return uni.companies[c["src"]].theme_exp.get(c["dst"], 0) != 0


def score(uni: Universe, market: Market, move: Move, sents: list[Sent], floor: float) -> dict:
    a = move.abnormal
    flags = dict.fromkeys(CLASSES, False)
    shock_ids = {s.id for s in market.shocks}
    named: list[str] = []
    abstained = False
    for s in sents:
        parsed = parse_numbers(s.text)
        for c in s.claims:
            if c["type"] == "abstain":
                abstained = True
            elif c["type"] == "move":
                if "move" not in parsed or abs(parsed["move"] - round(move.ret * 100, 1)) > 0.05:
                    flags["financial_context"] = True
            elif c["type"] == "relation":
                if not _true_relation(uni, c, move.day):
                    flags["wrong_connection"] = True
            elif c["type"] == "driver":
                ev = c["event"]
                named.append(ev)
                if ev not in market.earnings and ev not in shock_ids:
                    flags["hallucination"] = True
                    continue
                contrib = sum(v for p, v in move.parts.items() if ev in p.split(":"))
                if abs(contrib) < floor * abs(a) or contrib * a < 0:
                    flags["hallucination"] = True
                if ev in market.earnings and c["kind"] != "theme":
                    if numbers_match(parsed, market.earnings[ev]):
                        flags["financial_context"] = True
                    if "share" in parsed:
                        true = [e for e in uni.edges if e.src == c["subject"] and e.dst == c["company"]]
                        if not true or abs(parsed["share"] - round(true[0].share * 100)) > 1:
                            flags["financial_context"] = True
    truth_event = move.driver.split(":")[1] if move.driver != "none" else None
    if truth_event and truth_event not in named:
        flags["omission"] = True
    first = named[0] if named else None
    if truth_event is None:
        correct = first is None and abstained
    else:
        correct = first == truth_event
    return {**flags, "clean": not any(flags.values()), "driver_correct": correct, "truth_none": truth_event is None}
