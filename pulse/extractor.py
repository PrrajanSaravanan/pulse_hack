"""Streaming filter extractor: one word in, updated filter state out.

Keeps the shopper's *stated* filters (last mention wins, so "black, no wait, white" ends on
white), and the *open* signals that say the request is mid-phrase ("size …", "under two
thousand …", "running …"), which the commit guard uses as hard blocks.
"""
import re

from . import lexicon as L

SLOTS = ("category", "colour", "size", "brand", "max_price")
_NUMERIC = re.compile(r"^\d[\d,]*(\.\d+)?k?$")
_STRIP = ".,!?;:\"'()…"


def normalise(raw):
    """Return (token, boundary, numeric_value_or_None) for one raw word."""
    w = raw.strip()
    boundary = bool(w) and w[-1] in ".,!?;…"
    w = L.DEVANAGARI.get(w.strip(_STRIP), w)
    w = w.lower().lstrip("₹").strip(_STRIP)
    if w in ("rs", "rs."):
        return "rs", boundary, None
    m = re.match(r"^(?:rs\.?|inr)?(\d[\d,.]*k?)(?:/-|rs|inr|rupees)?$", w)   # rs1500, 1500/-, 1500rs
    if m and m.group(1) != w:
        w = m.group(1).rstrip(".")
    if _NUMERIC.match(w):
        k = w.endswith("k")
        n = float(w.rstrip("k").replace(",", ""))
        return w, boundary, n * (1000 if k else 1)
    return w, boundary, None


