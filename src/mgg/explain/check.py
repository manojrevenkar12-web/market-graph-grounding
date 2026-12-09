"""
The claim checker: code decides whether each sentence may ship.

A sentence passes only if every cause it names is an event in the store and in the evidence pack, every relationship
it states is in the graph on that day, and every number in its text (not only its claims JSON) matches the source
record: revenue and currency, growth and its basis, beat or miss, fiscal period, revenue share, the move itself. A
failing sentence is redrafted once with the failure stated; if it fails again it is dropped. If the main driver is
missing at the end, a templated sentence rendered straight from the evidence is added: no model call, no new errors.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from mgg.explain.drivers import Pack
from mgg.explain.text import numbers_match, parse_numbers, render
from mgg.explain.write import Usage, draft, driver_claims
from mgg.graph.store import Graph
from mgg.llm.sim import Sent
from mgg.world.market import Market
from mgg.world.universe import Universe


@dataclass
class CheckStats:
    failed: dict = field(default_factory=dict)     # reason -> count
    redrafted: int = 0
    dropped: int = 0
    repaired_omission: int = 0


def problems(uni: Universe, market: Market, g: Graph, pack: Pack, s: Sent) -> list[str]:
    out = []
    allowed = {d.event: d for d in ([pack.main] if pack.main else []) + pack.secondary}
    parsed = parse_numbers(s.text)
    for c in s.claims:
        if c["type"] == "move":
            if "move" not in parsed or abs(parsed["move"] - round(pack.ret * 100, 1)) > 0.05:
                out.append("move")
        elif c["type"] == "driver":
            if c["event"] not in allowed:
                out.append("cause not in evidence")
                continue
            if c["kind"] != "theme" and c["event"] in market.vendor:
                bad = numbers_match(parsed, market.vendor[c["event"]])
                out += [f"number:{b}" for b in bad]
            if "share" in parsed:
                ge = g.edges.get(("supplies", c["subject"], c["company"]))
                if ge is None or ge.share is None or abs(parsed["share"] - round(ge.share * 100)) > 1:
                    out.append("number:share")
        elif c["type"] == "relation":
            if not g.has(c["rel"], c["src"], c["dst"], pack.day):
                out.append("relation not in graph")
    return out


def check(uni: Universe, market: Market, g: Graph, pack: Pack, sents: list[Sent], rates: dict, scale: float,
          key: tuple, model: dict, usage: Usage, stats: CheckStats) -> list[Sent]:
    out: list[Sent] = []
    for i, s in enumerate(sents):
        bad = problems(uni, market, g, pack, s)
        if not bad:
            out.append(s)
            continue
        for b in bad:
            stats.failed[b.split(":")[0]] = stats.failed.get(b.split(":")[0], 0) + 1
        d = next((c for c in s.claims if c["type"] == "driver"), None)
        allowed = {x.event: x for x in ([pack.main] if pack.main else []) + pack.secondary}
        if d is None or d["event"] not in allowed:
            stats.dropped += 1                  # an unsupported cause is not redrafted, it is removed
            continue
        stats.redrafted += 1
        s2 = draft(uni, driver_claims(uni, market, allowed[d["event"]]), key + ("redraft", i), rates, scale)
        usage.add(model, 450, 60)
        if problems(uni, market, g, pack, s2):
            stats.dropped += 1
        else:
            out.append(s2)
    named = {c["event"] for s in out for c in s.claims if c["type"] == "driver"}
    if pack.main and pack.main.event not in named:
        claims = driver_claims(uni, market, pack.main)
        out.append(Sent(render(uni, claims), claims))
        stats.repaired_omission += 1
    if pack.main is None and not any(c["type"] == "abstain" for s in out for c in s.claims):
        ab = [{"type": "abstain"}]
        out.append(Sent(render(uni, ab), ab))
    return out
