from mgg.explain.check import CheckStats, check
from mgg.explain.drivers import Driver, Pack
from mgg.explain.text import render
from mgg.explain.write import Usage, driver_claims
from mgg.graph.store import GEdge, Graph
from mgg.llm.sim import Sent


def _setup(w):
    e = next(ev for ev in w.market.earnings.values())
    sup = next(x.src for x in w.uni.edges if x.dst == e.company) if any(x.dst == e.company for x in w.uni.edges) else None
    if sup is None:
        e = next(ev for ev in w.market.earnings.values() if any(x.dst == ev.company for x in w.uni.edges))
        sup = next(x.src for x in w.uni.edges if x.dst == e.company)
    ge = GEdge("supplies", sup, e.company, share=0.2, status="accepted", asserts=[(-100, "s")])
    g = Graph({ge.key: ge})
    d = Driver("cust", e.id, e.company, sup, 0.2 * e.surprise, 0.2, 0.05)
    pack = Pack(sup, e.day, 0.05, 0.05, d, [])
    return g, pack, d


def _run(w, g, pack, sents):
    stats = CheckStats()
    tier = w.models["tiers"]["balanced"]
    rates = dict(w.models["writing"], wrong_connection=0.0, financial_context=0.0)
    out = check(w.uni, w.market, g, pack, sents, rates, 1.0, ("t",), tier, Usage(), stats)
    return out, stats


def test_clean_sentence_passes_untouched(small_world):
    g, pack, d = _setup(small_world)
    claims = driver_claims(small_world.uni, small_world.market, d)
    out, stats = _run(small_world, g, pack, [Sent(render(small_world.uni, claims), claims)])
    assert len(out) == 1 and not stats.failed


def test_invented_cause_is_dropped_and_omission_repaired(small_world):
    g, pack, d = _setup(small_world)
    fake = [{"type": "driver", "kind": "unsourced", "event": "UNSOURCED", "company": d.subject, "subject": d.subject, "label": "an analyst upgrade"}]
    out, stats = _run(small_world, g, pack, [Sent(render(small_world.uni, fake), fake)])
    assert stats.dropped == 1 and stats.repaired_omission == 1
    assert any(c.get("event") == d.event for s in out for c in s.claims)


def test_number_wrong_only_in_text_is_caught(small_world):
    g, pack, d = _setup(small_world)
    claims = driver_claims(small_world.uni, small_world.market, d)
    text = render(small_world.uni, claims).replace("year on year", "quarter on quarter")
    out, stats = _run(small_world, g, pack, [Sent(text, claims)])
    assert stats.failed.get("number") == 1
    assert all("quarter on quarter" not in s.text for s in out)


def test_relation_not_in_graph_is_caught(small_world):
    g, pack, d = _setup(small_world)
    claims = driver_claims(small_world.uni, small_world.market, d)
    rel = next(c for c in claims if c["type"] == "relation")
    rel["src"], rel["dst"] = rel["dst"], rel["src"]
    _, stats = _run(small_world, g, pack, [Sent(render(small_world.uni, claims), claims)])
    assert stats.failed.get("relation not in graph") == 1
