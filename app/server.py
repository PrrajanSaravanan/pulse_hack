"""PULSE live demo: FastAPI + WebSocket. The browser streams words (typed or spoken), the
server runs the same PulseAgent used by evaluate.py and streams back its reasoning trace.

    pip install fastapi uvicorn
    python app/server.py            # then open http://localhost:8000
"""
import sys
import time
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
KIT = ROOT / "ps1-anticipatory-commerce"
sys.path[:0] = [str(ROOT), str(KIT)]

import json  # noqa: E402

import uvicorn  # noqa: E402
from fastapi import FastAPI, WebSocket, WebSocketDisconnect  # noqa: E402
from fastapi.responses import FileResponse, JSONResponse  # noqa: E402

from evaluate import Tools  # noqa: E402
from pulse import PulseAgent  # noqa: E402
from pulse.agent import matches  # noqa: E402
from pulse.config import PRESETS  # noqa: E402

app = FastAPI(title="PULSE demo")
STATIC = Path(__file__).resolve().parent / "static"
EXAMPLES = [json.loads(l) for l in open(KIT / "dev.jsonl", encoding="utf-8")]


def card(p):
    return {"id": p["product_id"], "title": p["title"], "brand": p["brand"], "category": p["category"],
            "colour": p["colour"], "size": p["size"], "price": p["price"]}


class Session:
    def __init__(self, preset="safe"):
        self.preset = preset
        self.reset()

    def reset(self):
        self.tools = Tools()
        cfg = replace(PRESETS.get(self.preset, PRESETS["safe"]), async_llm=True)
        self.agent = PulseAgent(self.tools, cfg)
        self.agent.start("live")
        self.commit_at = None

    def state(self, extra=None):
        a = self.agent
        t = a.trace[-1] if a.trace else {}
        pool = a._pool(a.ext.filters(), allow_search=False) or []
        cands = [p for p in pool if matches(p, a.ext.filters(), a.ext.excluded)]
        cands.sort(key=lambda p: p["price"])
        committed = next((p for ps in a.cache.values() for p in ps if p["product_id"] == a.committed), None)
        msg = {
            "type": "state", "i": a.ext.i, "word": t.get("word"), "decision": t.get("decision"), "why": t.get("why"),
            "filters": a.ext.filters(), "excluded": {k: sorted(v) for k, v in a.ext.excluded.items() if v},
            "open": a.ext.open_signals(), "confidence": t.get("confidence"), "n_candidates": None if t.get("candidates") is None else len(cands),
            "candidates": [card(p) for p in cands[:6]], "committed": card(committed) if committed else None,
            "commit_at": self.commit_at, "searches": self.tools.searches, "hinglish": a.ext.hinglish,
            "history": [{"i": i, "slot": s, "old": o, "new": n} for i, s, o, n in a.ext.history],
        }
        if extra:
            msg.update(extra)
        return msg

    def word(self, w):
        t0 = time.perf_counter()
        out = self.agent.observe(w)
        ms = 1000 * (time.perf_counter() - t0)
        if out.get("commit"):
            self.commit_at = self.agent.ext.i
        return self.state({"latency_ms": round(ms, 3)})

    def finish(self):
        final = self.agent.finish()
        p = next((p for ps in self.agent.cache.values() for p in ps if p["product_id"] == final), None)
        if p is None and final:
            hits = self.tools.search("", None, k=2000)
            p = next((h for h in hits if h["product_id"] == final), None)
        return self.state({"type": "final", "final": card(p) if p else None})


@app.get("/")
def index():
    return FileResponse(STATIC / "index.html")


@app.get("/examples")
def examples():
    pick = {"plain": [], "correction": [], "late_constraint": [], "code_mixed": []}
    for r in EXAMPLES:
        tag = r["tags"][0] if r["tags"] else "plain"
        if len(pick[tag]) < 4:
            pick[tag].append({"id": r["id"], "text": r["text"], "tag": tag, "target": r["target"]})
    return JSONResponse([x for v in pick.values() for x in v])


@app.websocket("/ws")
async def ws(sock: WebSocket):
    await sock.accept()
    s = Session()
    try:
        while True:
            m = await sock.receive_json()
            kind = m.get("type")
            if kind == "start":
                s.preset = m.get("preset", s.preset)
                s.reset()
                await sock.send_json(s.state({"type": "reset"}))
            elif kind == "word":
                await sock.send_json(s.word(m["word"]))
            elif kind == "replay":           # speech-to-text revised earlier words: rewind and re-read
                s.reset()
                for w in m["words"]:
                    s.word(w)
                await sock.send_json(s.state({"replayed": True}))
            elif kind == "finish":
                await sock.send_json(s.finish())
    except WebSocketDisconnect:
        pass


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8000)
