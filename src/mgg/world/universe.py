"""
The simulated market universe and its truth.

Fictional listed companies in ten sectors, with the relationships an investor cares about: who supplies whom and
what share of the supplier's revenue that customer is, who competes with whom, and how exposed each company is to a
few market themes. Some supply relationships end or start during the study window. A few name stems are shared by
two companies in different sectors ("namesakes"), and some companies have a street name that the platform's alias
table does not know. Everything here is truth: the platform never reads it, only the evaluation does.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from mgg.lib.rng import rng, u

SECTORS: dict[str, dict] = {
    "semis": {"suffix": ["Semiconductor", "Microdevices", "Silicon"], "prod": ["chips", "wafers", "accelerators", "memory"]},
    "cloud": {"suffix": ["Cloud", "Networks", "Data Systems"], "prod": ["compute capacity", "hosting", "cloud services"]},
    "devices": {"suffix": ["Devices", "Electronics", "Computing"], "prod": ["handsets", "laptops", "servers"]},
    "autos": {"suffix": ["Motors", "Automotive", "Mobility"], "prod": ["vehicles", "drivetrains", "EV platforms"]},
    "materials": {"suffix": ["Materials", "Metals", "Chemicals"], "prod": ["copper", "lithium", "specialty chemicals"]},
    "industrials": {"suffix": ["Industries", "Engineering", "Freight"], "prod": ["turbines", "transformers", "machinery"]},
    "energy": {"suffix": ["Energy", "Power", "Utilities"], "prod": ["power", "natural gas", "electricity"]},
    "pharma": {"suffix": ["Therapeutics", "Pharma", "Biosciences"], "prod": ["biologics", "obesity drugs", "vaccines"]},
    "retail": {"suffix": ["Retail", "Stores", "Markets"], "prod": ["stores", "groceries", "e-commerce"]},
    "banks": {"suffix": ["Bank", "Financial", "Capital"], "prod": ["loans", "payments", "deposits"]},
}

# which sectors sell to which: the verifier knows this map too (it is public industry structure, not truth)
SUPPLIES_TO: dict[str, list[str]] = {
    "materials": ["semis", "autos", "industrials"],
    "semis": ["cloud", "devices", "autos"],
    "devices": ["retail", "cloud"],
    "energy": ["materials", "industrials", "cloud"],
    "industrials": ["energy", "autos"],
    "pharma": ["retail"],
    "cloud": ["banks", "retail"],
    "autos": [],
    "retail": [],
    "banks": [],
}

THEMES: dict[str, dict] = {
    "ai_datacenter": {"name": "AI data-centre spending", "exp": {"semis": 1.0, "cloud": 0.8, "energy": 0.5, "materials": 0.4, "devices": 0.3}},
    "ev": {"name": "electric-vehicle demand", "exp": {"autos": 1.0, "materials": 0.7, "semis": 0.3}},
    "glp1": {"name": "GLP-1 obesity drugs", "exp": {"pharma": 1.0, "retail": -0.3}},
    "tariffs": {"name": "new import tariffs", "exp": {"devices": -0.8, "autos": -0.7, "retail": -0.6, "materials": -0.3}},
    "rates": {"name": "interest-rate expectations", "exp": {"banks": 0.9, "retail": -0.3, "energy": -0.2}},
}

STEMS = [
    "Orion", "Helios", "Apex", "Vega", "Northwind", "Cobalt", "Meridian", "Atlas", "Lumen", "Sable", "Kestrel",
    "Halcyon", "Tidewater", "Ironwood", "Bluefin", "Corvid", "Granite", "Juniper", "Larkspur", "Quarry", "Redwood",
    "Solace", "Tamarind", "Umber", "Verdant", "Wren", "Zephyr", "Arbor", "Beacon", "Cinder", "Ember", "Glacier",
    "Harbor", "Indigo", "Jasper", "Keystone", "Marlow", "Nimbus", "Onyx", "Pinnacle", "Quill", "Ridgeline", "Summit",
    "Thorne", "Upland", "Vantage", "Westmere", "Yarrow", "Alder", "Brightwater", "Calder", "Driftwood", "Elmstead",
    "Fairhaven", "Greystone", "Hollis", "Ivory", "Kingsmere", "Lockwood", "Moorland", "Netherby", "Oakridge",
    "Pembroke", "Rookwood", "Silverton", "Thistle", "Valemont", "Whitcombe", "Ashgrove", "Blackthorn", "Copperfield",
    "Dunmore", "Eastwick", "Foxhall", "Galloway", "Hartwell", "Inglewood", "Larchmont", "Millbrook", "Norcross",
    "Ormond", "Penrose", "Radcliffe", "Stanmore", "Trevelyan", "Wexford", "Aldridge", "Bramwell", "Carrick", "Davenant",
    "Everly", "Fenwick", "Gilmour", "Hawthorne", "Kinsale", "Linwood", "Montague", "Northgate", "Pemberton", "Rowan",
    "Sheridan", "Tolland", "Winslow", "Ashby", "Bexley", "Chalmers", "Durward", "Elstree", "Farleigh", "Glenmore",
    "Hadley", "Kirkwood", "Lansdown", "Marston", "Newbury", "Oxley", "Prescott", "Rainford", "Selwyn", "Tunstall",
    "Waverley", "Yardley", "Amberley", "Bellamy", "Crowther", "Danforth", "Ellison", "Fairfax", "Grantley", "Hayward",
    "Ingram", "Kendrick", "Langley", "Mayfield", "Nesbitt", "Ostler", "Paxton", "Ramsey", "Stratton", "Thurlow",
]

NICKNAMES = ["Polaris", "Redstone", "Saffron", "Tarnway", "Umbra", "Vireo", "Wolfram", "Xenon", "Yewbank", "Zinnia",
             "Aurora", "Basalt", "Corona", "Dunlin", "Estuary", "Flintlock", "Garnet", "Heron", "Islay", "Jadeite",
             "Kittiwake", "Lodestar", "Mosaic", "Nightjar", "Obsidian", "Peregrine", "Quartzline", "Rosefinch"]

_ON = ["Br", "C", "D", "F", "G", "H", "K", "L", "M", "N", "P", "Qu", "R", "S", "T", "V", "W", "Z", "St", "Tr"]
_NU = ["a", "e", "i", "o", "u", "ar", "or", "el", "an", "en"]
_CO = ["dex", "vane", "lith", "mora", "ston", "vik", "rell", "tora", "brook", "wynn", "lex", "dara", "mont", "quist"]


def stems(n: int, seed: int) -> list[str]:
    """Hand-picked stems first, then invented ones (onset + nucleus + coda), all distinct and none a substring of a
    nickname, so no stem can be mistaken for another company's name."""
    out = list(STEMS)
    r = rng(seed, "stems")
    seen = set(out) | set(NICKNAMES)
    while len(out) < n:
        w = r.choice(_ON) + r.choice(_NU) + r.choice(_CO)
        if w not in seen:
            seen.add(w)
            out.append(w)
    return out


