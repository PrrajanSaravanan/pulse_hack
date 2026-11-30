"""PULSE agent: predicts filters word by word, searches early, commits only when safe.

Loop per word:
  1. extractor updates the stated filters (last mention wins, so corrections rewind)
  2. search scheduler: one counted search per category anchor, cached; later filters
     narrow the retrieved products locally, so new words cost no extra searches
  3. commit guard: commit only if exactly one retrieved product fits every stated filter,
     no phrase is left open, no correction is recent, and the match has held for a while
  4. finish(): verify against the full request and return the best product
"""
import re

from .config import Config
from .extractor import Extractor

SEARCH_K = 200          # larger than any single category (max 89), so the anchor search is complete


def _tokens(text):
    return set(re.findall(r"[a-z0-9]+", text.lower()))


def matches(p, f, excluded=None):
    for slot, vals in (excluded or {}).items():
        if p.get(slot, "").lower() in {v.lower() for v in vals}:
            return False
    if f.get("category") and p["category"].lower() != f["category"].lower():
        return False
    if f.get("colour") and p["colour"].lower() != f["colour"].lower():
        return False
    if f.get("brand") and p["brand"].lower() != f["brand"].lower():
        return False
    if f.get("size") and p["size"] and p["size"].lower() != str(f["size"]).lower():
        return False
    if f.get("max_price") and p["price"] > f["max_price"]:
        return False
    return True


class PulseAgent:
    def __init__(self, tools, config=None):
        self.tools = tools
        self.cfg = config or Config()

    # ------------------------------------------------------------ harness API
    def start(self, request_id):
        self.rid = request_id
        self.ext = Extractor()
        self.words = []
        self.cache = {}             # frozen anchor filters -> list of products
        self.committed = None
        self.unique_since = None
        self.unique_id = None
        self.trace = []

    def observe(self, word):
        self.words.append(word)
        self.ext.push(word)
        f = self.ext.filters()
        pool = self._pool(f, allow_search=True)
        cands = [p for p in pool if matches(p, f, self.ext.excluded)] if pool is not None else None

        # stability of the unique candidate
        uid = cands[0]["product_id"] if cands and len(cands) == 1 else None
        if uid != self.unique_id:
            self.unique_id, self.unique_since = uid, self.ext.i
        decision, why = self._guard(cands)
        self.trace.append({"i": self.ext.i, "word": word, "filters": f,
                           "candidates": None if cands is None else len(cands),
                           "open": self.ext.open_signals(), "decision": decision, "why": why})
        out = {"filters": f, "confidence": 1.0 if uid else 0.0}
        if decision == "commit":
            self.committed = uid
            out["commit"] = uid
        return out

    def finish(self):
        self.ext.finish()
        f = self.ext.filters()
        text = " ".join(self.words)
        pool = self._pool(f, allow_search=True)
        if pool is None:                       # no category ever stated: search on what we have
            pf = {k: v for k, v in f.items() if v and k in ("colour", "brand", "size")}
            pool = self.tools.search(text, pf, k=SEARCH_K) if pf else self.tools.search(text, None, k=SEARCH_K)
        best = self._best(pool, f, text, self.ext.excluded)
        self.trace.append({"i": self.ext.i, "word": "<end>", "filters": f, "final": best})
        return best or self.committed

    # ------------------------------------------------------------ search scheduler
    def _anchor(self, f):
        if f["category"] and "ambiguous_category" not in self.ext.open_signals():
            return (("category", f["category"]),)
        return None

    def _pool(self, f, allow_search):
        a = self._anchor(f)
        if a is None:
            return None
        if a not in self.cache and allow_search:
            if self.cfg.max_searches is not None and self.tools.searches >= self.cfg.max_searches:
                return None
            self.cache[a] = self.tools.search("", dict(a), k=SEARCH_K)
        return self.cache.get(a)

    # ------------------------------------------------------------ commit guard
    def _guard(self, cands):
        c = self.cfg
        if self.committed:
            return "hold", "already committed"
        if not c.commit_enabled:
            return "wait", "early commit disabled"
        if cands is None:
            return "wait", "no search yet"
        if len(cands) != 1:
            return "wait", f"{len(cands)} candidates"
        open_ = self.ext.open_signals()
        if open_:
            return "wait", "open: " + ",".join(open_)
        since = self.ext.words_since_cue()
        if since is not None and since <= c.cue_window:
            return "wait", "recent correction"
        if self.ext.i - self.unique_since < c.min_stable:
            return "wait", "unique but not yet stable"
        if c.min_filters and sum(v is not None for v in self.ext.filters().values()) < c.min_filters:
            return "wait", "too few filters"
        last = self.ext.tokens[-1]
        sb = self.ext.words_since_boundary()
        if c.boundary_wait and sb is not None and sb < c.boundary_wait and                 self.ext.boundaries[-1] >= self.unique_since:
            return "wait", "pause just happened: a correction may follow"
        fresh = [k for k in c.fresh_wait_slots if self.ext.set_at.get(k) == self.ext.i]
        if fresh:
            return "wait", f"{fresh[0]} was just set: wait one word for a correction"
        if c.block_risky_tail and last in c.risky_tail:
            return "wait", f"'{last}' may start a correction"
        if c.block_connectors and last in c.connectors:
            return "wait", f"connector '{last}'"
        return "commit", "unique, closed, stable"

    # ------------------------------------------------------------ final answer
    @staticmethod
    def _best(pool, f, text, excluded=None):
        relax = [None, "max_price", "size", "brand", "colour"]
        g = dict(f)
        for drop in relax:
            if drop:
                g[drop] = None
            cands = [p for p in pool if matches(p, g, excluded)]
            if cands:
                q = _tokens(text)
                cands.sort(key=lambda p: (-len(q & _tokens(" ".join(str(p[k]) for k in
                           ("title", "brand", "category", "colour", "size", "description")))), p["price"]))
                return cands[0]["product_id"]
        return None
