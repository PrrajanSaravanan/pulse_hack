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
   │   4. no filter was set on this very word          (self-corrections follow immediately)
   │   5. no pause (, .) in the last word after uniqueness (corrections follow pauses)
   │   6. last word is not a likely correction opener ("I", "make", "or", "um" …),
   │      a budget opener ("up", "less") or a "size"/"UK" confirmer
   │   7. confidence ≥ 0.85: calibrated P(this product is the target), from a GBM over
   │      19 prefix features (words since a cue, pause, stability …), pure-Python inference
   ▼
 {"commit": id} once; never re-commit (a second commit can only add a wrong one)

 finish() ── flush pending numbers, filter on the full request, relax
             (max_price → size → brand → colour) if empty, rank by keyword overlap then price
```

## Why these choices

- **Stated facts only, no guessing.** Gold filters identify exactly one product in all 300 dev
  requests. So if the facts stated so far leave a single product, it is the target unless the
  shopper later *changes* a fact. The only risk is corrections. Every soft guard (3–7) targets
  them, and each was measured.
- **A confidence score on every word.** 0 before a search, 1/n while n products fit, and the
  calibrated model probability once one fits; the agent reports it to `evaluate.py` with its filters.
  At every point where the rules commit on dev the model gives ≥ 0.877, so the 0.85 gate costs no
  earliness on dev while vetoing commits the rules alone would allow on unseen wording.
- **Search once, narrow locally.** Retrieving the whole category in one counted search makes every
  later word free. The result is 1.00 searches per request and 0 wasted (baseline 1.53).
- **Last mention wins** gives correction handling for free across slots ("Horavo, matlab Tikkra",
  "size 8, I mean size 7", "shirt … change that to dress").

## Ablation (dev.jsonl)

| configuration | score | wrong commits | earliness |
|---|---|---|---|
| PULSE (safe, default) | 45.5 | 0 | 9.1% |
| without confidence gate (rules only) | 45.5 | 0 | 9.1% |
| without correction-cue window | 43.1 | 7 | 9.1% |
| without pause wait | 44.2 | 4 | 9.2% |
| unique match only (no soft guards) | 42.9 | 20 | 15.9% |
| aggressive preset | 46.3 | 7 | 14.4% |
| never commit early | 40.0 | 0 | 0% |

The aggressive preset scores 0.8 more on dev but makes 7 wrong commits. The confidence gate changes
nothing on dev, but without the cue window it alone cuts wrong commits from 20 to 7, so it is an
independent second line of defence for unseen correction wording. The hidden set has
unseen wording, so the default is the safe preset (`pulse/config.py`).

## Robustness

Accuracy is 1.000 on every dev tag: corrections (55), late constraints (50) and Hinglish (25).
`eval/stress.py` checks 29 hand-written filter cases and 4 agent cases with wording **not** in dev: Devanagari,
"do hazaar tak", "dedh hazaar ke andar", "twenty-five hundred", "rs1500", "1,500/-",
"not Pacevo", "scratch that", "flip flops", "at most", double corrections, and impossible queries. All 33 pass.
On 924 Gemini-written requests (labels verified by an independent LLM read-back) accuracy is 1.000
with 0 wrong commits; on 3,000 template requests accuracy is 1.000.

## Cost and scale

No LLM call on dev (Gemini is used only for unknown words). The extractor and the confidence model
are pure Python, under 0.1 ms per word, so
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
  for pure-Python inference. Never trained on dev, it scores 43.7 with 1 wrong commit on dev,
  close to the hand-tuned rules (45.5 / 0 wrong). The top features are words since a correction cue, risky last
  word, and position.
- **Web demo**: FastAPI and WebSocket with a live reasoning trace and background-threaded LLM escalation (`async_llm`). Voice uses Chrome speech
  recognition, and recogniser revisions trigger a rewind and re-read.

## Roadmap

1. Calibrate the learned model on more LLM-written data, and add a counterfactual future simulator as a feature.
2. Compare streaming speech-to-text providers on Hinglish.
