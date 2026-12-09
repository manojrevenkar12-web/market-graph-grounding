"""
A real-model adapter for the two LLM steps, over any OpenAI-compatible chat endpoint (Gemini's OpenAI-compatible
endpoint, OpenAI, Azure OpenAI, or a self-hosted vLLM server). Both calls ask for strict JSON-schema output and are
converted into the same objects the simulated model produces, so the verifier, graph, claim checker and evals run
unchanged on real outputs.

Configure with MGG_LLM_BASE_URL, MGG_LLM_API_KEY and MGG_LLM_MODEL. Nothing in the study calls this module: the
study's numbers come from the simulated model, so they are reproducible without keys or network.
"""
from __future__ import annotations

import json
import os
import urllib.request
from dataclasses import dataclass

from mgg.llm.sim import Cand, Sent
from mgg.world.docs import Doc

EXTRACT_PROMPT = """You read one company document and list business relationships it states.
Rules: cite the sentence id that states each relationship; "supplies" means src sells to dst; mark status "ended"
only if the sentence says the relationship ended; do not list denials, talks, plans or competitors as suppliers;
list competitors as "competes". Use company names exactly as written; do not guess a company the sentence does not name."""

WRITE_PROMPT = """Explain the stock move using only the evidence JSON. Every sentence must carry claims: the driver
event id it cites, any relationship it states, and every number it prints with unit, currency and basis. If the
evidence has no main driver, say no single company-specific driver stands out. Never add a cause not in the evidence."""

EXTRACT_SCHEMA = {
    "name": "relationships", "strict": True,
    "schema": {"type": "object", "additionalProperties": False, "required": ["items"], "properties": {"items": {"type": "array", "items": {
        "type": "object", "additionalProperties": False,
        "required": ["sentence_id", "rel", "src", "dst", "status", "confidence", "share_pct"],
        "properties": {"sentence_id": {"type": "string"}, "rel": {"type": "string", "enum": ["supplies", "competes"]},
                       "src": {"type": "string"}, "dst": {"type": "string"}, "status": {"type": "string", "enum": ["current", "ended"]},
                       "confidence": {"type": "number"}, "share_pct": {"type": ["number", "null"]}}}}}},
}

WRITE_SCHEMA = {
    "name": "explanation", "strict": True,
    "schema": {"type": "object", "additionalProperties": False, "required": ["sentences"], "properties": {"sentences": {"type": "array", "items": {
        "type": "object", "additionalProperties": False, "required": ["text", "claims"],
        "properties": {"text": {"type": "string"}, "claims": {"type": "array", "items": {"type": "object"}}}}}}},
}


@dataclass
class Endpoint:
    base_url: str
    api_key: str
    model: str
    timeout_s: float = 60.0

    @classmethod
    def from_env(cls) -> Endpoint:
        missing = [k for k in ("MGG_LLM_BASE_URL", "MGG_LLM_API_KEY", "MGG_LLM_MODEL") if not os.environ.get(k)]
        if missing:
            raise RuntimeError(f"set {', '.join(missing)} to call a real model")
        return cls(os.environ["MGG_LLM_BASE_URL"].rstrip("/"), os.environ["MGG_LLM_API_KEY"], os.environ["MGG_LLM_MODEL"])

    def chat_json(self, system: str, user: str, schema: dict) -> tuple[dict, dict]:
        body = {"model": self.model, "temperature": 0,
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
                "response_format": {"type": "json_schema", "json_schema": schema}}
        req = urllib.request.Request(f"{self.base_url}/chat/completions", data=json.dumps(body).encode(), method="POST",
                                     headers={"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=self.timeout_s) as r:
            data = json.loads(r.read())
        content = data["choices"][0]["message"]["content"]
        return json.loads(content), data.get("usage", {})


def extract(ep: Endpoint, doc: Doc, resolve) -> list[Cand]:
    """`resolve(name)` maps a written name to a company id (the alias table), or None; unresolved names are dropped
    here and never reach the graph."""
    user = json.dumps({"issuer": doc.company, "sentences": [{"id": s.id, "text": s.text} for s in doc.sentences]})
    out, _ = ep.chat_json(EXTRACT_PROMPT, user, EXTRACT_SCHEMA)
    cands = []
    known = {s.id for s in doc.sentences}
    for it in out.get("items", []):
        if it["sentence_id"] not in known:
            continue
        src = doc.company if it["src"] in ("we", "issuer", doc.company) else resolve(it["src"])
        dst = doc.company if it["dst"] in ("we", "issuer", doc.company) else resolve(it["dst"])
        if not src or not dst:
            continue
        share = it.get("share_pct")
        cands.append(Cand(it["sentence_id"], doc.id, doc.day, it["rel"], src, dst, it["status"],
                          float(it.get("confidence", 0.5)), share / 100 if share is not None else None))
    return cands


def write(ep: Endpoint, evidence: dict) -> list[Sent]:
    out, _ = ep.chat_json(WRITE_PROMPT, json.dumps(evidence), WRITE_SCHEMA)
    return [Sent(s["text"], list(s.get("claims", []))) for s in out.get("sentences", [])]