class Extractor:
    def __init__(self):
        self.tokens = []
        self.slots = dict.fromkeys(SLOTS)
        self.set_at = dict.fromkeys(SLOTS)       # word index where each slot was last set
        self.history = []                        # (index, slot, old, new)
        self.num_buf = []                        # pending number phrase items
        self.num_ctx = None                      # 'budget' | 'size' | None
        self.budget_open = None                  # index of an opener still waiting for its number
        self.size_open = None
        self.last_cue = None
        self.hinglish = False
        self.excluded = {}                       # slot -> set of values the shopper ruled out ("not black")
        self.boundaries = []                     # word indices that ended with , . ! ? (a pause)

    # ------------------------------------------------------------ helpers
    @property
    def i(self):
        return len(self.tokens)

    def _set(self, slot, value):
        if self.tokens and self.tokens[-1] in L.NEGATORS and slot != "max_price":
            self.excluded.setdefault(slot, set()).add(value)
            if self.slots[slot] == value:
                self.slots[slot] = None
            return
        self.excluded.get(slot, set()).discard(value)
        old = self.slots[slot]
        if old != value:
            self.history.append((self.i + 1, slot, old, value))
        self.slots[slot] = value
        self.set_at[slot] = self.i + 1          # 1-based index of the word being processed
        if slot == "max_price":
            self.budget_open = None
        if slot == "size":
            self.size_open = None

    def _is_number_item(self, tok, num):
        if num is not None:
            return True
        if tok in L.MULTIPLIERS or tok in L.HALF_UP or tok in L.HI_FRACTION:
            return bool(self.num_buf) or tok in L.HALF_UP or tok in L.HI_FRACTION
        if tok in L.EN_UNITS or tok in L.HI_UNITS:
            return True
        return False

    def _push_number(self, tok, num):
        if num is not None:
            self.num_buf.append(("num", num, False))
        elif tok in L.HALF_UP:
            self.num_buf.append(("half", 0.5, False))
        elif tok in L.HI_FRACTION:
            self.num_buf.append(("num", L.HI_FRACTION[tok], False))
        elif tok in L.MULTIPLIERS:
            self.num_buf.append(("mult", L.MULTIPLIERS[tok], False))
        else:
            val = L.EN_UNITS.get(tok, L.HI_UNITS.get(tok))
            self.num_buf.append(("num", val, tok in L.WEAK_NUMBER_WORDS))

    @staticmethod
    def _parse(buf):
        total, cur, half = 0.0, 0.0, False
        for kind, v, _ in buf:
            if kind == "half":
                half = True
            elif kind == "num":
                cur += v + (0.5 if half else 0)
                half = False
            else:
                cur = cur or 1
                if v >= 1000:
                    total += cur * v
                    cur = 0
                else:
                    cur *= v
        return total + cur

    def _flush_number(self, next_tok=None):
        if not self.num_buf:
            return
        buf, ctx = self.num_buf, self.num_ctx
        self.num_buf, self.num_ctx = [], None
        only_weak = all(x[2] for x in buf)
        value = self._parse(buf)
        if value <= 0:
            return
        size_str = str(int(value)) if value == int(value) else None
        if value >= 100:                         # no size reaches 100, no price is below it
            self._set("max_price", int(value))
            return
        if size_str in L.SIZES and (ctx == "size" or next_tok in L.SIZE_KEYS or not only_weak):
            self._set("size", size_str)

    # ------------------------------------------------------------ main entry
    def push(self, raw):
        parts = raw.split("-")
        if len(parts) > 1 and all(p.lower().strip(_STRIP) in L.EN_UNITS or p.lower().strip(_STRIP) in L.MULTIPLIERS
                                  for p in parts if p):
            for p in parts[:-1]:             # "twenty-five" / "fifteen-hundred" arrive as one word
                self.push(p)
            raw = parts[-1]
        tok, boundary, num = normalise(raw)
        prev = self.tokens[-1] if self.tokens else None
        if boundary:
            self.boundaries.append(self.i + 1)

        # 1. numbers: keep collecting until the phrase ends
        if self._is_number_item(tok, num):
            if num is not None and self.num_buf and self.num_buf[-1][0] == "num" and num >= 100:
                self._flush_number(tok)
            unit = L.EN_UNITS.get(tok, L.HI_UNITS.get(tok))
            if unit is not None and self.num_buf:
                kind, last, _ = self.num_buf[-1]
                hindi_after_english = tok in L.HI_UNITS and tok not in L.EN_UNITS and                     any(x[0] == "mult" for x in self.num_buf) and self.num_buf[-1][0] == "mult"
                tens_unit = kind == "num" and last >= 20 and last % 10 == 0 and unit < 10
                if hindi_after_english or (kind == "num" and not tens_unit):
                    self._flush_number(tok)      # "ek aath" is 8, not 9; "...two hundred nau number" is size 9
            self._push_number(tok, num)
            self.tokens.append(tok)
            last_val = self._parse(self.num_buf)
            # a digit amount like "1500" or "2.5k" is complete on arrival
            if boundary or (num is not None and (num >= 100 or tok.endswith("k"))) or \
                    (self.num_ctx == "size" and str(int(last_val)) in L.SIZES and last_val < 20
                     and num is not None):
                self._flush_number()
            return
        self._flush_number(tok)

        if tok in L.HI_UNITS or tok in ("mujhe", "chahiye", "chaahiye", "dikhao", "milega", "bhaiya",
                                        "kya", "hai", "nahi", "matlab", "tak", "wala", "mere", "liye"):
            self.hinglish = True

        # 2. budget openers
        if tok in L.BUDGET_OPENERS or (prev, tok) in L.BUDGET_BIGRAMS:
            self.budget_open = self.i
            self.num_ctx = "budget"

        # 3. size keys ("size 9", "UK 7", "waist 32") — not when the size was just given ("M size")
        if tok in L.SIZE_KEYS:
            if self.set_at["size"] != self.i and tok != "number":
                self.size_open = self.i
                self.num_ctx = "size"

        # 4. sizes
        if tok in L.SIZE_WORDS or (prev, tok) in L.SIZE_PREFIXED:
            val = L.SIZE_PREFIXED.get((prev, tok)) or L.SIZE_WORDS.get(tok)
            if (prev, tok) == ("double", "xl"):
                val = "XXL"
            prev2 = self.tokens[-2] if len(self.tokens) >= 2 else None
            if tok == "large" and (prev2, prev) in {("extra", "extra"), ("double", "ex"), ("double", "extra"),
                                                     ("xx", "x")} or (prev, tok) in {("xx", "large"), ("double", "large")}:
                val = "XXL"                      # "extra extra large", "double ex large"
            elif (prev, tok) in {("ex", "large"), ("x", "large")}:
                val = "XL"
            if val:
                self._set("size", val)

        # 5. colours
        if tok in L.COLOURS and (prev, tok) not in L.COLOUR_QUALIFIED:
            self._set("colour", L.COLOURS[tok])

        # 6. brands
        if tok in L.BRANDS and not (tok in L.BRAND_TAIL and prev and prev in L.BRANDS):
            self._set("brand", L.BRANDS[tok])

        # 7. categories
        if (prev, tok) in L.CATEGORY_BI:
            self._set("category", L.CATEGORY_BI[(prev, tok)])
        elif tok in L.CATEGORY_UNI:
            self._set("category", L.CATEGORY_UNI[tok])
        elif prev == "bag":
            self._set("category", "backpacks")

        # 8. corrections
        if tok in L.CORRECTION_CUES:
            self.last_cue = self.i

        self.tokens.append(tok)
        if boundary:
            self.num_ctx = None if self.num_ctx == "budget" and self.slots["max_price"] else self.num_ctx

    def finish(self):
        self._flush_number()

    # ------------------------------------------------------------ guard signals
    def open_signals(self):
        """Reasons the request is visibly mid-phrase right now."""
        out = []
        last = self.tokens[-1] if self.tokens else None
        if self.num_buf:
            out.append("open_number")
        if self.budget_open is not None and self.i - self.budget_open <= 2:
            out.append("open_budget")
        if self.size_open is not None and self.i - self.size_open <= 2:
            out.append("open_size")
        if last in L.CATEGORY_OPENERS or last in L.SIZE_OPENERS or last in L.COLOUR_OPENERS:
            out.append("open_modifier")
        if last in L.AMBIGUOUS_CATEGORY and self.slots["category"] is None:
            out.append("ambiguous_category")
        return out

    def words_since_boundary(self):
        return None if not self.boundaries else self.i - self.boundaries[-1]

    def words_since_cue(self):
        return None if self.last_cue is None else self.i - self.last_cue

    def filters(self):
        return dict(self.slots)
