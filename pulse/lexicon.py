"""Vocabularies for the stream normaliser and filter extractor.

Built once from catalogue.csv (allowed: the catalogue may be read to build vocabularies),
plus hand-written synonym tables for how shoppers actually talk, in English and Hinglish.
No product is looked up here: product lookups go through counted searches only.
"""
import csv
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CATALOGUE = ROOT / "ps1-anticipatory-commerce" / "catalogue.csv"


def _catalogue_values():
    with open(CATALOGUE, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    vals = {f: sorted({r[f] for r in rows if r[f]}) for f in ("category", "colour", "size", "brand")}
    return vals


VALUES = _catalogue_values()
SIZES = set(VALUES["size"])                      # '10','28',...,'L','M','S','XL','XS','XXL'
SIZED_NUMERIC = {s for s in SIZES if s.isdigit()}

# ---------------------------------------------------------------- brands
BRANDS = {b.lower(): b for b in VALUES["brand"]}
for b in VALUES["brand"]:                        # multi-word brands: first word is enough
    first = b.split()[0].lower()
    BRANDS.setdefault(first, b)
BRAND_TAIL = {b.split()[-1].lower() for b in VALUES["brand"] if " " in b}   # "loom" in "Kesar Loom"

# ---------------------------------------------------------------- colours
COLOURS = {c.lower(): c for c in VALUES["colour"]}
COLOURS.update({
    "gray": "grey", "golden": "gold", "navy-blue": "navy",
    # Hindi / Hinglish
    "kaala": "black", "kala": "black", "kaali": "black", "kali": "black", "kaale": "black",
    "safed": "white", "safeed": "white", "sufed": "white",
    "laal": "red", "lal": "red",
    "neela": "blue", "neeli": "blue", "nila": "blue", "neele": "blue",
    "hara": "green", "hari": "green", "hare": "green",
    "peela": "yellow", "peeli": "yellow", "pila": "yellow",
    "gulabi": "pink",
    "bhura": "brown", "bhuri": "brown", "bhure": "brown",
    "sunehra": "gold", "sunehri": "gold", "chandi": "silver",
    "aasmani": "blue", "burgundy": "maroon", "wine": "maroon", "cream": "beige",
    "off-white": "white", "camel": "tan", "grey-ish": "grey",
})
# second word that only qualifies the previous colour: "navy blue" is navy, "olive green" is olive
COLOUR_QUALIFIED = {("navy", "blue"), ("olive", "green")}
COLOUR_OPENERS = {a for a, _ in COLOUR_QUALIFIED}

# ---------------------------------------------------------------- categories
CATEGORY_UNI = {
    "sneakers": "sneakers", "sneaker": "sneakers",
    "runners": "running shoes",
    "sandals": "sandals", "sandal": "sandals", "slides": "sandals", "floaters": "sandals",
    "flip-flops": "sandals", "chappal": "sandals", "chappals": "sandals",
    "hoodie": "hoodies", "hoodies": "hoodies", "sweatshirt": "hoodies",
    "t-shirt": "t-shirts", "t-shirts": "t-shirts", "tshirt": "t-shirts", "tshirts": "t-shirts",
    "tee": "t-shirts", "tees": "t-shirts",
    "shirt": "shirts", "shirts": "shirts",
    "jeans": "jeans", "denims": "jeans", "denim": "jeans",
    "trackpants": "track pants", "joggers": "track pants", "trackpant": "track pants",
    "backpack": "backpacks", "backpacks": "backpacks", "rucksack": "backpacks", "rucksacks": "backpacks",
    "headphones": "headphones", "headphone": "headphones", "headset": "headphones", "headsets": "headphones",
    "earphones": "headphones",
    "watch": "watches", "watches": "watches", "wristwatch": "watches", "wristwatches": "watches",
    "cap": "caps", "caps": "caps",
    "wallet": "wallets", "wallets": "wallets",
    "dress": "dresses", "dresses": "dresses",
    "kurta": "kurtas", "kurtas": "kurtas", "kurti": "kurtas",
    "sliders": "sandals", "slippers": "sandals", "flipflops": "sandals",
    "kicks": "sneakers", "sweatpants": "track pants", "trackies": "track pants",
    "hat": "caps", "hats": "caps", "purse": "wallets", "billfold": "wallets",
    "ghadi": "watches", "timepiece": "watches", "smartwatch": "watches",
    "frock": "dresses", "gown": "dresses", "windcheater": "jackets", "jeans-pant": "jeans",
    "bag": "backpacks", "bags": "backpacks", "schoolbag": "backpacks", "earbuds": "headphones",
    "pullover": "hoodies",
    "jacket": "jackets", "jackets": "jackets",
}
CATEGORY_BI = {
    ("running", "shoes"): "running shoes", ("running", "sneakers"): "running shoes",
    ("jogging", "shoes"): "running shoes", ("sports", "shoes"): "running shoes",
    ("casual", "shoes"): "sneakers", ("casual", "sneakers"): "sneakers",
    ("t", "shirt"): "t-shirts", ("t", "shirts"): "t-shirts",
    ("track", "pants"): "track pants",
    ("bag", "pack"): "backpacks",
    ("wrist", "watch"): "watches",
    ("hooded", "sweatshirt"): "hoodies",
    ("casual", "shirt"): "shirts", ("flip", "flops"): "sandals", ("jeans", "pant"): "jeans",
    ("baseball", "cap"): "caps", ("laptop", "bag"): "backpacks", ("school", "bag"): "backpacks",
    ("sweat", "pants"): "track pants", ("running", "trainers"): "running shoes",
    ("casual", "trainers"): "sneakers",
}
# words that signal a category is being named but has not arrived yet
CATEGORY_OPENERS = {"running", "jogging", "sports", "casual", "t", "track", "bag", "wrist", "hooded", "pair",
                    "flip", "baseball", "laptop", "school", "sweat"}
AMBIGUOUS_CATEGORY = {"shoes", "shoe", "joote", "jute"}   # sneakers or running shoes: leave open

# ---------------------------------------------------------------- sizes
SIZE_WORDS = {
    "xs": "XS", "s": "S", "m": "M", "l": "L", "xl": "XL", "xxl": "XXL", "2xl": "XXL",
    "small": "S", "medium": "M", "large": "L", "x-large": "XL", "xx-large": "XXL", "x-small": "XS",
    "extra-large": "XL", "extra-small": "XS", "xxs": None,
}
SIZE_PREFIXED = {("extra", "small"): "XS", ("extra", "large"): "XL", ("double", "xl"): "XXL",
                 ("extra", "extra"): None}
SIZE_OPENERS = {"extra", "double", "ex", "xx"}
SIZE_KEYS = {"size", "uk", "waist", "number"}           # "das number" = size 10 in Hinglish

# ---------------------------------------------------------------- numbers
EN_UNITS = {
    "zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
    "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13,
    "fourteen": 14, "fifteen": 15, "sixteen": 16, "seventeen": 17, "eighteen": 18,
    "nineteen": 19, "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60,
    "seventy": 70, "eighty": 80, "ninety": 90,
}
HI_UNITS = {
    "ek": 1, "do": 2, "teen": 3, "char": 4, "chaar": 4, "paanch": 5, "panch": 5, "chhe": 6,
    "chhah": 6, "che": 6, "saat": 7, "aath": 8, "nau": 9, "das": 10, "gyarah": 11, "barah": 12,
    "baarah": 12, "terah": 13, "chaudah": 14, "pandrah": 15, "pandrah": 15, "solah": 16,
    "satrah": 17, "atharah": 18, "atharah": 18, "unnis": 19, "bees": 20, "pachees": 25,
    "pachis": 25, "tees": 30, "chalis": 40, "pachaas": 50,
}
HI_FRACTION = {"dedh": 1.5, "dhai": 2.5, "dhaai": 2.5}
HALF_UP = {"saadhe", "sadhe"}                         # saadhe teen = 3.5
MULTIPLIERS = {"hundred": 100, "sau": 100, "thousand": 1000, "hazaar": 1000, "hazar": 1000,
               "k": 1000, "grand": 1000}
# words that are numbers only when followed by a multiplier ("do you have", "ek uh")
WEAK_NUMBER_WORDS = {"do", "ek", "che", "das"}

BUDGET_OPENERS = {"under", "below", "within", "max", "budget", "upto", "maximum"}
BUDGET_BIGRAMS = {("less", "than"), ("up", "to"), ("more", "than"), ("not", "more"), ("at", "most"),
                  ("cheaper", "than"), ("lower", "than"), ("not", "above"), ("not", "over")}
BUDGET_BIGRAM_OPENERS = {"up", "less", "cheaper", "lower"}  # safe subset: first words of budget bigrams unlikely in other contexts
BUDGET_POSTFIX = {"tak", "kam", "andar"}                # "2000 tak", "1700 se kam", "ke andar"
CURRENCY = {"rs", "rs.", "inr", "rupees", "rupee", "₹"}

# ---------------------------------------------------------------- discourse
CORRECTION_CUES = {"no", "nahi", "nahin", "sorry", "wait", "actually", "oops", "matlab",
                   "instead", "rather", "mean", "meant", "change", "make", "scratch", "correction",
                   "hold", "switch", "replace", "galti", "nope", "better", "second", "forget"}
NEGATORS = {"not", "except", "excluding", "without", "apart", "avoid", "anything"}
# words after which more constraints usually follow
CONNECTORS = {"and", "with", "also", "aur", "or", "but", "in", "from", "by", "only", "for",
              "of", "preferably", "maybe", "ideally", "the", "a", "an", "it", "it's", "make",
              "sure", "has", "to", "be", "i", "oh", "one", "more", "thing", "ka", "wala", "brand"}

# Devanagari forms seen from speech-to-text, mapped to the Latin forms above
DEVANAGARI = {
    "काला": "kaala", "काली": "kaali", "सफेद": "safed", "सफ़ेद": "safed", "लाल": "laal",
    "नीला": "neela", "हरा": "hara", "पीला": "peela", "गुलाबी": "gulabi", "भूरा": "bhura",
    "नहीं": "nahi", "नही": "nahi", "मतलब": "matlab", "तक": "tak", "कम": "kam", "से": "se",
    "हज़ार": "hazaar", "हजार": "hazaar", "सौ": "sau", "साढ़े": "saadhe", "ढाई": "dhai", "डेढ़": "dedh",
    "एक": "ek", "दो": "do", "तीन": "teen", "चार": "chaar", "पांच": "paanch", "पाँच": "paanch",
    "छह": "chhah", "सात": "saat", "आठ": "aath", "नौ": "nau", "दस": "das", "साइज": "size",
    "साइज़": "size", "मुझे": "mujhe", "चाहिए": "chahiye", "जूते": "shoes", "का": "ka", "में": "mein",
}

# ---------------------------------------------------------------- fillers
# Words that carry no filter. Anything outside the lexicon AND outside this list is "unknown"
# and may be escalated to the LLM reasoner (pulse/reasoner.py).
FILLERS = set("""
a an the any as at be can could do does did find get give got have has had hey hi hello if is are was it its it's
like looking look me my mine need needs please pls show shows thank thanks that this these those to too u you your
want wants wanted would i i'd i'm i'll im id we our us some something for of on in with and or but so just also
only very really nothing flashy office gift gym wedding party week today tomorrow brother sister dad mom mother
father wife husband friend son daughter kid kids self myself um uh hmm er ah oh okay ok yes yeah haan ji na ne
aapke aap paas bhaiya bhai didi chahiye chaahiye chahiyae dikhao dikha milega milegi hai hain kya ke ki ka ko liye
mere meri mera mujhe mujhko se baat aur bhi wala wali wale thoda zara ek koi kuch ho sakta sakti chalega
new good nice best cheap cheaper decent cool stylish comfortable fit buy order purchase options option one more thing
sure make has to have be it's there here something anything color colour colored coloured shade pair piece item
""".split())

KNOWN = (set(BRANDS) | set(COLOURS) | set(CATEGORY_UNI) | {b[0] for b in CATEGORY_BI} | {"shoes", "pants", "pack", "flops", "pant"} | set(SIZE_WORDS)
         | SIZE_KEYS | SIZE_OPENERS | set(EN_UNITS) | set(HI_UNITS) | set(MULTIPLIERS) | HALF_UP | set(HI_FRACTION)
         | BUDGET_OPENERS | {w for b in BUDGET_BIGRAMS for w in b} | BUDGET_POSTFIX | CURRENCY | CORRECTION_CUES
         | CONNECTORS | NEGATORS | CATEGORY_OPENERS | BRAND_TAIL | AMBIGUOUS_CATEGORY | FILLERS
         | set(DEVANAGARI.values()) | {"tak", "kam", "andar", "sau", "number", "rupees", "rs", "inr", "uk", "waist"})


def is_unknown(tok):
    """A content-looking word the rules cannot place: candidate for LLM escalation."""
    if not tok or len(tok) < 3 or any(c.isdigit() for c in tok):
        return False
    stem = tok[:-1] if tok.endswith("s") else tok
    return tok not in KNOWN and stem not in KNOWN