COUNTRIES = [("US", "USD", 0.55), ("DE", "EUR", 0.12), ("FR", "EUR", 0.08), ("UK", "GBP", 0.12), ("JP", "JPY", 0.13)]
FY_END = [(12, 0.65), (6, 0.15), (9, 0.10), (3, 0.10)]


@dataclass
class Company:
    id: str
    ticker: str
    name: str
    stem: str
    sector: str
    country: str
    currency: str
    fy_end: int
    beta: float
    street: str | None = None          # a nickname the docs use that the v1 alias table does not know
    theme_exp: dict = field(default_factory=dict)
    competitors: list = field(default_factory=list)


@dataclass
class Edge:
    """supplier -> customer; share is the customer's share of the supplier's revenue; [start, end) in trading days."""
    id: str
    src: str
    dst: str
    share: float
    start: int
    end: int

    def live(self, day: int) -> bool:
        return self.start <= day < self.end


@dataclass
class Universe:
    seed: int
    companies: dict[str, Company]
    edges: list[Edge]
    days: int

    def by_stem(self) -> dict[str, list[str]]:
        out: dict[str, list[str]] = {}
        for c in self.companies.values():
            out.setdefault(c.stem, []).append(c.id)
        return out

    def live_edges(self, day: int) -> list[Edge]:
        return [e for e in self.edges if e.live(day)]


