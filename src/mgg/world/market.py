"""
Daily returns with known causes.

Each company reports once inside the window. A company's abnormal return on a day is the sum of named parts: its own
earnings surprise, its customers' surprises weighted by their revenue share (the supply-chain spillover the knowledge
graph exists to explain), suppliers' and competitors' surprises, theme shocks times exposure, unreported news (a
cause no data source covers) and noise. The truth for a large move is the part that made it, or "none" when no single
part explains at least half of it. The event store (what the platform may cite) holds earnings and theme shocks only.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from mgg.lib.rng import rng, u
from mgg.world.universe import THEMES, Universe

CUR = {"USD": "$", "EUR": "€", "GBP": "£", "JPY": "¥"}


@dataclass
class Earnings:
    id: str
    company: str
    day: int
    surprise: float           # standardised EPS surprise
    eps_surprise_pct: float
    revenue: float            # in millions of the reporting currency
    currency: str
    yoy: float
    qoq: float
    fiscal_q: str             # e.g. "Q1 FY2027"
    guidance: str             # raised | cut | maintained


@dataclass
class ThemeShock:
    id: str
    theme: str
    day: int
    shock: float              # return of a fully exposed company


@dataclass
class Move:
    company: str
    day: int
    ret: float
    abnormal: float
    parts: dict = field(default_factory=dict)   # name -> contribution; names: own:E, cust:E:edge, supp:E:edge, comp:E, theme:T, news, noise
    driver: str = "none"                         # the part that made the move, or "none"


@dataclass
class Market:
    earnings: dict[str, Earnings]                # by id
    earnings_day: dict[str, int]                 # company -> day
    shocks: list[ThemeShock]
    market_ret: list[float]
    moves: list[Move]                            # large abnormal moves only
    releases: dict[str, list[str]]
    abn: dict = field(default_factory=dict)      # (company, day) -> abnormal return, every company-day
    vendor: dict = field(default_factory=dict)   # earnings id -> the record as the data vendor delivers it


def fiscal_quarter(fy_end: int) -> str:
    q = ((9 - fy_end - 1) % 12) // 3 + 1
    fy = 2026 if fy_end >= 9 else 2027
    return f"Q{q} FY{fy}"


def money(value_m: float, currency: str) -> str:
    sym = CUR[currency]
    if currency == "JPY":
        bn = value_m / 1000.0      # value_m is in millions of yen
        return f"{sym}{bn / 1000:.2f} trillion" if bn >= 1000 else f"{sym}{bn:.0f} billion"
    return f"{sym}{value_m / 1000:.1f} billion" if value_m >= 1000 else f"{sym}{value_m:.0f} million"


def release_text(e: Earnings) -> list[str]:
    beat = "beat" if e.eps_surprise_pct >= 0 else "missed"
    return [
        f"Revenue for {e.fiscal_q} was {money(e.revenue, e.currency)}, up {e.yoy:.0f}% year on year and {e.qoq:+.0f}% quarter on quarter."
        .replace("up -", "down "),
        f"Earnings per share {beat} consensus by {abs(e.eps_surprise_pct):.0f}%.",
        f"The company {e.guidance} its full-year guidance." if e.guidance != "maintained" else "Full-year guidance was maintained.",
    ]


def simulate(uni: Universe, cfg: dict) -> Market:
    D = uni.days
    earnings: dict[str, Earnings] = {}
    eday: dict[str, int] = {}
    releases: dict[str, list[str]] = {}
    for cid, c in uni.companies.items():
        day = 2 + int(u(uni.seed, cid, "eday") * (D - 4))
        s = max(-3.0, min(3.0, rng(uni.seed, cid, "surprise").gauss(0, 1)))
        rr = rng(uni.seed, cid, "facts")
        base = math.exp(rr.uniform(math.log(300), math.log(30_000)))
        rev = base * (150 if c.currency == "JPY" else 1)
        yoy = round(rr.gauss(6, 9) + 4 * s)
        qoq = round(rr.gauss(1.5, 4) + 1.5 * s)
        g = "raised" if s > 0.8 else "cut" if s < -0.8 else "maintained"
        e = Earnings(f"EARN-{cid}", cid, day, s, round(8 * s + rr.gauss(0, 1.5), 1), round(rev, 1), c.currency,
                     yoy, qoq, fiscal_quarter(c.fy_end), g)
        earnings[e.id] = e
        eday[cid] = day
        releases[cid] = release_text(e)
    shocks: list[ThemeShock] = []
    for th in THEMES:
        for d in range(D):
            if u(uni.seed, th, d, "shock") < cfg["theme_shock_rate"]:
                shocks.append(ThemeShock(f"THEME-{th}-{d}", th, d, round(rng(uni.seed, th, d).gauss(0, cfg["theme_shock_sd"]), 4)))
    mret = [rng(uni.seed, "mkt", d).gauss(0, cfg["market_sd"]) for d in range(D)]
    by_day: dict[int, list[Earnings]] = {}
    for e in earnings.values():
        by_day.setdefault(e.day, []).append(e)
    shocks_by_day: dict[int, list[ThemeShock]] = {}
    for s in shocks:
        shocks_by_day.setdefault(s.day, []).append(s)
    k = cfg["effects"]
    moves: list[Move] = []
    abn: dict = {}
    for d in range(D):
        live = uni.live_edges(d)
        reporters = {e.company: e for e in by_day.get(d, [])}
        for cid, c in uni.companies.items():
            parts: dict[str, float] = {}
            if cid in reporters:
                parts[f"own:{reporters[cid].id}"] = k["own"] * reporters[cid].surprise
            for ed in live:
                if ed.src == cid and ed.dst in reporters:          # my customer reported
                    parts[f"cust:{reporters[ed.dst].id}:{ed.id}"] = k["customer"] * ed.share * reporters[ed.dst].surprise
                if ed.dst == cid and ed.src in reporters:          # my supplier reported
                    parts[f"supp:{reporters[ed.src].id}:{ed.id}"] = k["supplier"] * reporters[ed.src].surprise
            for comp in c.competitors:
                if comp in reporters:
                    parts[f"comp:{reporters[comp].id}"] = -k["competitor"] * reporters[comp].surprise
            for s in shocks_by_day.get(d, []):
                w = c.theme_exp.get(s.theme, 0.0)
                if w:
                    parts[f"theme:{s.id}"] = w * s.shock
            if u(uni.seed, cid, d, "news") < cfg["news_rate"]:
                parts["news"] = rng(uni.seed, cid, d, "news").gauss(0, cfg["news_sd"])
            parts["noise"] = rng(uni.seed, cid, d, "noise").gauss(0, cfg["noise_sd"])
            a = sum(parts.values())
            abn[(cid, d)] = a
            if abs(a) < cfg["move_threshold"]:
                continue
            top = max(parts, key=lambda p: abs(parts[p]))
            driver = top if (parts[top] * a > 0 and abs(parts[top]) >= 0.5 * abs(a) and top not in ("news", "noise")) else "none"
            moves.append(Move(cid, d, round(a + c.beta * mret[d], 5), round(a, 5), {p: round(v, 5) for p, v in parts.items()}, driver))
    vendor = {}
    for eid, e in earnings.items():
        v = Earnings(**e.__dict__)
        x = u(uni.seed, eid, "vendor")
        if x < cfg["vendor_error_rate"] / 2:
            v.revenue = round(v.revenue * 1000 if v.revenue < 1000 else v.revenue / 1000, 1)   # scaled wrongly
        elif x < cfg["vendor_error_rate"]:
            v.fiscal_q = "Q3 2026"                                                              # calendar label
        vendor[eid] = v
    return Market(earnings, eday, shocks, mret, moves, releases, abn, vendor)
