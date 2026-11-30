"""LLM reasoner with selective escalation.

Called only when the rules meet a word they do not know, or when the full request does not
pin down any product. It returns structured filter updates, validated against the catalogue
vocabulary, never free text. It can only make PULSE later, never wrong: filters that came
from the LLM block early commits (see agent._guard), and any failure (no key, timeout, bad
JSON, invalid value) leaves the rule-based state untouched.
"""
from . import lexicon as L
from . import llm

SLOT_VALUES = {
    "category": sorted(L.VALUES["category"]),
    "colour": sorted(L.VALUES["colour"]),
    "brand": sorted(L.VALUES["brand"]),
    "size": sorted(L.VALUES["size"]),
}

_HEAD = f"""You help a shopping assistant that reads a request word by word.
Allowed values (anything else must be null):
category: {SLOT_VALUES['category']}
colour: {SLOT_VALUES['colour']}
brand: {SLOT_VALUES['brand']}
size: {SLOT_VALUES['size']}
max_price: integer rupees (the most the shopper will pay) or null.
"""


def _clean(d):
    out = {}
    for k, v in (d or {}).items():
        if v in (None, "", "null"):
            continue
        if k == "max_price":
            try:
                out[k] = int(float(v))
            except (TypeError, ValueError):
                pass
        elif k in SLOT_VALUES:
            match = next((x for x in SLOT_VALUES[k] if x.lower() == str(v).lower()), None)
            if match:
                out[k] = match
    return out


def interpret_word(words_so_far, word, current):
    """What does this unknown word say about the filters? Returns {slot: value} (possibly empty)."""
    prompt = _HEAD + f"""
Request so far: "{' '.join(words_so_far)}"
Filters understood so far: {current}
The last word "{word}" was not understood by the rules.
If it names a category, colour, brand or size (synonym, slang, Hindi, typo), say which allowed value it means.
If it does not set a filter, return empty updates.
Return JSON: {{"updates": {{"<slot>": "<allowed value>"}}}}"""
    out = llm.ask_json(prompt, timeout=6.0)
    return _clean((out or {}).get("updates")) if isinstance(out, dict) else {}


def extract_full(text):
    """Final filters for a complete request (after corrections). Returns {slot: value}."""
    prompt = _HEAD + f"""
Full request: "{text}"
Extract what the shopper finally wants after any corrections. Use null for anything not said.
Return JSON: {{"category": ..., "colour": ..., "size": ..., "brand": ..., "max_price": ...}}"""
    out = llm.ask_json(prompt, timeout=8.0)
    return _clean(out) if isinstance(out, dict) else {}
