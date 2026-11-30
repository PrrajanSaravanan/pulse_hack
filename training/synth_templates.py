"""Template-based synthetic requests (no LLM needed). Same label guarantees as synth_gen.py:
a real target product, filters that pin it down uniquely, and known styles.

    python training/synth_templates.py --n 3000 --out training/data/synth_tpl.jsonl
"""
import argparse
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "training"))
from synth_gen import CATEGORY_WORDS, LETTER, VALUES, make_spec  # noqa: E402

EN_ONES = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen " \
          "seventeen eighteen nineteen".split()
EN_TENS = {20: "twenty", 30: "thirty", 40: "forty", 50: "fifty", 60: "sixty", 70: "seventy", 80: "eighty", 90: "ninety"}
HI = {1: "ek", 2: "do", 3: "teen", 4: "chaar", 5: "paanch", 6: "chhe", 7: "saat", 8: "aath", 9: "nau", 10: "das",
      11: "gyarah", 12: "barah", 13: "terah", 14: "chaudah", 15: "pandrah", 16: "solah", 17: "satrah", 18: "atharah",
      19: "unnis", 20: "bees", 25: "pachees"}
HI_COLOUR = {"black": "kaala", "white": "safed", "red": "laal", "blue": "neela", "green": "hara", "yellow": "peela",
             "pink": "gulabi", "brown": "bhura"}


def en_small(n):
    if n < 20:
        return EN_ONES[n]
    t, o = divmod(n, 10)
    return EN_TENS[t * 10] + ("" if o == 0 else " " + EN_ONES[o])


