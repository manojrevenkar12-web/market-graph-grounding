from mgg.explain.text import numbers_match, parse_numbers
from mgg.world.market import Earnings, money


def _e(**kw):
    base = dict(id="E", company="C", day=1, surprise=1.0, eps_surprise_pct=8.0, revenue=12400.0, currency="USD",
                yoy=14, qoq=3, fiscal_q="Q1 FY2027", guidance="raised")
    base.update(kw)
    return Earnings(**base)


def test_money_round_trips_including_yen():
    for v, cur in ((12400.0, "USD"), (840.0, "EUR"), (1_250_000.0, "JPY"), (450_000.0, "JPY")):
        text = f"reported Q1 FY2027 revenue of {money(v, cur)}, up 5% year on year"
        got, gc = parse_numbers(text)["revenue"]
        assert gc == cur and abs(got - v) / v < 0.06, (text, got)


def test_each_financial_context_error_is_caught():
    e = _e()
    ok = "X reported Q1 FY2027 revenue of $12.4 billion, up 14% year on year, and EPS beat consensus by 8%."
    assert numbers_match(parse_numbers(ok), e) == []
    bad = {
        "revenue": ok.replace("$12.4 billion", "$12 million"),
        "growth": ok.replace("year on year", "quarter on quarter"),
        "eps": ok.replace("beat", "missed"),
        "period": ok.replace("Q1 FY2027", "Q3 2026"),
    }
    for want, text in bad.items():
        assert want in numbers_match(parse_numbers(text), e), want
    assert "revenue" in numbers_match(parse_numbers(ok.replace("$", "€")), e)
