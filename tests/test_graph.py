from mgg.graph.store import GEdge, verify_all
from mgg.study.common import Builder, extract_docs, graph_quality, label_and_fit


def test_edge_lives_between_assert_and_end():
    e = GEdge("supplies", "A", "B", status="accepted", asserts=[(-50, "s1"), (10, "s3")], ends=[(5, "s2")])
    assert not e.live(-60) and e.live(0) and not e.live(6) and e.live(10)
    e.status = "rejected"
    assert not e.live(0)


def test_verified_graph_beats_raw_and_reviews_are_remembered(small_world):
    w = small_world
    cands, usage = extract_docs(w, w.docs)
    assert usage.calls == len(w.docs)
    scorer = label_and_fit(w, verify_all(w.uni, w.docs, cands, w.lex))
    bv, br = Builder(w, cands, scorer), Builder(w, cands, mode="raw")
    qv, qr = graph_quality(w, bv.final()), graph_quality(w, br.final())
    assert qv["precision"] > qr["precision"] + 0.3
    assert qv["recall"] >= qr["recall"] - 0.05
    n = len(bv.memo)
    bv.at(w.uni.days - 1)
    assert len(bv.memo) == n             # same day again: no new reviews


def test_self_consistency_costs_three_calls_per_doc(small_world):
    _, u3 = extract_docs(small_world, small_world.docs[:10], method="sc3")
    assert u3.calls == 30
