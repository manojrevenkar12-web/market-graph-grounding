from mgg.explain.drivers import fit_sensitivities
from mgg.graph.store import verify_all
from mgg.study.common import Builder, explain, extract_docs, label_and_fit, previews, summarise


def test_full_system_beats_the_model_alone(small_world):
    w = small_world
    cands, _ = extract_docs(w, w.docs)
    scorer = label_and_fit(w, verify_all(w.uni, w.docs, cands, w.lex))
    b = Builder(w, cands, scorer)
    sens = fit_sensitivities(w.uni, w.market, b.at)
    assert sens["own"] > 0 and sens["cust"] > 0
    full = summarise(explain(w, "full", b, sens))
    alone = summarise(explain(w, "llm_only", None, sens))
    assert full["clean_share"] > alone["clean_share"] + 0.2
    assert full["hallucination"] < alone["hallucination"]
    pf = summarise(previews(w, "full", b))
    pr = summarise(previews(w, "graph_raw", Builder(w, cands, mode="raw")))
    assert pf["wrong_connection"] < pr["wrong_connection"]


def test_same_luck_every_run(small_world):
    w = small_world
    a = summarise(explain(w, "llm_only", None, {"own": 0.035, "cust": 0.13, "supp": 0.005, "comp": -0.008, "theme": 0.6}))
    b = summarise(explain(w, "llm_only", None, {"own": 0.035, "cust": 0.13, "supp": 0.005, "comp": -0.008, "theme": 0.6}))
    assert a == b
