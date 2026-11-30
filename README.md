# PULSE — Predictive Understanding and Live Search Engine

Techfest IIT Bombay 2026–27 · AgentX · **Challenge 1: Anticipatory Commerce**

A shopping agent that reads a request one word at a time, predicts the shopper's filters, searches
early, and commits to a product only when it is safe to.

## Results on `dev.jsonl` (300 requests)

| | PULSE | Baseline |
|---|---|---|
| **Score** | **44.5** | 20.0 |
| Accuracy (final answer) | **1.000** | 0.527 |
| Wrong commits | 2 (in 2 of 300 requests) | 0 |
| Earliness | 8.6% of the request (1.17 words early) | 0% |
| Searches / request | **1.00** (0 wasted) | 1.53 |
| Latency | 0.07 ms / word | — |

By tag: plain 46.0 · code-mixed (Hinglish) 45.5 · late constraint 43.6 · correction 40.1;
accuracy is 1.000 in every tag. Full output: [`outputs/dev_score.txt`](outputs/dev_score.txt),
per-request log: [`outputs/dev_results.jsonl`](outputs/dev_results.jsonl),
ablations: [`outputs/ablation.md`](outputs/ablation.md).

## Run it

Python 3.9+, standard library only. Nothing to install.

```bash
# score PULSE on dev.jsonl (and the baseline for comparison)
python ps1-anticipatory-commerce/evaluate.py --agent pulse_agent.py --log outputs/dev_results.jsonl

# watch the agent think, word by word
python demo.py --dev dev-0003
python demo.py "mujhe kaala Urbanyx jacket budget saadhe teen hazaar, M size milega?"
python demo.py --delay 0.4 "black running shoes size nine, no wait, size ten, under two thousand"

python eval/tune.py      # sweep commit-guard settings
python eval/ablate.py    # turn guard components off one at a time
python eval/stress.py    # hand-written hard cases with wording not in dev.jsonl
```

## How it works

```
word ──► normalise ──► extract filters ──► search scheduler ──► narrow candidates ──► commit guard ──► commit / wait
          (₹, 2.5k,      (last mention       (one counted search    (local filter of       (hard rules +
          Devanagari,     wins = rewind;      per category anchor,   retrieved products)    correction-aware
          Hindi nums)     "not X" excludes)   cached)                                       waits)
                                                                     finish() ──► verify on full request ──► answer
```

- **Streaming extractor** (`pulse/extractor.py`): category, colour, size, brand and budget from
  the words so far, with synonyms ("slides", "joggers", "denims", "runners"), qualifiers
  ("navy blue" is navy), English and Hindi number phrases ("forty five hundred",
  "saadhe teen hazaar", "0.8k", "₹1,500"), and Hindi colours ("kaala", "safed", "bhura").
  It also reports *open* signals: a slot keyword waiting for its value, an unfinished number,
  a category modifier ("running …").
- **Corrections**: every slot is last-mention-wins, so "black, no wait, white" rewinds to white.
  "not Pacevo" becomes an exclusion. Correction cues (no, sorry, I mean, nahi, matlab, …)
  block commits for a few words.
- **Search scheduler** (`pulse/agent.py`): one counted `tools.search` as soon as the category is
  known, returning every product in it. Later words narrow that set locally, so a request costs
  one search. A correction to the category triggers a new search. `Config.max_searches` caps it.
- **Commit guard**: commit only when exactly one retrieved product fits every stated filter
  **and** no phrase is open, no correction cue is recent, the match has held for one more word,
  and the last word did not end in a pause or start a likely correction. Tuned with
  `eval/tune.py`; presets in `pulse/config.py` (`safe` = default, `aggressive`, `off`).
- **Final verification**: `finish()` re-reads the full request, filters, and relaxes constraints
  in a fixed order if nothing fits, so the agent always answers.

The catalogue is read only to build vocabularies (`pulse/lexicon.py`). Products are looked up
only through counted searches.

## Repository

```
pulse/              the agent: lexicon, extractor, agent loop + guard, config
pulse_agent.py      entry point for evaluate.py
demo.py             live word-by-word reasoning trace
eval/               tune.py, ablate.py, stress.py, stress_cases.jsonl
outputs/            dev-set score, per-request log, ablation table
docs/               ABSTRACT.md, ARCHITECTURE.md, IMPLEMENTATION_PLAN.md
ps1-anticipatory-commerce/   the official starter kit, unmodified
```
