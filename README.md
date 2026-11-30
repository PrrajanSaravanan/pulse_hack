# PULSE — Predictive Understanding and Live Search Engine

> Picking this up? Start with [`docs/HANDOFF.md`](docs/HANDOFF.md).

Techfest IIT Bombay 2026–27 · AgentX · **Challenge 1: Anticipatory Commerce**

A shopping agent that reads a request one word at a time, predicts the shopper's filters, searches
early, and commits to a product only when it is safe to.

## Results on `dev.jsonl` (300 requests)

| | PULSE | Baseline |
|---|---|---|
| **Score** | **45.5** | 20.0 |
| Accuracy (final answer) | **1.000** | 0.527 |
| Wrong commits | **0** (in 300 requests) | 0 |
| Earliness | 9.1% of the request (1.26 words early) | 0% |
| Searches / request | **1.00** (0 wasted) | 1.53 |
| Latency | under 0.1 ms / word | — |

By tag: plain 46.3 · code-mixed (Hinglish) 45.8 · late constraint 43.8 · correction 44.4;
accuracy is 1.000 in every tag. Full output: [`outputs/dev_score.txt`](outputs/dev_score.txt),
per-request log: [`outputs/dev_results.jsonl`](outputs/dev_results.jsonl),
ablations: [`outputs/ablation.md`](outputs/ablation.md).

## Run it

Python 3.9+. The agent and the scoring run on the standard library only; `requirements.txt`
is for training and the web demo.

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
  **and** no phrase is open, no correction cue is recent, no filter was set on this very word,
  and the last word did not end in a pause or start a likely correction, a budget phrase or a size
  confirmer. Tuned with `eval/tune.py`; presets in `pulse/config.py` (`safe` = default,
  `aggressive`, `off`).
- **Confidence score** (every word, reported to `evaluate.py` with the filters): 0 before a search,
  1/n while n products fit, and once one fits, a calibrated probability that it is the target
  (gradient-boosted trees + isotonic calibration, trained on synthetic data, pure-Python inference
  from `pulse/models/guard.json`). A commit also needs confidence ≥ 0.85.
- **Final verification**: `finish()` re-reads the full request, filters, and relaxes constraints
  in a fixed order if nothing fits, so the agent always answers.

The catalogue is read only to build vocabularies (`pulse/lexicon.py`). Products are looked up
only through counted searches.

## Beyond the benchmark

| Component | What it does | Run |
|---|---|---|
| **Web demo + voice** | Live word stream, stated filters with correction history, products still matching, commit card, reasoning trace. 🎙 uses Chrome's built-in speech recognition (en-IN / hi-IN); a word the recogniser revises is treated as a correction (rewind and re-read). | `pip install fastapi uvicorn` then `python app/server.py` → http://127.0.0.1:8000 |
| **LLM escalation** (`pulse/reasoner.py`) | Gemini is called only for a word the rules don't know (e.g. "crimson", "beanie") or when the full request fits no product. Structured JSON output, validated against catalogue values. LLM-derived filters **block early commits**, and any failure (no key, timeout, bad JSON) falls back to the rules, so it can make PULSE later but never wrong. | put `GEMINI_API_KEY=...` in `.env`; `PULSE_LLM=off` disables |
| **Synthetic data** (`training/`) | Catalogue-grounded requests: a real target product, filters chosen to pin it down uniquely, styles (plain, correction, late constraint, Hinglish, speech). `synth_gen.py` has an LLM phrase them and a second LLM pass verifies labels; `synth_templates.py` needs no LLM. | `python training/synth_templates.py --n 3000` |
| **Learned commit model** (`pulse/guard_model.py`) | Gradient-boosted trees on 19 prefix features (words since a correction cue, pause, stability, …) with isotonic calibration, trained on synthetic data and exported to JSON, so inference is pure Python. | `python training/train_guard.py training/data/synth_tpl.jsonl` |

Generalisation check (wording not from dev): **924 Gemini-written requests**, with labels verified
by an independent LLM read-back, give accuracy **1.000**, **0** wrong commits and a score of 43.6;
**3,000 template requests** give accuracy **1.000** and a score of 45.1. The learned commit model, never trained on dev, reaches 43.7 with
1 wrong commit on dev. The hand-written rule guard (45.5 / 0 wrong) stays
the default. Both are in [`outputs/ablation.md`](outputs/ablation.md).

## Repository

```
pulse/              the agent: lexicon, extractor, agent loop + guard, config, LLM reasoner, learned guard
app/                FastAPI + WebSocket web demo with voice
training/           synthetic data generators, commit-model training, data
pulse_agent.py      entry point for evaluate.py
demo.py             live word-by-word reasoning trace
eval/               tune.py, ablate.py, stress.py, stress_cases.jsonl
outputs/            dev-set score, per-request log, ablation table
docs/               ABSTRACT.md, ARCHITECTURE.md, IMPLEMENTATION_PLAN.md
ps1-anticipatory-commerce/   the official starter kit, unmodified
```
