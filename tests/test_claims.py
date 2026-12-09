from mgg.evals.claims import evaluate


def test_claim_arithmetic():
    res = {"designs": {"full": {"clean_share": 0.9}, "llm_only": {"clean_share": 0.4}}, "routing": {"x": {"cost_per_1k": 2.0}}}
    rs = evaluate(res, [
        {"id": "a", "check": "designs.full.clean_share - designs.llm_only.clean_share >= 0.25"},
        {"id": "b", "check": "routing.x.cost_per_1k <= 0.5 * 4"},
        {"id": "c", "check": "designs.full.clean_share < 0.5"},
    ])
    assert [r["holds"] for r in rs] == [True, True, False]
