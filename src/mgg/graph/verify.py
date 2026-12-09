"""
Edge verification: code checks every extracted relationship against the sentence it cites.

The verifier never sees truth. It knows the alias table (names, tickers, short names; street names only once
learned), the public map of which sectors sell to which, and cue lexicons from config. It rejects what the sentence
does not support (denials, early talks, competitor mentions, no relationship cue, a counterparty the sentence does
not name), repairs what the sentence settles (direction, a shared short name that only one company could fit, an
"ended" the model read as "current"), and marks what it cannot settle (a partnership with no direction, a short name
two companies could fit, an end it cannot confirm) so the scorer and the review queue handle it.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from mgg.llm.sim import Cand
from mgg.world.docs import Doc
from mgg.world.universe import SUPPLIES_TO, THEMES, Universe


@dataclass
class Lexicon:
    supply: list[str]
    negation: list[str]
    hypothetical: list[str]
    competitor: list[str]
    end: list[str]
    to_customer: list[str]
    from_supplier: list[str]
    aliases: dict[str, str] = field(default_factory=dict)   # learned street names -> company id

    @classmethod
    def from_config(cls, cfg: dict) -> Lexicon:
        return cls(**{k: list(v) if isinstance(v, list) else dict(v) for k, v in cfg.items()})

    def with_additions(self, end: list[str] = (), aliases: dict | None = None) -> Lexicon:
        return Lexicon(self.supply, self.negation, self.hypothetical, self.competitor, self.end + list(end),
                       self.to_customer, self.from_supplier, {**self.aliases, **(aliases or {})})


@dataclass
class Checked:
    cand: Cand
    src: str
    dst: str
    status: str
    verdict: str           # accept | reject | unsure
    reason: str
    direction_known: bool = True
    ambiguous: bool = False
    strong_cue: bool = False
    repaired: bool = False


class AliasTable:
    def __init__(self, uni: Universe, learned: dict[str, str]):
        self.uni = uni
        self.names: dict[str, list[str]] = {}
        for cid, c in uni.companies.items():
            for n in (c.name, c.ticker, c.stem):
                self.names.setdefault(n, []).append(cid)
        for n, cid in learned.items():
            self.names.setdefault(n, []).append(cid)
        self._pat = re.compile(r"\b(" + "|".join(sorted(map(re.escape, self.names), key=len, reverse=True)) + r")\b")

    def mentions(self, text: str) -> list[list[str]]:
        """Companies each name in the text could be; longest names win, so 'Orion Freight' is not also 'Orion'."""
        return [sorted(set(self.names[m.group(1)])) for m in self._pat.finditer(text)]


def _has(text: str, cues: list[str]) -> bool:
    t = text.lower()
    return any(c in t for c in cues)


def _compatible(uni: Universe, a: str, b: str) -> bool:
    return uni.companies[b].sector in SUPPLIES_TO[uni.companies[a].sector]


def verify_doc(uni: Universe, doc: Doc, cands: list[Cand], lex: Lexicon, aliases: AliasTable,
               namesake_rule: bool = True) -> list[Checked]:
    sents = {s.id: s.text for s in doc.sentences}
    me = doc.company
    out: list[Checked] = []
    for c in cands:
        text = sents.get(c.sent)
        if text is None:
            out.append(Checked(c, c.src, c.dst, c.status, "reject", "cited sentence not in document"))
            continue
        if c.rel == "theme":
            ok = THEMES[c.dst]["name"].lower() in text.lower()
            out.append(Checked(c, c.src, c.dst, c.status, "accept" if ok else "reject", "theme named" if ok else "theme not named"))
            continue
        other = c.dst if c.src == me else c.src
        if me not in (c.src, c.dst):
            out.append(Checked(c, c.src, c.dst, c.status, "reject", "edge does not involve the issuer"))
            continue
        if c.rel == "competes":
            ok = _has(text, lex.competitor)
            out.append(Checked(c, c.src, c.dst, c.status, "accept" if ok else "reject", "competitor cue" if ok else "no competitor cue"))
            continue
        # supplies
        if _has(text, lex.negation):
            out.append(Checked(c, c.src, c.dst, c.status, "reject", "denial"))
            continue
        if _has(text, lex.hypothetical):
            out.append(Checked(c, c.src, c.dst, c.status, "reject", "not yet a relationship"))
            continue
        if not _has(text, lex.supply) and not _has(text, lex.end):
            why = "competitor mention" if _has(text, lex.competitor) else "no relationship cue"
            out.append(Checked(c, c.src, c.dst, c.status, "reject", why))
            continue
        named = aliases.mentions(text)
        named = [m for m in named if m != [me]]
        if not named:
            out.append(Checked(c, c.src, c.dst, c.status, "reject", "counterparty not named in sentence"))
            continue
        options = named[0]
        to_cust = _has(text, lex.to_customer)
        from_supp = _has(text, lex.from_supplier)
        direction_known = to_cust != from_supp
        repaired = False
        if direction_known:
            want_src_is_me = to_cust
        else:
            want_src_is_me = c.src == me
        ambiguous = False
        if other in options and (len(options) == 1 or not namesake_rule):
            resolved = other
        elif not namesake_rule:
            resolved = other if other in options else None
        else:
            fits = [o for o in options if (_compatible(uni, me, o) if want_src_is_me else _compatible(uni, o, me))]
            if len(fits) == 1:
                resolved = fits[0]
            elif other in options:
                resolved, ambiguous = other, True
            else:
                resolved = None
        if resolved is None:
            out.append(Checked(c, c.src, c.dst, c.status, "reject", "counterparty not named in sentence"))
            continue
        src, dst = (me, resolved) if want_src_is_me else (resolved, me)
        if (src, dst) != (c.src, c.dst):
            repaired = True
        status, verdict, reason = c.status, "accept", "supported"
        if _has(text, lex.end):
            if status != "ended":
                repaired = True
            status = "ended"
            reason = "end confirmed"
        elif status == "ended":
            verdict, reason = "unsure", "end not confirmed by a known cue"
        if verdict == "accept" and (ambiguous or not direction_known):
            verdict, reason = "unsure", "short name fits two companies" if ambiguous else "direction not stated"
        strong = "%" in text or "customer" in text.lower() or "supplier" in text.lower()
        out.append(Checked(c, src, dst, status, verdict, reason, direction_known, ambiguous, strong, repaired))
    return out
