from mgg.graph.verify import AliasTable, verify_doc
from mgg.llm.sim import Cand
from mgg.world.docs import Doc, Sentence


def _one(w, text, src, dst, status="current", issuer=None):
    issuer = issuer or src
    d = Doc("D-t", issuer, "call", 0, [Sentence("D-t#0", text, "x")])
    c = Cand("D-t#0", "D-t", 0, "supplies", src, dst, status, 0.9)
    return verify_doc(w.uni, d, [c], w.lex, AliasTable(w.uni, {}))[0]


def _pair(w):
    e = w.uni.edges[0]
    return e.src, e.dst, w.uni.companies[e.dst].name


def test_denials_talks_and_rivals_are_rejected(small_world):
    s, d, name = _pair(small_world)
    assert _one(small_world, f"Contrary to press reports, {name} is not a customer.", s, d).verdict == "reject"
    assert _one(small_world, f"We are in early discussions with {name} about a potential supply agreement.", s, d).verdict == "reject"
    assert _one(small_world, f"We compete with {name} in chips.", s, d).reason == "competitor mention"


def test_direction_is_repaired_from_the_sentence(small_world):
    s, d, name = _pair(small_world)
    ch = _one(small_world, f"We supply chips to {name}, which accounted for 20% of revenue.", d, s, issuer=s)
    assert (ch.src, ch.dst) == (s, d) and ch.repaired and ch.verdict == "accept"


def test_partnership_has_no_direction_so_it_is_unsure(small_world):
    s, d, name = _pair(small_world)
    assert _one(small_world, f"We continued our partnership with {name}.", s, d).verdict == "unsure"


def test_end_needs_a_known_cue(small_world):
    s, d, name = _pair(small_world)
    assert _one(small_world, f"Our supply agreement with {name} ended during the quarter.", s, d).status == "ended"
    ch = _one(small_world, f"We wound down our contract with {name} in the quarter.", s, d, status="ended")
    assert ch.verdict == "unsure"
    lex2 = small_world.lex.with_additions(end=["wound down"])
    doc = Doc("D-t", s, "call", 0, [Sentence("D-t#0", f"We wound down our contract with {name} in the quarter.", "x")])
    c = Cand("D-t#0", "D-t", 0, "supplies", s, d, "ended", 0.9)
    assert verify_doc(small_world.uni, doc, [c], lex2, AliasTable(small_world.uni, {}))[0].status == "ended"


def test_namesake_resolved_by_industry_structure(small_world):
    uni = small_world.uni
    from mgg.world.universe import SUPPLIES_TO
    for stem, ids in uni.by_stem().items():
        if len(ids) != 2:
            continue
        a, b = ids
        sup = [x for x, c in uni.companies.items() if uni.companies[a].sector in SUPPLIES_TO[c.sector]
               and uni.companies[b].sector not in SUPPLIES_TO[c.sector]]
        if not sup:
            continue
        ch = _one(small_world, f"We supply parts to {stem}, which accounted for 12% of revenue.", sup[0], b, issuer=sup[0])
        assert ch.dst == a and ch.verdict == "accept"     # the model picked the namesake; the sentence's industry settles it
        return
    raise AssertionError("no namesake pair to test")


def test_unknown_nickname_is_not_resolved(small_world):
    c = next(c for c in small_world.uni.companies.values() if c.street)
    s = next(e.src for e in small_world.uni.edges if e.dst == c.id) if any(e.dst == c.id for e in small_world.uni.edges) else small_world.uni.edges[0].src
    ch = _one(small_world, f"Sales to {c.street} represented 15% of total revenue.", s, c.id)
    assert ch.verdict == "reject"
