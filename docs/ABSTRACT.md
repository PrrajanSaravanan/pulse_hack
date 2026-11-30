# PULSE: the shopping agent that finds the right product before you finish asking

**Team:** BoundLess (TM-C75AF2DCC3D) · AgentX Challenge 1: Anticipatory Commerce

## Impact
Shoppers type or speak requests like *"black running shoes, size nine, under two thousand…"*.
Today's assistants wait for the full sentence, then search. PULSE reads the request word by
word, predicts the filters, searches once, and shows the product as soon as what has been said
pins it down. It holds back while the shopper is mid-phrase or likely to self-correct. Indian
shoppers often speak Hinglish ("mujhe kaala Urbanyx jacket saadhe teen hazaar tak"), so PULSE
understands Hindi colours, Hindi number phrases and Devanagari natively.

On the 300 public dev requests PULSE scores **45.5 against the baseline's 20.0**: **100%
final-answer accuracy** (baseline 52.7%) in every subset (plain, corrections, late constraints,
Hinglish), **0 wrong early commits**, and **1.00 search per request** (baseline 1.53). On 924
unseen LLM-written requests it keeps 100% accuracy and 0 wrong commits.

## Innovation
1. **Correction-aware commit guard.** A wrong commit costs more than any earliness can earn, so
   PULSE commits only when the stated facts leave exactly one product, no phrase is open
   ("size…", "under two…"), and no self-correction is likely: corrections follow pauses, cue
   words ("I mean", "make that", "nahi", "matlab") and freshly said values. Ablation: these
   guards cut wrong commits from 20 to 0.
2. **Calibrated confidence on every word.** A gradient-boosted model, trained only on synthetic
   data and calibrated with isotonic regression, estimates P(the leading product is the target).
   A commit needs confidence ≥ 0.85, never the LLM's self-reported certainty.
3. **Live intent rewind.** Every filter is last-mention-wins, so "black, no wait, white" and
   "Horavo, matlab Tikkra" rewind cleanly; "not Pacevo" becomes an exclusion.
4. **Search once, narrow locally.** One counted search retrieves the stated category; later words
   narrow it at no search cost. The search budget is configurable.
5. **Selective LLM escalation.** Gemini sees only words the rules cannot place ("crimson",
   "beanie"). Its output is validated against the catalogue, and LLM-derived filters block early
   commits, so a slow or wrong model can make PULSE later, never wrong.
6. **Catalogue-grounded synthetic data.** Real target products and varied styles, with labels
   verified by an independent LLM read-back.

## Cost estimate
The decision path is pure Python: under **0.1 ms per word**, one catalogue search per request,
well under one CPU-second per 1,000 requests. The dev set needs **zero LLM calls**; an
escalation is one flash-lite call (~1,500 tokens, under ₹0.02), so even one call per five
requests costs only ₹2–4 per 1,000 requests. Per-request state is tiny, so PULSE scales horizontally.

## Build summary
Python 3, agent on the standard library only: lexicon, streaming extractor, search scheduler,
commit guard with JSON-exported confidence model, verifier, Gemini reasoner. `eval/` holds a
guard sweep, ablations and 33 unseen-wording stress cases (all pass).
A FastAPI web demo streams the live reasoning trace and takes voice input via in-browser speech
recognition. One command reproduces the results:
`python ps1-anticipatory-commerce/evaluate.py --agent pulse_agent.py`.
