from mgg.study.common import Run
from mgg.study.stream import gate, mine_cues


def test_mined_cue_never_matches_a_guarded_sentence(small_world):
    examples = ["We wound down our contract with Foo in the quarter.", "We wound down our contract with Bar in the quarter."]
    guard = ["Shipments of chips to Baz grew in the quarter.", "We supply chips to Qux, which accounted for 12% of revenue."]
    cues = mine_cues(small_world, examples, guard, {"min_cases": 2, "ngram": [2, 3]})
    assert cues and all(c not in g.lower() for c in cues for g in guard)
    assert all(any(c in e.lower() for c in cues) for e in examples)


def test_gate_blocks_a_rise_and_ships_no_change():
    base = Run([{"hallucination": False, "wrong_connection": False, "omission": False, "financial_context": False, "clean": True}] * 200, None, 0)
    worse = Run([{**r, "omission": i % 10 == 0, "clean": i % 10 != 0} for i, r in enumerate(base.records)], None, 0)
    assert gate([base], [base], 0.01, 500, 1)["ship"]
    assert not gate([base], [worse], 0.01, 500, 1)["ship"]
