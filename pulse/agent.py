"""PULSE agent: predicts filters word by word, searches early, commits only when safe.

Loop per word:
  1. extractor updates the stated filters (last mention wins, so corrections rewind)
  2. search scheduler: one counted search per category anchor, cached; later filters
     narrow the retrieved products locally, so new words cost no extra searches
  3. commit guard: commit only if exactly one retrieved product fits every stated filter,
     no phrase is left open, no correction is recent, and the match has held for a while
  4. finish(): verify against the full request and return the best product
"""
import concurrent.futures
import re

from . import lexicon as L
from . import llm, reasoner
from .config import Config
from .extractor import Extractor
from .guard_model import DEFAULT as _GUARD_PATH
from .guard_model import GuardModel

# Calibrated confidence model (pure Python, JSON). It scores every word; the commit decision
# needs the rule guard to pass AND this confidence to clear Config.confidence_threshold.
_CONFIDENCE = GuardModel() if _GUARD_PATH.exists() else None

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
        self._llm_exec = concurrent.futures.ThreadPoolExecutor(max_workers=2) if self.cfg.async_llm else None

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
        self.llm_slots = {}         # slot -> value that came from the LLM (blocks early commit)
        self.llm_calls = 0
        self._pending_llm = []      # (word_idx, Future) when async_llm is enabled

    def _use_llm(self):
        return self.cfg.llm and self.llm_calls < self.cfg.llm_max_calls and llm.available()

    def _apply_llm_updates(self, updates, w_idx=None):
        applied = {}
        idx = self.ext.i if w_idx is None else w_idx
        prev_tok = self.ext.tokens[idx - 2] if idx >= 2 else None
        for slot, value in (updates or {}).items():
            if w_idx is not None and (self.ext.set_at.get(slot) or 0) > w_idx:
                continue            # rules already set/corrected this slot after w_idx
            if prev_tok in L.NEGATORS and slot != "max_price":
                self.ext.excluded.setdefault(slot, set()).add(value)
                if self.ext.slots.get(slot) == value:
                    self.ext.slots[slot] = None
                applied[slot] = f"not {value}"
                continue
            self.ext.excluded.get(slot, set()).discard(value)
            old = self.ext.slots.get(slot)
            if old != value:
                self.ext.history.append((idx, slot, old, value))
            self.ext.slots[slot] = value
            self.ext.set_at[slot] = idx
            if slot == "max_price":
                self.ext.budget_open = None
            if slot == "size":
                self.ext.size_open = None
            self.llm_slots[slot] = value
            applied[slot] = value
        return applied

    def _drain_llm(self, wait=False):
        if not self._pending_llm:
            return None
        if wait:
            concurrent.futures.wait([f for _, f in self._pending_llm], timeout=2.0)
        still_pending, merged = [], {}
        for w_idx, fut in self._pending_llm:
            if fut.done():
                try:
                    merged.update(self._apply_llm_updates(fut.result(), w_idx=w_idx))
                except Exception:
                    pass
            else:
                still_pending.append((w_idx, fut))
        self._pending_llm = still_pending
        return merged or None

    def _escalate_word(self, word):
        tok = self.ext.tokens[-1] if self.ext.tokens else ""
        if not (L.is_unknown(tok) and self._use_llm()):
            return None
        self.llm_calls += 1
        if self._llm_exec is not None:
            fut = self._llm_exec.submit(reasoner.interpret_word, list(self.words[:-1]), word, self.ext.filters())
            self._pending_llm.append((self.ext.i, fut))
            return None
        updates = reasoner.interpret_word(self.words[:-1], word, self.ext.filters())
        return self._apply_llm_updates(updates)

    def observe(self, word):
        self.words.append(word)
        self.ext.push(word)
        drained = self._drain_llm(wait=False)
        llm_note = self._escalate_word(word) or drained
        f = self.ext.filters()
        pool = self._pool(f, allow_search=True)
        cands = [p for p in pool if matches(p, f, self.ext.excluded)] if pool is not None else None

        # stability of the unique candidate
        uid = cands[0]["product_id"] if cands and len(cands) == 1 else None
        if uid != self.unique_id:
            self.unique_id, self.unique_since = uid, self.ext.i
        self.n_prev = getattr(self, "n_now", None)
        self.n_now = None if cands is None else len(cands)
        feats = self.features() if uid else None
        conf = self.confidence(cands, feats)
        decision, why = self._guard(cands, feats)
        if decision == "commit" and conf < self.cfg.confidence_threshold:
            decision, why = "wait", f"confidence {conf:.2f} < {self.cfg.confidence_threshold}"
        self.trace.append({"i": self.ext.i, "word": word, "filters": f,
                           "candidates": None if cands is None else len(cands),
                           "open": self.ext.open_signals(), "decision": decision, "why": why,
                           "llm": llm_note, "uid": uid, "features": feats, "confidence": conf})
        out = {"filters": f, "confidence": round(conf, 4)}
        if decision == "commit":
            self.committed = uid
            out["commit"] = uid
        return out

    def finish(self):
        self.ext.finish()
        self._drain_llm(wait=True)
        f = self.ext.filters()
        text = " ".join(self.words)
        pool = self._pool(f, allow_search=True)
        if pool is None:                       # no category ever stated: search on what we have
            pf = {k: v for k, v in f.items() if v and k in ("colour", "brand", "size")}
            pool = self.tools.search(text, pf, k=SEARCH_K) if pf else self.tools.search(text, None, k=SEARCH_K)
        exact = [p for p in pool if matches(p, f, self.ext.excluded)]
        used_llm = None
        if not exact and self.cfg.llm and llm.available() and self.llm_calls < self.cfg.llm_max_calls + 1:
            # the rules' reading fits no product: ask the reasoner for the whole request
            self.llm_calls += 1
            lf = reasoner.extract_full(text)
            if lf.get("category"):
                g = {k: lf.get(k) for k in f}
                lpool = self._pool(g, allow_search=True) or []
                if any(matches(p, g) for p in lpool):
                    pool, f, used_llm = lpool, g, lf
        best = self._best(pool, f, text, self.ext.excluded if not used_llm else None)
        self.trace.append({"i": self.ext.i, "word": "<end>", "filters": f, "final": best, "llm": used_llm})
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
    def confidence(self, cands, feats):
        """Probability that the product we would show now is the target.

        No search yet -> 0. Several products fit -> 1/n (we cannot tell them apart). One product fits ->
        the calibrated learned model, which knows how often a lone match is later undone by a
        correction (words since a cue, a pause, the last word, ...). Without the model file: 1.0.
        """
        if not cands:
            return 0.0
        if len(cands) > 1:
            return 1.0 / len(cands)
        return _CONFIDENCE.predict(feats) if _CONFIDENCE is not None else 1.0

    def features(self):
        """Signals for the learned commit model (pulse/guard_model.py). Computed only when unique."""
        e = self.ext
        last = e.tokens[-1] if e.tokens else ""
        cue = e.words_since_cue()
        bnd = e.words_since_boundary()
        f = e.filters()
        return {
            "i": e.i,
            "stable": e.i - self.unique_since,
            "since_cue": 9 if cue is None else min(cue, 9),
            "any_cue": int(cue is not None),
            "since_pause": 9 if bnd is None else min(bnd, 9),
            "last_is_pause": int(bool(e.boundaries) and e.boundaries[-1] == e.i),
            "last_connector": int(last in L.CONNECTORS),
            "last_filler": int(last in L.FILLERS),
            "last_risky": int(last in self.cfg.risky_tail),
            "n_slots": sum(v is not None for v in f.values()),
            "has_price": int(f["max_price"] is not None),
            "has_size": int(f["size"] is not None),
            "has_brand": int(f["brand"] is not None),
            "fresh_slots": sum(1 for v in e.set_at.values() if v == e.i),
            "since_last_set": e.i - max([v for v in e.set_at.values() if v] or [0]),
            "n_changes": sum(1 for h in e.history if h[2] is not None),
            "hinglish": int(e.hinglish),
            "n_prev": min(self.n_prev or 99, 99),
            "llm": int(bool(self.llm_slots)),
        }

    def _guard(self, cands, feats=None):
        c = self.cfg
        if self.committed:
            return "hold", "already committed"
        if not c.commit_enabled:
            return "wait", "early commit disabled"
        if cands is None:
            return "wait", "no search yet"
        if len(cands) != 1:
            return "wait", f"{len(cands)} candidates"
        live_llm = [k for k, v in self.llm_slots.items() if self.ext.slots.get(k) == v]
        if live_llm:
            return "wait", f"{live_llm[0]} came from the LLM: wait for the full request"
        open_ = self.ext.open_signals()
        if open_:
            return "wait", "open: " + ",".join(open_)
        since = self.ext.words_since_cue()
        if since is not None and since <= c.cue_window:
            return "wait", "recent correction"
        if c.guard_model is not None and c.guard_mode == "replace":   # learned model replaces the soft rules
            p = c.guard_model.predict(feats)
            if p >= c.guard_threshold:
                return "commit", f"P(correct)={p:.3f} >= {c.guard_threshold}"
            return "wait", f"P(correct)={p:.3f} < {c.guard_threshold}"
        if c.guard_model is not None and c.guard_mode == "hybrid":
            # rules veto first (cue window, pause, risky tail below); the model replaces the fixed wait
            p = c.guard_model.predict(feats)
            sb = self.ext.words_since_boundary()
            if c.boundary_wait and sb is not None and sb < c.boundary_wait and self.ext.boundaries[-1] >= self.unique_since:
                return "wait", "pause just happened: a correction may follow"
            if c.block_risky_tail and self.ext.tokens[-1] in c.risky_tail:
                return "wait", f"'{self.ext.tokens[-1]}' may start a correction"
            if p >= c.guard_threshold:
                return "commit", f"rules pass and P(correct)={p:.3f}"
            return "wait", f"P(correct)={p:.3f} < {c.guard_threshold}"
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
        if c.block_budget_openers and last in L.BUDGET_BIGRAM_OPENERS:
            return "wait", f"'{last}' may start a budget phrase"
        if c.block_size_confirmer and last in L.SIZE_KEYS and any(
                self.ext.set_at.get(k) in (self.ext.i, self.ext.i - 1) for k in self.ext.slots if self.ext.slots[k]):
            return "wait", f"'{last}' is a confirmer after a just-set slot"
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
