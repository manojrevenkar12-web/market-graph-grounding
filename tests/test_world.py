from collections import Counter

from mgg.world.universe import SUPPLIES_TO, build


def test_universe_is_deterministic_and_has_traps():
    a, b = build(3, 80, 30, 8, 0.2, 0.2, 0.1), build(3, 80, 30, 8, 0.2, 0.2, 0.1)
    assert [c.name for c in a.companies.values()] == [c.name for c in b.companies.values()]
    assert sum(len(v) > 1 for v in a.by_stem().values()) == 8          # namesakes
    assert len({c.ticker for c in a.companies.values()}) == 80           # tickers unique
    for e in a.edges:                                                   # links follow industry structure
        assert a.companies[e.dst].sector in SUPPLIES_TO[a.companies[e.src].sector]


def test_documents_contain_every_trap(small_world):
    kinds = Counter(s.kind for d in small_world.docs for s in d.sentences)
    for k in ("pos_cust", "pos_supp", "partner", "end", "neg", "hyp", "comp", "theme", "fact", "filler"):
        assert kinds[k] > 0, k
    assert any(d.kind == "notice" for d in small_world.docs)
    forms = Counter(s.mention for d in small_world.docs for s in d.sentences if s.mention)
    assert forms["street"] > 0 and forms["stem"] > 0


def test_moves_have_known_causes(small_world):
    m = small_world.market
    assert m.moves
    for mv in m.moves:
        assert abs(sum(mv.parts.values()) - mv.abnormal) < 1e-4
        if mv.driver != "none":
            assert mv.driver in mv.parts and abs(mv.parts[mv.driver]) >= 0.5 * abs(mv.abnormal) - 1e-9
