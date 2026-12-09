import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from mgg.llm.client import Endpoint, extract, write
from mgg.world.docs import Doc, Sentence


class _Stub(BaseHTTPRequestHandler):
    reply: dict = {}
    seen: list = []

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        _Stub.seen.append((self.path, self.headers.get("Authorization"), body))
        out = json.dumps({"choices": [{"message": {"content": json.dumps(_Stub.reply)}}], "usage": {"prompt_tokens": 10}}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(out)

    def log_message(self, *a):
        pass


@pytest.fixture()
def endpoint():
    srv = HTTPServer(("127.0.0.1", 0), _Stub)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield Endpoint(f"http://127.0.0.1:{srv.server_port}/v1", "test-key", "test-model")
    srv.shutdown()


def test_extract_uses_strict_schema_and_drops_unresolvable(endpoint):
    doc = Doc("D1", "C1", "call", 0, [Sentence("D1#0", "We supply chips to Acme, 20% of revenue.", "x")])
    _Stub.reply = {"items": [
        {"sentence_id": "D1#0", "rel": "supplies", "src": "we", "dst": "Acme", "status": "current", "confidence": 0.9, "share_pct": 20},
        {"sentence_id": "D1#0", "rel": "supplies", "src": "we", "dst": "Unknown Co", "status": "current", "confidence": 0.9, "share_pct": None},
        {"sentence_id": "D1#9", "rel": "supplies", "src": "we", "dst": "Acme", "status": "current", "confidence": 0.9, "share_pct": None},
    ]}
    cands = extract(endpoint, doc, {"Acme": "C2"}.get)
    assert [(c.src, c.dst, c.share) for c in cands] == [("C1", "C2", 0.2)]
    path, auth, body = _Stub.seen[-1]
    assert path == "/v1/chat/completions" and auth == "Bearer test-key"
    assert body["response_format"]["json_schema"]["strict"] is True and body["temperature"] == 0


def test_write_returns_sentences_with_claims(endpoint):
    _Stub.reply = {"sentences": [{"text": "X rose 4.0% on day 3.", "claims": [{"type": "move", "pct": 4.0}]}]}
    out = write(endpoint, {"company": "X"})
    assert out[0].claims[0]["type"] == "move"


def test_missing_configuration_is_explicit(monkeypatch):
    for k in ("MGG_LLM_BASE_URL", "MGG_LLM_API_KEY", "MGG_LLM_MODEL"):
        monkeypatch.delenv(k, raising=False)
    with pytest.raises(RuntimeError, match="MGG_LLM_BASE_URL"):
        Endpoint.from_env()