def _pick(r, table):
    x, acc = r.random(), 0.0
    for *val, w in table:
        acc += w
        if x < acc:
            return val if len(val) > 1 else val[0]
    return table[-1][:-1] if len(table[-1]) > 2 else table[-1][0]


def build(seed: int, n: int, days: int, namesake_pairs: int, street_share: float, edge_end_share: float,
          edge_new_share: float) -> Universe:
    r = rng(seed, "universe")
    sectors = list(SECTORS)
    pool = stems(n, 1)
    r.shuffle(pool)
    stems_ = pool
    n_unique = n - namesake_pairs
    plan: list[tuple[str, str]] = []
    for i in range(n_unique):
        plan.append((stems_[i], sectors[i % len(sectors)]))
    # namesakes: reuse a stem in a different sector
    for j in range(namesake_pairs):
        stem, sec = plan[j * 3]
        other = sectors[(sectors.index(sec) + 1 + r.randrange(len(sectors) - 1)) % len(sectors)]
        plan.append((stem, other))
    companies: dict[str, Company] = {}
    tickers: set[str] = set()
    for i, (stem, sec) in enumerate(plan):
        suffix = r.choice(SECTORS[sec]["suffix"])
        name = f"{stem} {suffix}"
        t = (stem[:3] + suffix[0]).upper()
        k = 0
        while t in tickers:
            k += 1
            t = (stem[:2] + suffix[0] + chr(65 + k % 26) + (str(k // 26) if k >= 26 else "")).upper()
        tickers.add(t)
        country, currency = _pick(r, COUNTRIES)
        cid = f"C{i:03d}"
        c = Company(cid, t, name, stem, sec, country, currency, _pick(r, FY_END), round(0.6 + 0.8 * r.random(), 2))
        if u(seed, cid, "street") < street_share:
            c.street = NICKNAMES[int(u(seed, cid, "nick") * len(NICKNAMES))]
        for th, spec in THEMES.items():
            base = spec["exp"].get(sec, 0.0)
            if base:
                c.theme_exp[th] = round(base * (0.5 + 0.8 * r.random()), 3)
        companies[cid] = c
    ids = list(companies)
    by_sector: dict[str, list[str]] = {}
    for cid in ids:
        by_sector.setdefault(companies[cid].sector, []).append(cid)
    edges: list[Edge] = []
    for cid in ids:
        c = companies[cid]
        targets = [x for s in SUPPLIES_TO[c.sector] for x in by_sector.get(s, [])]
        if not targets:
            continue
        k = 1 + int(r.random() * 3)
        left = 0.65
        for dst in r.sample(targets, min(k, len(targets))):
            share = round(min(left, 0.05 + 0.35 * r.random() ** 1.5), 3)
            if share < 0.03:
                break
            left -= share
            start, end = -10_000, 10_000
            x = u(seed, cid, dst, "change")
            if x < edge_end_share:
                end = int(r.random() * days * 1.6) - days // 2      # may end before or inside the window
            elif x < edge_end_share + edge_new_share:
                start = int(r.random() * days * 1.6) - days // 2
            edges.append(Edge(f"E{len(edges):04d}", cid, dst, share, start, end))
    for members in by_sector.values():
        for cid in members:
            others = [m for m in members if m != cid]
            for m in r.sample(others, min(len(others), 1 + int(r.random() * 2))):
                if m not in companies[cid].competitors:
                    companies[cid].competitors.append(m)
                    companies[m].competitors.append(cid)
    return Universe(seed, companies, edges, days)
