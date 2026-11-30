# PULSE — Architecture note

**Problem.** Words arrive one at a time. After each word the agent may commit to a product.
Score = 0.4 for a correct final answer + 0.6 × share of words still to come at the first correct
commit, − 1.0 per wrong commit, − 0.02 per extra search. The best possible earliness on dev is
16% of a request, so **accuracy is the main lever and a wrong commit (−1.0) outweighs any
earliness gain (≤ +0.6)**. PULSE is built around that asymmetry.

## Per-word loop

```
 raw word
   │
   ▼
 normalise ── strip ₹ / Rs / "/-", "2.5k" → 2500, Devanagari → Latin, hyphenated numbers
   │
   ▼
 extract  ── slot updates (category, colour, size, brand, max_price), last mention wins
   │         open signals: "size …", "under …", unfinished number, "running …", "navy …"
   │         correction cues (no, sorry, I mean, make that, nahi, matlab, scratch that …)
   │         negation: "not Pacevo" → exclusion
   ▼
 search scheduler ── anchor = stated category; first time it appears → ONE counted search
   │                 (k=200 > largest category); cached; re-search only if the anchor changes
   ▼
 candidates ── retrieved products ∩ stated filters ∖ exclusions   (local, ~0.07 ms)
   │
   ▼
 commit guard ── commit iff ALL hold:
   │   1. exactly one candidate                       (stated facts pin one product)
   │   2. no open phrase                               (value still coming)
   │   3. no correction cue in the last 3 words
   │   4. the unique candidate has held ≥ 1 extra word (self-corrections follow immediately)
   │   5. no pause (, .) in the last word after uniqueness (corrections follow pauses)
   │   6. last word is not a likely correction opener ("I", "make", "or", "um" …)
   ▼
 {"commit": id} once; never re-commit (a second commit can only add a wrong one)

 finish() ── flush pending numbers, filter on the full request, relax
             (max_price → size → brand → colour) if empty, rank by keyword overlap then price
```

## Why these choices

- **Stated facts only, no guessing.** Gold filters identify exactly one product in all 300 dev
  requests. So if the facts stated so far leave a single product, it is the target unless the
  shopper later *changes* a fact. The only risk is corrections. Every soft guard (3–6) targets
  them, and each was measured.
- **Search once, narrow locally.** Retrieving the whole category in one counted search makes every
  later word free. The result is 1.00 searches per request and 0 wasted (baseline 1.53).
- **Last mention wins** gives correction handling for free across slots ("Horavo, matlab Tikkra",
  "size 8, I mean size 7", "shirt … change that to dress").

## Ablation (dev.jsonl)

| configuration | score | wrong commits | earliness |
|---|---|---|---|
| PULSE (safe, default) | 44.5 | 2 | 8.6% |
| without correction-cue window | 38.0 | 21 | 8.3% |
| without pause wait | 43.8 | 4 | 8.6% |
| unique match only (no soft guards) | 42.5 | 21 | 15.9% |
| aggressive preset | 46.1 | 8 | 14.6% |
| never commit early | 40.0 | 0 | 0% |

The aggressive preset scores 1.6 more on dev but makes 4× the wrong commits. The hidden set has
unseen wording, so the default is the safe preset (`pulse/config.py`).

## Robustness

Accuracy is 1.000 on every dev tag: corrections (55), late constraints (50) and Hinglish (25).
`eval/stress.py` checks 15 hand-written cases with wording **not** in dev: Devanagari,
"do hazaar tak", "dedh hazaar ke andar", "twenty-five hundred", "rs1500", "1,500/-",
"not Pacevo", "scratch that", "flip flops", "at most". 15/15 pass.

## Cost and scale

No LLM or model calls at run time. The extractor is pure Python at 0.07 ms per word, so
1,000 requests cost a fraction of a CPU-second and **one search each**. The per-request state is
a few dicts, so the agent scales horizontally. A bigger catalogue changes only the lexicon build
and the anchor search.

## Track B components (built)

- **LLM escalation**: Gemini is called only for words outside the lexicon and filler list, or when
  the full request fits no product (at most 2 calls per request). The output is JSON validated
  against catalogue values. Filters from the LLM block early commits. A timeout or error keeps
  the rule state, so it can make PULSE later, never wrong. On dev it is called 0 times, because
  every dev word is covered by the rules.
- **Synthetic data**: requests generated from real catalogue products, with filters chosen to pin
  the target down uniquely and styles mixed (corrections, late constraints, Hinglish, speech).
  The LLM-written version is verified by an independent LLM read-back; the template version
  needs no LLM.
- **Learned commit model**: a GBM on 19 prefix features with isotonic calibration, exported to JSON
  for pure-Python inference. Never trained on dev, it scores 44.0 with 2 wrong commits on dev,
  level with the hand-tuned rules. The top features are words since a correction cue, risky last
  word, and position.
- **Web demo**: FastAPI and WebSocket with a live reasoning trace. Voice uses Chrome speech
  recognition, and recogniser revisions trigger a rewind and re-read.

## Roadmap

1. Calibrate the learned model on more LLM-written data, and add a counterfactual future simulator as a feature.
2. Run the LLM in parallel with the rule path (asynchronously), so escalation adds no per-word latency.
3. Compare streaming speech-to-text providers on Hinglish.
