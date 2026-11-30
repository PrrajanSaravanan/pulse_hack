# PULSE: the shopping agent that finds the right product before you finish asking

**Team:** _<BoundLess / TM-C75AF2DCC3D>_ · AgentX Challenge 1: Anticipatory Commerce

## Impact
Shoppers type or speak requests like *"black running shoes, size nine, under two thousand…"*.
Today's assistants wait for the full sentence and then search. PULSE reads the request word by
word, predicts the filters, searches once, and shows the product as soon as what has been said
pins it down. It holds back while the shopper is still mid-phrase or likely to self-correct.
In India, requests are often Hinglish and spoken ("mujhe kaala Urbanyx jacket saadhe teen hazaar
tak"), so PULSE understands Hindi colours, Hindi number phrases and Devanagari natively.

On the 300 public dev requests, PULSE scores **45.5 against the baseline's 20.0**.
Final-answer accuracy is **100%** (baseline 52.7%) in every subset: plain, corrections,
late constraints and Hinglish. It makes **1.00 search per request with zero wasted** (baseline 1.53),
with **0 wrong early commits in 300 requests**.

## Innovation
1. **Correction-aware commit guard.** Wrong commits cost far more than late ones, so PULSE commits
   only when the stated facts leave exactly one product *and* no phrase is open ("size…",
   "under two…") *and* no self-correction is likely. That last check comes from how corrections
   actually happen: right after a pause, after cue words ("I mean", "make that", "nahi",
   "matlab"), or immediately after a value is said. Ablation shows these guards cut wrong
   commits from 21 to 0.
2. **Live intent rewind.** Every filter is last-mention-wins, so "black, no wait, white",
   "Horavo, matlab Tikkra" and "shirt… change that to dress" rewind cleanly. "not Pacevo"
   becomes an exclusion, not a match.
3. **Search once, narrow locally.** One counted search retrieves the stated category. Every later
   word narrows that result locally at no search cost. A search budget is configurable.
4. **Hinglish-native normaliser.** "saadhe teen hazaar" → 3500, "pandrah sau se kam" → under 1500,
   "das number" → size 10, Devanagari → Latin, "0.8k", "₹1,500", "rs1500".

## Cost estimate
PULSE needs no LLM or model call at run time. It is pure Python at **0.05 ms per word** (p95 0.36 ms).
Per 1,000 requests: about 1,000 catalogue searches and well under one CPU-second, roughly
₹0.01 on commodity cloud compute. Per-request state is a few dictionaries, so it scales
horizontally.
The planned LLM escalation (Round 2) will run only on words the rules cannot resolve. We target
fewer than 0.2 calls per request, with a timeout that falls back to "wait", so a slow model can
make PULSE later but never wrong.

## Build summary
Python 3, standard library only: lexicon, streaming extractor, search scheduler, commit guard,
verifier. `eval/` holds a guard sweep, ablations and 33 unseen-wording stress cases (all pass);
`demo.py` shows the live per-word reasoning trace. One command reproduces the results:
`python ps1-anticipatory-commerce/evaluate.py --agent pulse_agent.py`.

**Next (Round 2):** a calibrated learned commit model trained on catalogue-grounded synthetic
requests, a counterfactual future simulator, selective LLM escalation, and a streaming voice demo.
