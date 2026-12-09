import pytest

from mgg.explain.drivers import MarketIndex
from mgg.graph.verify import Lexicon
from mgg.llm.sim import memory_graph
from mgg.study.common import World, load
from mgg.world.docs import build_docs
from mgg.world.market import simulate
from mgg.world.universe import build


@pytest.fixture(scope="session")
def small_world() -> World:
    w = load("world")
    uni = build(11, 120, 40, 12, 0.15, 0.16, 0.08)
    market = simulate(uni, w["market"])
    docs = build_docs(uni, market.earnings_day, market.releases)
    models = load("models")
    return World("test", uni, market, docs, MarketIndex(market), models, load("policy"),
                 Lexicon.from_config(load("verifier")), memory_graph(uni, models["memory"]))