def en_amount(v, rng):
    th, rest = divmod(v, 1000)
    hu = rest // 100
    if rest % 100 == 0 and v < 10000 and v % 100 == 0 and rng.random() < 0.4 and v >= 1100:
        return en_small(v // 100) + " hundred"                       # "twenty five hundred"
    parts = []
    if th:
        parts.append(en_small(th) + " thousand")
    if hu:
        parts.append(en_small(hu) + " hundred")
    return " ".join(parts) or "zero"


def hi_amount(v, rng):
    if v % 1000 == 500 and 1500 <= v <= 9500 and rng.random() < 0.6:
        th = v // 1000
        return {1: "dedh hazaar", 2: "dhai hazaar"}.get(th) or f"saadhe {HI[th]} hazaar"
    if v % 1000 == 0 and v // 1000 in HI:
        return f"{HI[v // 1000]} hazaar"
    if v % 100 == 0 and v // 100 in HI:
        return f"{HI[v // 100]} sau"
    return str(v)


def price_phrase(v, rng, hindi):
    if hindi and rng.random() < 0.6:
        return f"{hi_amount(v, rng)} {rng.choice(['tak', 'se kam', 'ke andar'])}"
    form = rng.random()
    if form < 0.3:
        num = str(v)
    elif form < 0.45:
        num = f"{v:,}"
    elif form < 0.6 and v % 100 == 0:
        num = f"{v / 1000:g}k"
    else:
        num = en_amount(v, rng)
    cur = rng.choice(["", "", "", "Rs. ", "₹", "rs "])
    lead = rng.choice(["under", "below", "within", "max", "up to", "not more than", "less than", "budget",
                       "for under", "at most"])
    tail = rng.choice(["", "", "", " rupees"]) if not cur else ""
    return f"{lead} {cur}{num}{tail}"


def size_phrase(s, rng, hindi):
    if s.isdigit():
        n = int(s)
        word = en_small(n) if rng.random() < 0.4 else s
        if n >= 28:
            return rng.choice([f"waist {s}", f"{s} waist", f"size {s}"])
        if hindi and rng.random() < 0.4:
            return f"{HI.get(n, s)} number"
        return rng.choice([f"size {word}", f"UK {s}", f"size {s} UK", f"{s} size"])
    words = {"XS": ["XS", "extra small"], "S": ["S", "small"], "M": ["M", "medium"], "L": ["L", "large"],
             "XL": ["XL", "extra large"], "XXL": ["XXL", "2XL", "double XL"]}[s]
    w = rng.choice(words)
    return rng.choice([w, f"size {w}", f"{w} size"])


def colour_phrase(c, rng, hindi):
    if hindi and c in HI_COLOUR and rng.random() < 0.6:
        return HI_COLOUR[c]
    alt = {"navy": ["navy", "navy blue"], "olive": ["olive", "olive green"], "grey": ["grey", "gray"],
           "gold": ["gold", "golden"]}.get(c, [c])
    w = rng.choice(alt)
    return rng.choice([w, w, f"in {w}"])


def brand_phrase(b, rng, hindi):
    if hindi and rng.random() < 0.4:
        return f"{b} {rng.choice(['ka', 'wala'])}"
    return rng.choice([b, b, f"by {b}", f"from {b}", f"{b} brand", f"only {b}"])


CUES = ["no wait,", "sorry, I meant", "actually, make it", "or rather", "no no,", "I mean", "change that to",
        "wait, I meant", "oops,"]
HI_CUES = ["nahi,", "nahi nahi,", "matlab", "sorry, matlab"]
OPEN_EN = ["", "show me", "I need", "looking for", "do you have", "get me", "hi, I want", "can you find me",
           "I'd like", "hey, do you have any"]
OPEN_HI = ["mujhe", "kya aapke paas", "mere liye", "bhaiya, dikhao", "ek"]
CLOSE_EN = ["", "", "please", "for my dad", "thanks", "if you have it", "need it this week", "as a gift", "for office"]
CLOSE_HI = ["chahiye", "dikhao na", "milega?", "chahiye please", "hai kya?"]
LATE = ["oh, and", "also,", "and", "one more thing,", "oh and it has to be", "and make sure it's"]


def phrase(slot, value, rng, hindi, cat_word):
    return {"category": lambda: cat_word, "colour": lambda: colour_phrase(value, rng, hindi),
            "size": lambda: size_phrase(value, rng, hindi), "brand": lambda: brand_phrase(value, rng, hindi),
            "max_price": lambda: price_phrase(value, rng, hindi)}[slot]()


def render(spec, rng):
    f = spec["filters"]
    hindi = spec["style"] == "code_mixed"
    slots = [k for k, v in f.items() if v is not None]
    rng.shuffle(slots)
    if "category" in slots and rng.random() < 0.6:            # category usually sits after colour / brand
        slots.remove("category")
        slots.insert(min(len(slots), rng.randint(1, 3)), "category")
    late = spec.get("late")
    if late in slots:
        slots.remove(late)
    parts = [rng.choice(OPEN_HI if hindi else OPEN_EN)]
    corr = spec.get("correction")
    for k in slots:
        cat_word = rng.choice(CATEGORY_WORDS[f["category"]])
        if corr and corr["slot"] == k:
            wrong_word = rng.choice(CATEGORY_WORDS[corr["first_said"]]) if k == "category" else None
            parts.append(phrase(k, corr["first_said"], rng, hindi, wrong_word) + rng.choice([",", "", ""]))
            if corr["where"] == "right after saying it":
                parts.append(rng.choice(HI_CUES if hindi else CUES))
                parts.append(phrase(k, f[k], rng, hindi, cat_word))
                corr = dict(corr, done=True)
            continue
        parts.append(phrase(k, f[k], rng, hindi, cat_word) + rng.choice(["", "", ","]))
    if late:
        parts.append(rng.choice(LATE) + " " + phrase(late, f[late], rng, hindi, None))
    if corr and not corr.get("done"):
        k = corr["slot"]
        cat_word = rng.choice(CATEGORY_WORDS[f["category"]])
        parts.append(rng.choice(HI_CUES if hindi else CUES) + " " + phrase(k, f[k], rng, hindi, cat_word))
    parts.append(rng.choice(CLOSE_HI if hindi else CLOSE_EN))
    text = " ".join(p for p in parts if p).replace(" ,", ",")
    if spec["style"] == "speech":
        text = text.replace(",", "").replace("?", "").lower()
    return text


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=3000)
    ap.add_argument("--seed", type=int, default=3)
    ap.add_argument("--out", default=str(ROOT / "training" / "data" / "synth_tpl.jsonl"))
    a = ap.parse_args()
    rng = random.Random(a.seed)
    rows = []
    while len(rows) < a.n:
        s = make_spec(rng)
        if not s:
            continue
        text = render(s, rng)
        tags = [t for t in ("correction", "late_constraint", "code_mixed")
                if (t == "correction" and "correction" in s) or (t == "late_constraint" and s.get("late"))
                or (t == "code_mixed" and s["style"] == "code_mixed")]
        rows.append({"id": f"tpl-{len(rows):05d}", "text": text, "words": text.split(), "filters": s["filters"],
                     "target": s["target"], "tags": tags, "style": s["style"]})
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    with open(a.out, "w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"wrote {len(rows)} template requests to {a.out}")


if __name__ == "__main__":
    main()
