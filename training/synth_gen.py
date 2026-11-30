"""Catalogue-grounded synthetic shopping requests.

For each request we pick a REAL product, choose which of its attributes the shopper mentions
(always enough to pin it down uniquely), pick a style (plain, correction, late constraint,
Hinglish, speech-like), and ask an LLM to phrase it the way people talk. Labels are free:
the target and its filters are fixed before the LLM writes a word.

    python training/synth_gen.py --n 1200 --out training/data/synth.jsonl
"""
import argparse
import csv
import json
import math
import random
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from pulse import llm  # noqa: E402

CAT = list(csv.DictReader(open(ROOT / "ps1-anticipatory-commerce" / "catalogue.csv", encoding="utf-8")))
for p in CAT:
    p["price"] = int(p["price"])
VALUES = {f: sorted({p[f] for p in CAT if p[f]}) for f in ("category", "colour", "brand", "size")}
LETTER = ["XS", "S", "M", "L", "XL", "XXL"]

CATEGORY_WORDS = {
    "sneakers": ["sneakers", "casual shoes", "casual sneakers"],
    "running shoes": ["running shoes", "runners", "jogging shoes", "running sneakers"],
    "sandals": ["sandals", "slides", "floaters", "flip flops"],
    "hoodies": ["hoodie", "hooded sweatshirt"],
    "t-shirts": ["t-shirt", "tee", "tshirt", "t shirt"],
    "shirts": ["shirt", "casual shirt", "formal shirt"],
    "jeans": ["jeans", "denims", "pair of jeans"],
    "track pants": ["track pants", "trackpants", "joggers"],
    "backpacks": ["backpack", "rucksack", "bag pack"],
    "headphones": ["headphones", "headset"],
    "watches": ["watch", "wrist watch", "wristwatch"],
    "caps": ["cap"], "wallets": ["wallet"], "dresses": ["dress"], "kurtas": ["kurta"], "jackets": ["jacket"],
}

STYLES = [("plain", 0.40), ("correction", 0.22), ("late_constraint", 0.16), ("code_mixed", 0.14), ("speech", 0.08)]


def nice_budget(price, rng):
    step = rng.choice([100, 100, 500, 500, 1000])
    return int(math.ceil((price + rng.choice([0, 1, 50, 200])) / step) * step)


def fits(p, f):
    return all(f.get(k) is None or (p["price"] <= f[k] if k == "max_price" else p[k] == f[k]) for k in f)


def make_spec(rng):
    p = rng.choice(CAT)
    f = {"category": p["category"], "colour": p["colour"], "size": None, "brand": None, "max_price": None}
    if rng.random() < 0.85:
        f["brand"] = p["brand"]
    if p["size"] and rng.random() < 0.88:
        f["size"] = p["size"]
    if rng.random() < 0.75:
        f["max_price"] = nice_budget(p["price"], rng)
    for extra in ("brand", "size", "max_price"):          # make sure the filters pin it down
        if sum(fits(q, f) for q in CAT) == 1:
            break
        if f[extra] is None and (extra != "size" or p["size"]):
            f[extra] = p[extra] if extra != "max_price" else nice_budget(p["price"], rng)
    if sum(fits(q, f) for q in CAT) != 1:
        return None
    style = rng.choices([s for s, _ in STYLES], [w for _, w in STYLES])[0]
    spec = {"target": p["product_id"], "filters": f, "style": style,
            "say_category_as": rng.sample(CATEGORY_WORDS[p["category"]], 1)[0]}
    mentioned = [k for k, v in f.items() if v is not None]
    if style == "correction" or (style == "code_mixed" and rng.random() < 0.3):
        slot = rng.choice(mentioned)
        if slot == "max_price":
            wrong = f["max_price"] + rng.choice([-500, 500, 1000]) if f["max_price"] > 600 else f["max_price"] + 500
        elif slot == "size":
            pool = LETTER if p["size"] in LETTER else [s for s in VALUES["size"] if s.isdigit()]
            wrong = rng.choice([s for s in pool if s != p["size"]])
        else:
            same_kind = VALUES[slot] if slot != "category" else VALUES["category"]
            wrong = rng.choice([v for v in same_kind if v != f[slot]])
        if slot == "category":
            spec["first_say_category_as"] = rng.choice(CATEGORY_WORDS[wrong])
        spec["correction"] = {"slot": slot, "first_said": wrong, "final": f[slot],
                              "where": rng.choice(["right after saying it", "a few words later", "at the very end"])}
    if style == "late_constraint" or (style == "code_mixed" and "correction" not in spec and rng.random() < 0.3):
        spec["late"] = rng.choice([k for k in mentioned if k != "category"] or ["colour"])
    if style == "code_mixed":
        spec["devanagari"] = rng.random() < 0.2
    return spec


PROMPT = """You write realistic online shopping requests from Indian shoppers, for testing a shopping assistant.
For EACH spec below write one request (6-25 words) that a shopper would type or say.

Rules:
- Mention EXACTLY the attributes in "filters" whose value is not null, and no other colour, size, brand or price.
- Name the product with the words in "say_category_as" (or "first_say_category_as" for a category correction).
  Never use a word that names a different product type (a shirt is not a t-shirt; runners are running shoes, not sneakers).
- Do not add translations or notes in brackets.
- Vary phrasing a lot: sizes as letters, words or numbers (M, medium, size nine, UK 9, waist 32, double XL, extra small),
  budgets in many forms (under 2000, below two thousand five hundred, max 1.5k, within Rs. 1,800, up to ₹900,
  not more than fifteen hundred, budget 3k), fillers (um, like, please, for my brother, need it this week).
- max_price is the most the shopper will pay; say it with a word like under/below/within/max/up to/budget/tak/se kam.
- style "correction": first say "first_said" for that slot, then correct it to "final" ("where" says when),
  using varied phrases (no wait, sorry I meant, actually make it, or rather, change that to, nahi, matlab).
- "late": that attribute must come last, after the request already sounds complete ("oh and", "also", "one more thing").
- style "code_mixed": Hinglish in Latin script (mujhe, chahiye, dikhao, milega, kaala, safed, laal, neela, hazaar,
  saadhe teen hazaar, pandrah sau se kam, das number, ka, wala). If "devanagari" is true, write 1-3 Hindi words in Devanagari.
- style "speech": no punctuation, numbers as words, like speech-to-text output.
- Brand names are fictional; spell them exactly as given.

Return a JSON list: [{"i": <spec index>, "text": "<request>"}].

Specs:
"""


VERIFY = """Read each shopping request and extract what the shopper finally wants (after any corrections).
category must be one of: {cats}
colour one of: {cols}
brand one of: {brands} (or null)
size: a letter size (XS,S,M,L,XL,XXL) or a number size as a string (6-11, 28-36), or null
max_price: integer rupees or null.
Return a JSON list: [{{"i": index, "category": ..., "colour": ..., "size": ..., "brand": ..., "max_price": ...}}]

Requests:
"""


def verify(rows, batch=30, workers=3):
    """Independent LLM read-back: keep only rows whose filters the LLM recovers exactly."""
    head = VERIFY.format(cats=", ".join(VALUES["category"]), cols=", ".join(VALUES["colour"]),
                         brands=", ".join(VALUES["brand"]))
    chunks = [rows[i:i + batch] for i in range(0, len(rows), batch)]

    def run(chunk):
        listing = json.dumps([{"i": i, "text": r["text"]} for i, r in enumerate(chunk)], ensure_ascii=False)
        out = llm.ask_json(head + listing, model=llm.GEN_MODEL, timeout=120, retries=4) or []
        keep = []
        for item in out:
            try:
                r = chunk[int(item["i"])]
            except (KeyError, ValueError, IndexError, TypeError):
                continue
            same = all(str(item.get(k)).lower() == str(r["filters"][k]).lower() for k in r["filters"])
            if same:
                keep.append(r)
        return keep

    with ThreadPoolExecutor(workers) as ex:
        return [r for keep in ex.map(run, chunks) for r in keep]


def generate(n, seed, batch=20, workers=3):
    rng = random.Random(seed)
    specs = []
    while len(specs) < n:
        s = make_spec(rng)
        if s:
            specs.append(s)
    batches = [specs[i:i + batch] for i in range(0, len(specs), batch)]

    def run(b):
        listing = json.dumps([{"i": i, **{k: v for k, v in s.items() if k != "target"}} for i, s in enumerate(b)],
                             ensure_ascii=False)
        out = llm.ask_json(PROMPT + listing, model=llm.GEN_MODEL, timeout=120, temperature=0.9, retries=4)
        rows = []
        for item in out or []:
            try:
                s = b[int(item["i"])]
                text = str(item["text"]).strip()
            except (KeyError, ValueError, IndexError, TypeError):
                continue
            tags = {"plain": [], "speech": [], "correction": ["correction"], "late_constraint": ["late_constraint"],
                    "code_mixed": ["code_mixed"]}[s["style"]][:]
            if "correction" in s and "correction" not in tags:
                tags.append("correction")
            if "late" in s and "late_constraint" not in tags:
                tags.append("late_constraint")
            rows.append({"text": text, "words": text.split(), "filters": s["filters"], "target": s["target"],
                         "tags": tags, "style": s["style"]})
        return rows

    with ThreadPoolExecutor(workers) as ex:
        results = [r for rows in ex.map(run, batches) for r in rows]
    for i, r in enumerate(results):
        r["id"] = f"syn-{seed}-{i:05d}"
    return results


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=1200)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--out", default=str(ROOT / "training" / "data" / "synth.jsonl"))
    a = ap.parse_args()
    raw = generate(a.n, a.seed)
    rows = verify(raw)
    print(f"generated {len(raw)}, verified {len(rows)}")
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    with open(a.out, "w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps({k: r[k] for k in ("id", "text", "words", "filters", "target", "tags", "style")},
                                ensure_ascii=False) + "\n")
    print(f"wrote {len(rows)} requests to {a.out}; llm stats {llm.STATS}")
